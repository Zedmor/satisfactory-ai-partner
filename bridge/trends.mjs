import { execFile } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import { promisify } from 'node:util';

const run = promisify(execFile);
const python = fileURLToPath(new URL('../tools/planner/.venv/bin/python', import.meta.url));
const plot = fileURLToPath(new URL('../infra/alerting/relay/plot.py', import.meta.url));
const step = 30;
const power = {power_consumed: 'Actual draw', power_capacity: 'Capacity', power_max_consumed: 'Demand if fully loaded'};
const materials = {items_produced_per_min: 'Production', items_consumed_per_min: 'Consumption'};

export async function trendSpec({source, session, time, circuit, item, unit}) {
  const isMaterial = item !== undefined;
  const metrics = isMaterial ? materials : power;
  const key = isMaterial ? 'item_name' : 'circuit_id';
  const scope = {url: source, session_name: session, [key]: isMaterial ? item : circuit};
  const match = Object.entries(scope).map(([key, value]) => `${key}=${JSON.stringify(value)}`).join(',');
  const selector = `{__name__=~"${Object.keys(metrics).join('|')}",${match}}`;
  const end = Math.ceil(time / 1000), start = end - 3600;
  const url = new URL('http://127.0.0.1:19090/api/v1/query_range');
  // Bound each evaluation to its own sampling interval, rather than Prometheus's five-minute lookback.
  url.search = new URLSearchParams({query: `last_over_time(${selector}[${step}s])`, start, end, step});
  const response = await fetch(url, {redirect: 'error', signal: AbortSignal.timeout(4000)});
  if (!response.ok) throw new Error('Trend query unavailable');
  const body = await response.json();
  if (body.status !== 'success' || body.data.resultType !== 'matrix') throw new Error('Invalid trend response');

  const series = [];
  for (const [metricName, display] of Object.entries(metrics)) {
    const rows = body.data.result.filter(({metric}) => metric.__name__ === metricName &&
      Object.entries(scope).every(([k, v]) => metric[k] === v));
    if (rows.length !== 1) continue;
    const values = new Map(rows[0].values);
    const points = [];
    let observations = 0;
    for (let t = start; t <= end; t += step) {
      const raw = values.get(t);
      const v = typeof raw === 'string' && raw.trim() !== '' ? Number(raw) : NaN;
      const observed = Number.isFinite(v) && v >= 0;
      points.push([t, observed ? v : null]);
      if (observed) observations++;
    }
    if (observations >= 2) series.push([display, points]);
  }
  if (!series.length || (isMaterial && series.length !== 2)) throw new Error('Insufficient trend samples');
  return {
    title: isMaterial ? `${item} · material flow` : `Circuit ${circuit} · power`,
    unit: isMaterial ? unit : 'MW', start, end, series, note: `Session ${session} · Last hour`,
  };
}

export async function trendAttachment(trend) {
  const spec = await trendSpec(trend);
  const rendering = run(python, ['-I', '-B', plot], {
    encoding: 'buffer', timeout: 5000, maxBuffer: 2 * 1024 * 1024,
    env: {PATH: process.env.PATH, LANG: 'C.UTF-8'},
  });
  // An unavailable interpreter or renderer can exit before it reads stdin.
  rendering.child.stdin.on('error', () => {});
  rendering.child.stdin.end(JSON.stringify(spec));
  const {stdout} = await rendering;
  if (stdout.length < 33 || !stdout.subarray(0, 8).equals(Buffer.from('89504e470d0a1a0a', 'hex')) ||
      stdout.toString('ascii', 12, 16) !== 'IHDR' || stdout.subarray(-8, -4).toString('ascii') !== 'IEND') {
    throw new Error('Renderer returned an incomplete PNG');
  }
  return {attachment: stdout, name: 'factory-trend.png', description: `${spec.title} in ${spec.unit}. ${spec.note}`.slice(0, 1024)};
}
