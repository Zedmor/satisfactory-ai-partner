// MCP server (stdio, JSON-RPC 2.0, one message per line) that gives a design agent the design.mjs tools of one session
// and nothing else (docs/22). designloop.mjs starts the agent with only these tools: no shell, no file writes.
// Usage: node design-mcp.mjs <session>
import path from 'node:path';
import fs from 'node:fs';
import readline from 'node:readline';
import { spawnSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';

const HERE = path.dirname(fileURLToPath(import.meta.url));
const session = process.argv[2];
if (!/^[A-Za-z0-9_-]{1,40}$/.test(session || '')) { process.stderr.write('usage: node design-mcp.mjs <session>\n'); process.exit(2); }
const SDIR = path.join(HERE, 'runs', 'design', session);
const design = (args) => {
  const r = spawnSync('node', [path.join(HERE, 'design.mjs'), args[0], session, ...args.slice(1)], { encoding: 'utf8', cwd: HERE, maxBuffer: 64 << 20, timeout: 10 * 60 * 1000 });
  return (r.stdout || '').trim() || JSON.stringify({ error: (r.stderr || 'no output').slice(-600) });
};
const png = (f) => (f && f.startsWith(SDIR + path.sep) && fs.existsSync(f) ? [{ type: 'image', data: fs.readFileSync(f).toString('base64'), mimeType: 'image/png' }] : []);
const obj = (properties, required = []) => ({ type: 'object', properties, required, additionalProperties: false });

const TOOLS = [
  { name: 'knobs', description: 'What a variant may set, with the values of the starting plan.', inputSchema: obj({}),
    call: () => [{ type: 'text', text: design(['knobs']) }] },
  { name: 'try_variant', description: 'Run the planner on a variant (only the knobs; the rest stays as the starting plan). Returns the report (gates, the hub pad and its ground, every connection with length, grades, height above the ground and crossings, warnings, a rough cost) and the site map image (north up).',
    inputSchema: obj({ variant: { type: 'object', description: 'knobs, e.g. {"yaw": 90, "hub": [x, y, z], "note": "why"}' } }, ['variant']),
    call: (a) => { const out = design(['try', JSON.stringify(a.variant ?? {})]); let map = null; try { map = JSON.parse(out).map; } catch { /* error text */ } return [{ type: 'text', text: out }, ...png(map)]; } },
  { name: 'find_sites', description: 'Flat, free plots for the module (its whole pad at this yaw) near a point; each with the hub site point [x, y, z] to put in a variant.',
    inputSchema: obj({ x: { type: 'number' }, y: { type: 'number' }, yaw: { type: 'integer', enum: [0, 90, 180, 270] }, radius: { type: 'number' } }, ['x', 'y']),
    call: (a) => [{ type: 'text', text: design(['sites', `${a.x},${a.y}`, ...(a.yaw !== undefined ? ['--yaw', String(a.yaw)] : []), ...(a.radius ? ['--radius', String(a.radius)] : [])]) }] },
  { name: 'view_3d', description: "A 3D view of a variant in the viewer (camera azimuth caz in degrees, elevation cel in radians, distance cd as a multiple of the site's size). Slow (about 20 s): use it on the variants you are about to choose between.",
    inputSchema: obj({ vid: { type: 'string', pattern: '^v\\d+$' }, caz: { type: 'number' }, cel: { type: 'number' }, cd: { type: 'number' } }, ['vid']),
    call: (a) => { const out = design(['shot', a.vid, ...['caz', 'cel', 'cd'].flatMap((k) => (a[k] !== undefined ? [`--${k}`, String(a[k])] : []))]); let f = null; try { f = JSON.parse(out).shot; } catch { /* error text */ } return [{ type: 'text', text: out }, ...png(f)]; } },
  { name: 'list_variants', description: 'Every variant tried in this session, lowest rough cost first.', inputSchema: obj({}),
    call: () => [{ type: 'text', text: design(['list']) }] },
  { name: 'show_variant', description: "One variant's full report and its site map.", inputSchema: obj({ vid: { type: 'string', pattern: '^v\\d+$' } }, ['vid']),
    call: (a) => { const out = design(['show', a.vid]); let map = null; try { map = JSON.parse(out).map; } catch { /* error text */ } return [{ type: 'text', text: out }, ...png(map)]; } },
];

const send = (m) => process.stdout.write(JSON.stringify(m) + '\n');
const rl = readline.createInterface({ input: process.stdin });
rl.on('line', (line) => {
  let msg; try { msg = JSON.parse(line); } catch { return; }
  const { id, method, params } = msg;
  if (id === undefined) return;   // notifications
  if (method === 'initialize') return send({ jsonrpc: '2.0', id, result: { protocolVersion: params?.protocolVersion || '2025-06-18', capabilities: { tools: {} }, serverInfo: { name: 'design', version: '1.0' } } });
  if (method === 'ping') return send({ jsonrpc: '2.0', id, result: {} });
  if (method === 'tools/list') return send({ jsonrpc: '2.0', id, result: { tools: TOOLS.map(({ name, description, inputSchema }) => ({ name, description, inputSchema })) } });
  if (method === 'tools/call') {
    const t = TOOLS.find((x) => x.name === params?.name);
    if (!t) return send({ jsonrpc: '2.0', id, result: { content: [{ type: 'text', text: `unknown tool ${params?.name}` }], isError: true } });
    try { return send({ jsonrpc: '2.0', id, result: { content: t.call(params.arguments || {}) } }); } catch (e) { return send({ jsonrpc: '2.0', id, result: { content: [{ type: 'text', text: String(e).slice(0, 600) }], isError: true } }); }
  }
  send({ jsonrpc: '2.0', id, error: { code: -32601, message: `no method ${method}` } });
});
