import { trendAttachment } from './trends.mjs';
import { factoryStatus } from './status.mjs';
import { PermissionFlagsBits } from 'discord.js';
import { execFile } from 'node:child_process';
import { randomUUID } from 'node:crypto';
import { mkdir, readFile, rename, writeFile } from 'node:fs/promises';
import { fileURLToPath } from 'node:url';
import { parseEnv, promisify } from 'node:util';

const run = promisify(execFile);
const stack = new URL('../references/satisfactory-monitoring/', import.meta.url);
const catalog = new URL('../references/ficsit-foreman/packages/sf-game-data/data/stable/sf-game-data.json', import.meta.url);
const stateDir = new URL('./.report-state/', import.meta.url);
const interval = 6 * 60 * 60 * 1000;
const freshMs = 90_000;
const title = 'Factory report';
const heading = `**${title}**`;
const format = new Intl.NumberFormat('en-US', {maximumFractionDigits: 1});
const fmt = value => Math.abs(value) >= 1e12 ? Number(value).toExponential(2) : format.format(value);
const label = value => String(value).replace(/[\p{C}@*_~`|<>#\[\]\\]/gu, ' ').replace(/\s+/g, ' ').trim().slice(0, 48);
const dashboards = [
  '[Power](<http://localhost:3030/d/partner-power>) · [Materials](<http://localhost:3030/d/partner-materials>) · [Stock](<http://localhost:3030/d/partner-stock>)',
  '[Batch](<http://localhost:3030/d/partner-batch>) · [Factory alerting](<http://localhost:3030/d/partner-alerts/factory-alerting>)',
].join('\n');

async function json(url) {
  const response = await fetch(url, {redirect: 'error', signal: AbortSignal.timeout(5000)});
  if (!response.ok) throw new Error('Telemetry unavailable');
  return response.json();
}

async function liveSession() {
  const config = parseEnv(await readFile(new URL('.env', stack), 'utf8'));
  if (!config.FRM_HOST || /fakeserver/i.test(config.FRM_HOST)) throw new Error('No live source');
  const source = new URL('http://' + config.FRM_HOST + ':' + (config.FRM_PORT || '8080'));
  const info = await json(new URL('/getSessionInfo', source));
  if (typeof info.IsPaused !== 'boolean' || !Number.isFinite(info.TotalPlayDuration) || !info.SessionName?.trim()) {
    throw new Error('No active game');
  }
  return {source: source.origin, session: info.SessionName, paused: info.IsPaused};
}

async function readings({source, session}, powerOnly = false) {
  const url = new URL('http://127.0.0.1:19090/api/v1/query');
  const power = 'power_consumed|power_capacity|power_max_consumed|fuse_triggered';
  const names = powerOnly ? power : power + '|items_produced_per_min|items_consumed_per_min';
  // Range-vector samples retain the original scrape timestamps, including after a target goes down.
  url.searchParams.set('query', `{__name__=~"${names}",url=${JSON.stringify(source)},session_name=${JSON.stringify(session)}}[90s]`);
  const result = await json(url);
  if (result.status !== 'success' || result.data.resultType !== 'matrix') throw new Error('No samples');
  const rows = result.data.result.map(({metric, values}) => ({metric, sample: values.at(-1)}));
  const time = Math.max(...rows.map(row => row.sample[0])) * 1000;
  if (!Number.isFinite(time) || time > Date.now() || Date.now() - time > freshMs) throw new Error('Stale samples');
  const circuits = new Map(), items = new Map();
  for (const {metric, sample: [stamp, raw]} of rows) {
    const value = Number(raw);
    if (stamp * 1000 !== time || !Number.isFinite(value) || value < 0) continue;
    const map = metric.circuit_id != null ? circuits : items;
    const name = metric.circuit_id ?? metric.item_name;
    if (!name) continue;
    if (!map.has(name)) map.set(name, {name});
    map.get(name)[metric.__name__] = value;
  }
  return {circuits, items, time};
}

function gridField(circuits) {
  const grids = [];
  for (const {name, power_consumed: load, power_capacity: capacity, power_max_consumed: peak, fuse_triggered: fuse} of circuits.values()) {
    if (capacity == null || load == null) continue;
    const margin = capacity - load;
    const peakMargin = peak == null ? null : capacity - peak;
    const severity = fuse > 0 ? 4 : margin < 0 ? 3 : peakMargin != null && peakMargin < 0 ? 2 : 1;
    grids.push({name, load, capacity, margin, peakMargin, severity});
  }
  if (!grids.length) throw new Error('No fresh grid data');
  grids.sort((a, b) => b.severity - a.severity || (a.severity === 2 ? a.peakMargin - b.peakMargin : a.margin - b.margin));
  const risks = grids.filter(g => g.severity > 1);
  const reserve = margin => `${fmt(Math.abs(margin))} MW ${margin < 0 ? 'short' : 'spare'}`;
  const blocks = (risks.length ? risks : grids).slice(0, 2).map(g => [
    `**Circuit ${label(g.name)}${g.severity === 4 ? ' · fuse tripped' : ''}**`,
    `Now · ${reserve(g.margin)}`,
    `If fully loaded · ${g.peakMargin == null ? 'reserve unknown' : reserve(g.peakMargin)}`,
    `Draw · ${fmt(g.load)} of ${fmt(g.capacity)} MW`,
  ].join('\n'));
  const worst = grids[0];
  const circuit = `Circuit ${label(worst.name)}`;
  let lead = `${circuit} has ${fmt(worst.margin)} MW spare now`;
  if (worst.severity === 4) lead = `${circuit} fuse is tripped`;
  else if (worst.severity === 3) lead = `${circuit} is ${fmt(-worst.margin)} MW over capacity now`;
  else if (worst.severity === 2) lead = `${circuit} would be ${fmt(-worst.peakMargin)} MW short at full load`;
  const action = {
    4: 'Shed load before resetting the fuse.',
    3: 'Shed load or add generation.',
    2: 'Stagger startups or add generation before full load.',
  }[worst.severity];
  if (action) blocks.push(action);
  const count = grids.length;
  return {circuit: worst.name, severity: worst.severity, lead, name: `Power · ${count} circuit${count === 1 ? '' : 's'} measured`, value: blocks.join('\n\n')};
}

async function materialUnits() {
  const data = JSON.parse(await readFile(process.env.SF_GAME_DATA || catalog, 'utf8')).gameData;
  const byForm = {solid: 'items/min', liquid: 'm³/min', gas: 'm³/min'};
  return new Map([...Object.values(data.items), ...Object.values(data.resources)].map(i => [i.displayName, byForm[i.form]]));
}

function shortagesSection(items, units) {
  const groups = new Map([['items/min', []], ['m³/min', []]]);
  let paired = 0, unknown = 0, largestShare = 0, lead, trend;
  for (const {name, items_produced_per_min: supply, items_consumed_per_min: demand} of items.values()) {
    if (supply == null || demand == null) continue;
    paired++;
    const gap = demand - supply;
    if (gap <= 0 || gap / demand <= 0.01) continue;
    const unit = units.get(name);
    if (unit) groups.get(unit).push({name, gap, share: gap / demand});
    else unknown++;
  }
  if (!paired) return {value: 'Material rates unavailable.'};
  const lines = [];
  for (const [unit, list] of groups) {
    if (!list.length) continue;
    list.sort((a, b) => b.gap - a.gap);
    for (const item of list.slice(0, 2)) {
      lines.push(`${label(item.name)} · ${fmt(item.gap)} ${unit}`);
      // Rank displayed deficits across units by the fraction of demand left uncovered.
      if (item.share > largestShare) {
        largestShare = item.share;
        trend = {item: item.name, unit};
        lead = `${label(item.name)} supply is ${fmt(item.gap)} ${unit} short`;
      }
    }
  }
  if (!lines.length) lines.push('No measured material with known units exceeds the 1% deficit threshold.');
  if (unknown) lines.push(`Deficits with unknown units · ${unknown}`);
  return {value: lines.join('\n'), lead, trend};
}

async function query(sql) {
  const {stdout} = await run('docker', ['compose', 'exec', '-T', 'postgres', 'psql', '-XAtq',
    '-v', 'ON_ERROR_STOP=1', '-U', 'postgres', '-d', 'postgres', '-c', sql],
  {cwd: fileURLToPath(stack), timeout: 6000, maxBuffer: 64 * 1024});
  return stdout.trim() ? JSON.parse(stdout) : null;
}

async function storageLine({source, session}) {
  const literal = s => `convert_from(decode('${Buffer.from(s).toString('base64')}','base64'),'UTF8')`;
  const row = await query(`WITH h AS (
    SELECT * FROM partner_stock_heartbeat WHERE session_name=${literal(session)} AND scope='storage'
    AND sampled_at BETWEEN now()-interval '90 seconds' AND now()
    AND (SELECT count(DISTINCT url)=1 AND min(url)=${literal(source)} FROM cache WHERE session_name=${literal(session)})
    ORDER BY sampled_at DESC LIMIT 1)
    SELECT json_build_object('containers', container_count, 'types', item_count, 'top', (
      SELECT json_agg(t) FROM (SELECT item_name, quantity FROM partner_stock_snapshot s
        WHERE (s.session_name,s.scope,s.sampled_at)=(h.session_name,h.scope,h.sampled_at)
        ORDER BY quantity DESC,item_name LIMIT 3) t)) FROM h`);
  if (!row) return 'Storage count unavailable or stale.';
  const balances = (row.top ?? []).map(i => `${label(i.item_name)} · ${fmt(i.quantity)}`);
  return [`${row.containers} containers · ${row.types} item types`, ...balances].join('\n');
}

export function selectAlertLead(firing, {source, session}) {
  // Scope can be partial for stock alerts and absent for service-wide alerts.
  const candidates = firing.filter(({labels}) => labels.alertname !== 'Peak grid demand exceeds capacity' &&
    (!labels.url || labels.url === source) && (!labels.session_name || labels.session_name === session));
  const specificity = a => Number(Boolean(a.labels.url)) + Number(Boolean(a.labels.session_name));
  const critical = a => a.labels.severity === 'critical';
  candidates.sort((a, b) => Number(critical(b)) - Number(critical(a)) || specificity(b) - specificity(a) ||
    Number(Boolean(b.labels.item_name)) - Number(Boolean(a.labels.item_name)));
  const active = candidates[0];
  if (!active) return {};
  const {alertname, item_name: item} = active.labels;
  const materialAlert = Boolean(item) || ['Sustained material shortfall', 'Stored material running low'].includes(alertname);
  const lead = `Grafana alert · ${label(alertname)}${item ? ' · ' + label(item) : ''}`;
  return {lead, critical: critical(active), materialAlert, item};
}

async function alertsSection(live) {
  const result = await json('http://127.0.0.1:3030/api/prometheus/grafana/api/v1/rules');
  if (result.status !== 'success') throw new Error('Grafana rules unavailable');
  const rules = result.data.groups.flatMap(group => group.rules);
  const instances = rules.flatMap(rule => rule.alerts ?? []).filter(a => a.labels.service === 'satisfactory');
  if (!rules.some(r => r.labels?.service === 'satisfactory') && !instances.length) throw new Error('No factory rules');
  // Grafana's rule state aggregates many instances. Instance states can include a parenthesized reason.
  const state = a => a.state.toLowerCase().split(' ')[0];
  const firing = instances.filter(a => ['alerting', 'firing', 'recovering'].includes(state(a)));
  const pending = instances.filter(a => state(a) === 'pending').length;
  const critical = a => a.labels.severity === 'critical';
  firing.sort((a, b) => Number(critical(b)) - Number(critical(a)));
  const names = [...new Set(firing.map(a => label(a.labels.alertname)))];
  const partial = rules.some(r => r.labels?.service === 'satisfactory' &&
    Object.values(r.totalsFiltered ?? r.totals ?? {}).reduce((n, count) => n + count, 0) > (r.alerts?.length ?? 0));
  const lines = [`${firing.length} firing · ${pending} pending`, ...names.slice(0, 2)];
  if (names.length > 2) lines.push(`+${names.length - 2} other firing rules`);
  if (partial) lines.push('Partial instance list.');
  return {value: lines.join('\n'), firing: firing.length, pending, ...selectAlertLead(firing, live)};
}

async function blueprintLine() {
  const row = await query(`SELECT json_build_object('target',production_plan->>'target','rate',production_plan->'ratePerMin')
    FROM blueprint_jobs WHERE status='ready' AND production_plan->>'target' IS NOT NULL
    ORDER BY updated_at DESC,id LIMIT 1`);
  return row ? `${label(row.target)} · ${fmt(row.rate)}/min` : 'No ready blueprint plan.';
}

export async function factoryReport() {
  try {
    const live = await liveSession();
    const {circuits, items, time} = await readings(live);
    const power = gridField(circuits);
    const [units, storage, alerts, blueprint] = await Promise.all([
      materialUnits().catch(() => null),
      storageLine(live).catch(() => 'Storage count unavailable.'),
      alertsSection(live).catch(() => ({value: 'Grafana alert status unavailable.'})),
      blueprintLine().catch(() => 'Blueprint data unavailable.'),
    ]);
    if (Date.now() - time > freshMs) throw new Error('Stale samples');
    const grid = {name: power.name, value: power.value};
    const shortages = units ? shortagesSection(items, units) : {value: 'Material rates or units unavailable.'};
    const materials = {name: 'Material shortfalls', value: shortages.value};
    const alarms = {name: 'Grafana alerts', value: alerts.value};
    let first = grid, lead = power.lead;
    let target = {circuit: power.circuit};
    if ((power.severity < 4 && alerts.critical) || (power.severity < 3 && alerts.lead)) {
      first = alarms;
      lead = alerts.lead;
      if (alerts.materialAlert) {
        const unit = units?.get(alerts.item);
        target = unit ? {item: alerts.item, unit} : null;
      }
    } else if (power.severity < 3 && !(power.severity === 2 && alerts.firing)) {
      if (shortages.lead) {
        first = materials;
        lead = shortages.lead;
        target = shortages.trend;
      } else if (power.severity === 1 && (alerts.firing || alerts.pending)) {
        first = alarms;
        lead = alerts.firing ? 'Grafana has firing factory alerts' : 'Factory alerts pending confirmation';
      }
    }
    const attention = power.severity > 1 || shortages.lead || alerts.firing || alerts.pending;
    const description = `Session ${label(live.session)} · <t:${Math.floor(time / 1000)}:f>${live.paused ? '\n**Paused** · Rates at pause' : ''}`;
    const fields = [
      first, ...[grid, materials, alarms].filter(field => field !== first),
      {name: 'Storage inventory', value: storage},
      {name: 'Latest ready blueprint', value: blueprint},
      {name: 'Dashboards · game PC', value: dashboards},
    ];
    const content = [`${heading}\n**${lead}**\n${description}`, ...fields.map(f => `**${f.name}**\n${f.value}`)].join('\n\n');
    const embed = {author: {name: title}, title: lead, description, fields, color: attention ? 0xd89929 : 0x397ac4};
    const trend = target && {...live, time, ...target};
    return {fresh: true, time, content, embed, trend};
  } catch {
    return {fresh: false, content: 'No fresh live factory report. Check that the game is running, FRM is reachable, and Prometheus is collecting power readings.'};
  }
}

export async function factoryPowerStatus() {
  try {
    const live = await liveSession();
    const {circuits, time} = await readings(live, true);
    const power = gridField(circuits);
    const total = [...circuits.values()].reduce((sum, c) => sum + (c.power_consumed ?? 0), 0);
    const content = `FRM · ${label(live.session)} · Power consumption ${fmt(total)} MW${live.paused ? ' · Paused' : ''}`;
    const embed = {
      title: `Factory draw · ${fmt(total)} MW`,
      description: `Session ${label(live.session)} · <t:${Math.floor(time / 1000)}:f>${live.paused ? ' · **Paused**' : ''}`,
      fields: [{name: power.name, value: power.value}],
      color: power.severity > 1 ? 0xd89929 : 0x397ac4,
    };
    return {fresh: true, content, embed, trend: {...live, time, circuit: power.circuit}};
  } catch {
    return {fresh: false, content: await factoryStatus().catch(() => 'Monitoring is unavailable.')};
  }
}

// Both delivery paths use the same snapshot, including if permissions change during a send.
export async function deliverReport(report, permissions, send) {
  const allowedMentions = {parse: []};
  if (report.embed && permissions?.has(PermissionFlagsBits.EmbedLinks)) {
    if (report.trend && permissions.has(PermissionFlagsBits.AttachFiles)) {
      const file = await trendAttachment(report.trend).catch(() => null);
      if (file) {
        const embed = {...report.embed, image: {url: 'attachment://' + file.name}};
        try {
          return await send({embeds: [embed], files: [file], allowedMentions});
        } catch (error) {
          // Retry only an explicit rejection. An uncertain transport result may already have a receipt.
          if (error.status !== 413 && ![40005, 50013, 50035, 50046].includes(error.code)) throw error;
        }
      }
    }
    try {
      return await send({embeds: [report.embed], allowedMentions});
    } catch (error) {
      if (error.code !== 50013) throw error; // Discord explicitly rejected this send.
    }
  }
  return send({content: report.content, allowedMentions});
}

// Recover the receipt if Discord accepted a post just before the process lost its local state.
async function recentReceipt(channel, since) {
  let before;
  for (;;) {
    const page = await channel.messages.fetch({limit: 100, before, cache: false});
    for (const message of page.values()) {
      if (message.createdTimestamp < since || message.author.id !== channel.client.user.id) continue;
      if (message.content?.startsWith(heading + ' · ') || message.content?.startsWith(heading + '\n') ||
          message.embeds.some(embed => embed.title === title || embed.author?.name === title)) return message;
    }
    const oldest = page.last();
    if (page.size < 100 || oldest.createdTimestamp < since) return null;
    before = oldest.id;
  }
}

export function scheduleReports(guild, channelId) {
  const path = new URL(channelId + '.json', stateDir);
  async function tick() {
    let last;
    try {
      last = JSON.parse(await readFile(path, 'utf8'));
      if (!Number.isFinite(last.sentAt) || !/^\d{17,20}$/.test(last.messageId)) throw new Error('Invalid receipt');
      if (Date.now() < last.sentAt + interval) return;
    } catch (error) {
      if (error.code !== 'ENOENT') throw error;
    }
    await mkdir(stateDir, {recursive: true, mode: 0o700});
    const channel = await guild.channels.fetch(channelId);
    if (channel?.guildId !== guild.id || !channel.isSendable()) throw new Error('Invalid report channel');
    let receipt = await recentReceipt(channel, Date.now() - interval);
    if (!receipt) {
      const report = await factoryReport();
      if (!report.fresh) return;
      const nonce = last?.messageId ?? 'first-factory-report';
      receipt = await deliverReport(report, channel.permissionsFor(channel.client.user),
        payload => Date.now() - report.time <= freshMs ? channel.send({...payload, nonce, enforceNonce: true}) : null);
      if (!receipt) return;
    }
    const tmp = new URL(randomUUID() + '.tmp', stateDir);
    await writeFile(tmp, JSON.stringify({sentAt: receipt.createdTimestamp, messageId: receipt.id}) + '\n', {mode: 0o600});
    await rename(tmp, path);
    console.log('Factory report receipt', receipt.id);
  }
  let active, stopped = false;
  function poll() {
    if (!stopped && !active) active = tick().catch(() => console.error('Factory report delivery or receipt check failed.')).finally(() => { active = null; });
  }
  const timer = setInterval(poll, 60_000);
  poll();
  return async () => { stopped = true; clearInterval(timer); await active; };
}
