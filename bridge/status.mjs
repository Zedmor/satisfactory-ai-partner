export async function factoryStatus(base = 'http://127.0.0.1:19090') {
  const url = new URL('/api/v1/query', base);
  url.searchParams.set('query', 'sum by (url,session_name) (power_consumed)');
  const response = await fetch(url, {signal: AbortSignal.timeout(4000)});
  if (!response.ok) throw new Error('Prometheus unavailable');
  const body = await response.json();
  if (body.status !== 'success') throw new Error('Power query failed');
  const rows = body.data.result;
  if (!rows.length) return 'No recent power readings. Check the FRM collector.';
  return rows.map(({metric, value}) => {
    const source = metric.url?.includes('fakeserver') ? 'Demo' : 'FRM';
    return source + ' · ' + (metric.session_name || 'Factory') + ' · Power consumption ' +
      Number(value[1]).toLocaleString('en-US', {maximumFractionDigits: 1}) + ' MW';
  }).join('\n').slice(0, 1900);
}
