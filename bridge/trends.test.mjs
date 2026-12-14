import assert from 'node:assert/strict';
import test from 'node:test';
import { PermissionFlagsBits, PermissionsBitField } from 'discord.js';
import { deliverReport, selectAlertLead } from './reports.mjs';
import { trendSpec } from './trends.mjs';

const trend = {source: 'http://example.invalid', session: 'Factory "A"', circuit: '2', time: 4000000};
const report = {embed: {title: 'Factory draw'}, content: 'Factory draw', trend};

test('query only the selected circuit and session, retaining gaps and real zeroes', async t => {
  t.mock.method(globalThis, 'fetch', async url => {
    const params = url.searchParams;
    assert.equal(url.hostname, '127.0.0.1');
    assert.equal(params.get('step'), '30');
    assert.equal(params.get('end') - params.get('start'), 3600);
    for (const [key, value] of Object.entries({url: trend.source, session_name: trend.session, circuit_id: trend.circuit})) {
      assert(params.get('query').includes(key + '=' + JSON.stringify(value)));
    }
    const metric = {__name__: 'power_consumed', url: trend.source, session_name: trend.session, circuit_id: trend.circuit};
    return Response.json({status: 'success', data: {resultType: 'matrix', result: [
      {metric, values: [[400,'0'],[460,'NaN'],[490,'123.5']]},
      {metric: {...metric, session_name: 'Other'}, values: [[430,'900']]},
    ]}});
  });
  const spec = await trendSpec(trend);
  assert.equal(spec.unit, 'MW');
  assert.deepEqual(spec.series[0][1].slice(0, 4), [[400,0],[430,null],[460,null],[490,123.5]]);
});

test('chart-query failure, unavailable permissions and explicit embed rejection retain the report', async t => {
  const fetch = t.mock.method(globalThis, 'fetch', async () => { throw Error('Prometheus offline'); });
  const both = new PermissionsBitField([PermissionFlagsBits.AttachFiles, PermissionFlagsBits.EmbedLinks]);
  const embedOnly = new PermissionsBitField(PermissionFlagsBits.EmbedLinks);
  const capture = async payload => payload;
  assert.deepEqual((await deliverReport(report, both, capture)).embeds, [report.embed]);
  assert.deepEqual((await deliverReport(report, embedOnly, capture)).embeds, [report.embed]);
  assert.equal((await deliverReport(report, new PermissionsBitField(), capture)).content, report.content);
  const fallback = await deliverReport(report, embedOnly, async payload => {
    if (payload.embeds) throw Object.assign(Error('permission changed'), {code: 50013});
    return payload;
  });
  assert.equal(fetch.mock.callCount(), 1);
  assert.equal(fallback.content, report.content);
  assert.deepEqual(fallback.allowedMentions.parse, []);
});

test('material alert lead uses the firing instance for the current source and session', () => {
  const instance = (item_name, labels) => ({labels: {alertname: 'Sustained material shortfall', item_name, ...labels}});
  const exact = {url: trend.source, session_name: trend.session};
  const other = instance('Coal', {...exact, session_name: 'Other', severity: 'critical'});
  const partial = instance('Crude Oil', {session_name: trend.session});
  const current = instance('Circuit Board', exact);
  const lead = selectAlertLead([other, partial, current], trend);
  assert.equal(lead.item, 'Circuit Board');
  assert.match(lead.lead, /Circuit Board$/);
  assert.equal(lead.materialAlert, true);
  assert.equal(selectAlertLead([other, partial], trend).item, 'Crude Oil');
  assert.deepEqual(selectAlertLead([other, instance('Iron Ore', {...exact, url: 'other'})], trend), {});
  const missingItem = selectAlertLead([instance(undefined, exact)], trend);
  assert.equal(missingItem.materialAlert, true);
  assert.equal(missingItem.item, undefined);
});
