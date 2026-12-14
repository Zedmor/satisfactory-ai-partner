// 3D viewer: the save's base on the planet, with production chains, inventory and resource nodes.
// Data comes from extract.mjs (game frame: metres, x east, y south, z up). three.js is y-up, so (x, y, z)three = (x, z, y)game
// (two axes swapped, a mirror), and a game quaternion (x, y, z, w) becomes (-x, -z, -y, w). Local origin: the HUB.
// Everything from the save (names typed in the game included) is untrusted text: it goes into the page escaped.
import * as THREE from 'three';
import { MapControls } from 'three/addons/controls/MapControls.js';
import { LineSegments2 } from 'three/addons/lines/LineSegments2.js';
import { LineSegmentsGeometry } from 'three/addons/lines/LineSegmentsGeometry.js';
import { LineMaterial } from 'three/addons/lines/LineMaterial.js';
import { CSS2DRenderer, CSS2DObject } from 'three/addons/renderers/CSS2DRenderer.js';
import { initPlans } from './plans.js';

const $ = (id) => document.getElementById(id);
const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const f1 = (v) => (Math.abs(v) >= 100 ? Math.round(v) : Math.round(v * 10) / 10).toLocaleString('en-US');
const pct = (v) => `${Math.round(v * 100)}%`;
const params = new URLSearchParams(location.search);
const getJSON = (u) => fetch(u).then((r) => (r.ok ? r.json() : null)).catch(() => null);
const getBin = (u) => fetch(u).then((r) => (r.ok ? r.arrayBuffer() : null)).catch(() => null);

const [world, tmeta, tiles] = await Promise.all([getJSON('/data/world.json'), getJSON('/data/terrain.json'), getJSON('/data/tiles.json')]);
const [wbin, bbin] = await Promise.all([getBin('/data/' + tmeta.file), tmeta.base ? getBin('/data/' + tmeta.base.file) : null]);
const P = world.prod, M = world.meta;

// ---------- frame ----------
const O = { x: M.hub?.[0] ?? 0, y: M.hub?.[1] ?? 0 };
const V = (x, y, z) => new THREE.Vector3(x - O.x, z, y - O.y);
const G = (v) => [v.x + O.x, v.z + O.y, v.y];   // three -> game metres

// ---------- ground height (approximate terrain grids) ----------
const GW = { ...tmeta, h: new Float32Array(wbin) };
const GB = tmeta.base && bbin ? { ...tmeta.base, h: new Float32Array(bbin) } : null;
function sample(g, x, y) {
  const fx = ((x - g.west) / (g.east - g.west)) * (g.nx - 1), fy = ((y - g.north) / (g.south - g.north)) * (g.ny - 1);
  if (!(fx >= 0 && fy >= 0 && fx <= g.nx - 1 && fy <= g.ny - 1)) return null;
  const i = Math.min(Math.floor(fx), g.nx - 2), j = Math.min(Math.floor(fy), g.ny - 2), u = fx - i, v = fy - j, n = g.nx, h = g.h;
  return (h[j * n + i] * (1 - u) + h[j * n + i + 1] * u) * (1 - v) + (h[(j + 1) * n + i] * (1 - u) + h[(j + 1) * n + i + 1] * u) * v;
}
let terrainOffset = 0;
const groundAt = (x, y) => (GB ? sample(GB, x, y) : null) ?? sample(GW, x, y) ?? 0;

// ---------- renderer, scene ----------
const canvas = $('c');
// MSAA is fixed at context creation. Probe a tiny disposable context first.
function softwareGPU() {
  const probe = document.createElement('canvas');
  probe.width = probe.height = 1;
  const gl = probe.getContext('webgl2');
  if (!gl) return false;
  const ext = gl.getExtension('WEBGL_debug_renderer_info');
  const name = gl.getParameter(ext ? ext.UNMASKED_RENDERER_WEBGL : gl.RENDERER);
  gl.getExtension('WEBGL_lose_context')?.loseContext();
  return /swiftshader|llvmpipe|softpipe|software rasterizer|microsoft basic render/i.test(name);
}
const software = softwareGPU(), fullQuality = params.get('quality') === 'full';
const qualityURL = new URL(location.href);
if (fullQuality) qualityURL.searchParams.delete('quality');
else qualityURL.searchParams.set('quality', 'full');
$('qualityLabel').textContent = fullQuality ? 'Full detail' : 'Performance mode';
$('qualityLink').textContent = fullQuality ? 'Use performance mode' : 'Use full detail';
$('qualityLink').title = 'Reload with different graphics settings';
$('qualityLink').href = qualityURL.href;
const renderer = new THREE.WebGLRenderer({ canvas, antialias: fullQuality && !software, logarithmicDepthBuffer: true });
const fullRatio = Math.min(devicePixelRatio, software ? 1 : fullQuality ? 2 : 1.25);
renderer.setPixelRatio(fullRatio);
renderer.outputColorSpace = THREE.SRGBColorSpace;
renderer.shadowMap.enabled = true;
renderer.shadowMap.autoUpdate = false;
renderer.shadowMap.needsUpdate = true;
renderer.shadowMap.type = THREE.PCFSoftShadowMap;
const labelRenderer = new CSS2DRenderer();
labelRenderer.domElement.style.cssText = 'position:absolute;top:0;left:0;pointer-events:none;z-index:1';   // own stacking context: label z-order stays under the panels
document.body.appendChild(labelRenderer.domElement);

const SKY = new THREE.Color('#a9bccb');
const scene = new THREE.Scene(), labelScene = new THREE.Scene();
let ready = false, pending = false, dirty = true, moving = false;
scene.background = SKY;
scene.fog = new THREE.Fog(SKY, 3000, 12000);
const camera = new THREE.PerspectiveCamera(50, 1, 0.5, 60000);
const controls = new MapControls(camera, canvas);
controls.enableDamping = true;
controls.dampingFactor = 0.12;
controls.maxPolarAngle = Math.PI * 0.49;
controls.zoomToCursor = true;
controls.minDistance = 4;
controls.maxDistance = 25000;
scene.add(new THREE.HemisphereLight('#e4edf5', '#5d5040', 1.25));
const sun = new THREE.DirectionalLight('#fff3dc', 2.2);
const SUN_DIR = new THREE.Vector3(-0.45, 0.8, -0.4).normalize();
sun.castShadow = $('shadowOn').checked = fullQuality && !software;
sun.shadow.mapSize.setScalar(software ? 1024 : fullQuality ? 4096 : 2048);
sun.shadow.bias = -0.0004;
sun.shadow.normalBias = 0.4;
scene.add(sun, sun.target);

// ---------- terrain ----------
const texLoader = new THREE.TextureLoader();
async function texture(url) {
  const compact = !fullQuality && /^\/data\/tex-(world|base)\.jpg$/.test(url);
  const t = await texLoader.loadAsync(compact ? url + '?max=2048' : url)
    .catch(() => compact ? texLoader.loadAsync(url).catch(() => null) : null);
  if (!t) return null;
  t.colorSpace = THREE.SRGBColorSpace;
  t.anisotropy = Math.min(renderer.capabilities.getMaxAnisotropy(), fullQuality ? Infinity : software ? 1 : 4);
  return t;
}
const holeU = { value: new THREE.Vector4(1e9, 1e9, -1e9, -1e9) };
// Tiles share the full grid's attributes, including normals across tile edges.
// A separate index per tile lets both the frustum and raycaster skip whole areas.
const terrains = [], terrainSets = [];
function terrainMesh(g, tex, tb, hole) {
  const geo = new THREE.BufferGeometry(), { nx, ny } = g;
  const p = new THREE.BufferAttribute(new Float32Array(nx * ny * 3), 3);
  const uv = new THREE.BufferAttribute(new Float32Array(nx * ny * 2), 2);
  const cx = (g.west + g.east) / 2, cy = (g.north + g.south) / 2;
  const dx = (g.east - g.west) / (nx - 1), dy = (g.south - g.north) / (ny - 1);
  for (let y = 0, i = 0; y < ny; y++) for (let x = 0; x < nx; x++, i++) {
    p.setXYZ(i, x * dx - dx * (nx - 1) / 2, g.h[i], y * dy - dy * (ny - 1) / 2);
    uv.setXY(i, (p.getX(i) + cx - tb.west) / (tb.east - tb.west), 1 - (p.getZ(i) + cy - tb.north) / (tb.south - tb.north));
  }
  geo.setAttribute('position', p);
  geo.setAttribute('uv', uv);
  const indices = new Uint32Array((nx - 1) * (ny - 1) * 6);
  geo.setIndex(new THREE.BufferAttribute(indices, 1));
  const mat = new THREE.MeshLambertMaterial({ map: tex, color: tex ? '#ffffff' : '#7d8a6a' });
  if (hole) {
    mat.onBeforeCompile = (sh) => {
      sh.uniforms.uHole = holeU;
      sh.vertexShader = 'varying vec3 vWPos;\n' + sh.vertexShader.replace('#include <project_vertex>', '#include <project_vertex>\n  vWPos = (modelMatrix * vec4(transformed, 1.0)).xyz;');
      sh.fragmentShader = 'uniform vec4 uHole;\nvarying vec3 vWPos;\n' + sh.fragmentShader.replace('void main() {',
        'void main() {\n  if (vWPos.x > uHole.x && vWPos.x < uHole.z && vWPos.z > uHole.y && vWPos.z < uHole.w) discard;');
    };
  }
  const tiles = [];
  let offset = 0;
  for (let y = 0; y < ny - 1; y += 64) for (let x = 0; x < nx - 1; x += 64) {
    const endX = Math.min(nx - 1, x + 64), endY = Math.min(ny - 1, y + 64);
    const tile = new THREE.BufferGeometry();
    tile.setAttribute('position', p);
    tile.setAttribute('uv', uv);
    tile.boundingBox = new THREE.Box3();
    tile.boundingSphere = new THREE.Sphere();
    const mesh = new THREE.Mesh(tile, mat);
    mesh.position.set(cx - O.x, 0, cy - O.y);
    mesh.receiveShadow = true;
    scene.add(mesh);
    terrains.push(mesh);
    const indexFor = (step) => {
      const count = 6 * Math.ceil((endX - x) / step) * Math.ceil((endY - y) / step);
      const array = step === 1 ? indices.subarray(offset, offset + count) : new Uint32Array(count);
      if (step === 1) offset += count;
      let k = 0;
      for (let j = y; j < endY; j += step) for (let i = x; i < endX; i += step) {
        const a = j * nx + i, b = Math.min(j + step, endY) * nx + i, w = Math.min(step, endX - i);
        array[k++] = a; array[k++] = b; array[k++] = a + w;
        array[k++] = b; array[k++] = b + w; array[k++] = a + w;
      }
      return new THREE.BufferAttribute(array, 1);
    };
    const levels = { 1: indexFor(1) };
    tile.setIndex(levels[1]);
    tiles.push({ tile, mesh, x, y, endX, endY, levels, indexFor });
  }
  function refresh() {
    geo.computeVertexNormals();
    for (const { tile, x, y, endX, endY } of tiles) {
      tile.setAttribute('normal', geo.attributes.normal);
      let lo = Infinity, hi = -Infinity;
      for (let j = y; j <= endY; j++) for (let i = x; i <= endX; i++) {
        const h = p.getY(j * nx + i);
        lo = Math.min(lo, h); hi = Math.max(hi, h);
      }
      tile.boundingBox.min.set(p.getX(x), lo, p.getZ(y * nx));
      tile.boundingBox.max.set(p.getX(endX), hi, p.getZ(endY * nx));
      tile.boundingBox.getBoundingSphere(tile.boundingSphere);
    }
  }
  refresh();
  // One stride per grid keeps neighboring edges identical. Mesh picking follows the displayed index.
  let stride = 1;
  terrainSets.push({ g, geometry: geo, refresh, updateView(frustum, step) {
    // Flat tiles have loose bounding spheres, especially close to the horizon.
    for (const { tile, mesh } of tiles) {
      const bounds = viewBox.copy(tile.boundingBox).translate(mesh.position);
      mesh.visible = sea.visible && frustum.intersectsBox(bounds);
    }
    if (stride === step) return;
    stride = step;
    for (const { tile, levels, indexFor } of tiles) tile.setIndex(levels[step] ||= indexFor(step));
  } });
}
const mp = world.map;
const tw = tiles?.world, tbase = tiles?.base;
const worldTex = await texture('/data/' + (tw ? tw.image : mp.image));
const worldTB = tw || mp;
terrainMesh(GW, worldTex, worldTB, true);
if (GB) {
  const bt = tbase ? await texture('/data/' + tbase.image) : null;
  terrainMesh(GB, bt || worldTex, bt ? tbase : worldTB, false);
  holeU.value.set(GB.west - O.x + 6, GB.north - O.y + 6, GB.east - O.x - 6, GB.south - O.y - 6);
}

// sea to the horizon, just under the flattened sea surface of the terrain
const seaLevel = (tmeta.water || []).find((w) => w.from === 'sea')?.level ?? tmeta.minZ;
const sea = new THREE.Mesh(new THREE.PlaneGeometry(400000, 400000).rotateX(-Math.PI / 2), new THREE.MeshLambertMaterial({ color: '#0f314a' }));
sea.position.y = seaLevel - 1.2;
scene.add(sea); terrains.push(sea);

// ---------- buildings: one instanced mesh per building class and part ----------
const CATS = { production: 'Production', extraction: 'Extraction', power: 'Power', storage: 'Storage', transport: 'Stations',
  logistics: 'Splitters, mergers, pumps', special: 'HUB, MAM, Space Elevator, sink', vehicles: 'Vehicles', structure: 'Foundations, walls',
  player: 'You', other: 'Other' };
const GEO = { box: new THREE.BoxGeometry(1, 1, 1), cyl: new THREE.CylinderGeometry(0.5, 0.5, 1, 20) };
const layerObjs = {}, pickables = [], meshes = [];
const buildingMaterial = new THREE.MeshLambertMaterial();
const m4 = new THREE.Matrix4(), q = new THREE.Quaternion(), s = new THREE.Vector3(), col = new THREE.Color();
const baseBox = new THREE.Box3();
world.groups.forEach((g, gi) => {
  const im = new THREE.InstancedMesh(GEO[g.shape] || GEO.box, buildingMaterial, g.n);
  s.set(g.size[0], g.size[2], g.size[1]);
  col.set(g.color);
  for (let i = 0; i < g.n; i++) {
    const t = g.inst.slice(i * 7, i * 7 + 7);
    q.set(-t[3], -t[5], -t[4], t[6]);
    const p = V(t[0], t[1], t[2]);
    m4.compose(p, q, s);
    im.setMatrixAt(i, m4);
    im.setColorAt(i, col);
    if (['production', 'extraction', 'storage', 'special', 'transport'].includes(g.cat)) baseBox.expandByPoint(p);
  }
  im.userData = { kind: 'group', gi };
  im.castShadow = im.receiveShadow = true;
  im.computeBoundingSphere();
  scene.add(im);
  meshes[gi] = im;
  (layerObjs[g.cat] ||= []).push(im);
  pickables.push(im);
});
const instPos = (gi, ii) => { const t = world.groups[gi].inst; return V(t[ii * 7], t[ii * 7 + 1], t[ii * 7 + 2]); };
const KEY = (gi, ii) => gi * 100000 + ii;
const owner = new Map();   // instance -> { t: 'm' | 'c', k }
P.machines.forEach((m, k) => m.ref.forEach(([gi, ii]) => owner.set(KEY(gi, ii), { t: 'm', k })));
P.containers.forEach((c, k) => c.ref.forEach(([gi, ii]) => { if (!owner.has(KEY(gi, ii))) owner.set(KEY(gi, ii), { t: 'c', k }); }));
P.others ||= []; P.networks ||= [];
P.others.forEach((o, k) => o.ref.forEach(([gi, ii]) => { if (!owner.has(KEY(gi, ii))) owner.set(KEY(gi, ii), { t: 'o', k }); }));
const machineStore = new Map();   // machine index -> container index (stations are both)
P.containers.forEach((c, k) => { const r = c.ref[0] && owner.get(KEY(...c.ref[0])); if (r?.t === 'm') machineStore.set(r.k, k); });

// ---------- lines ----------
const LINES = { belts: ['Belts and lifts', '#f2c14e', 1.7], pipes: ['Pipes', '#3fa7d6', 1.9], hyper: ['Hypertubes', '#c29bf0', 3],
  rails: ['Rails', '#eeeeee', 3], power: ['Power lines', '#ff6f91', 1.1] };
const lineMats = [];
function lineLayer(key, arr, info = []) {
  if (!arr.length) return 0;
  const f = new Float32Array(arr.length);
  for (let i = 0; i < arr.length; i += 3) { f[i] = arr[i] - O.x; f[i + 1] = arr[i + 2]; f[i + 2] = arr[i + 1] - O.y; }
  const mat = new LineMaterial({ color: LINES[key][1], linewidth: LINES[key][2], transparent: true });
  lineMats.push(mat);
  const obj = new LineSegments2(new LineSegmentsGeometry().setPositions(f), mat);
  const ends = []; let n = 0; for (const [c] of info) ends.push((n += c));   // segment index -> its piece (lineInfo runs)
  obj.userData = { kind: 'line', key, info, ends };
  scene.add(obj); pickables.push(obj);
  (layerObjs['l_' + key] ||= []).push(obj);
  return arr.length / 6;
}
const LI = world.lineInfo || {};
const lineCount = { belts: lineLayer('belts', [...world.lines.belts, ...world.lines.lifts], [...(LI.belts || []), ...(LI.lifts || [])]) };
for (const k of ['pipes', 'hyper', 'rails', 'power']) lineCount[k] = lineLayer(k, world.lines[k], LI[k] || []);

// ---------- resource nodes ----------
const RES_COLOR = { 'Iron Ore': '#d4836c', 'Copper Ore': '#e8973a', Limestone: '#efe4c6', Coal: '#505050', 'Caterium Ore': '#f3d24a',
  'Raw Quartz': '#f28fd3', Sulfur: '#e9ea4c', Bauxite: '#ff5a36', Uranium: '#62ff5c', SAM: '#b56bff', 'Crude Oil': '#5b4b8a',
  'Nitrogen Gas': '#a6c8ff', Water: '#3fa7d6', Geyser: '#ff9a74' };
const PURITY = { impure: 4.5, normal: 6.5, pure: 9 };
const nodeGeo = new THREE.OctahedronGeometry(0.5, 0), ringGeo = new THREE.TorusGeometry(0.85, 0.07, 6, 28).rotateX(Math.PI / 2);
const ringMat = new THREE.MeshBasicMaterial({ color: '#ffffff' });
const nodesBy = {};
world.nodes.forEach((n, i) => (nodesBy[n.item] ||= []).push(i));
const nodeMesh = {};
const cave = (n) => { const g = groundAt(n.at[0], n.at[1]); return n.at[2] < g - 10 ? ` · underground (cave): z ${Math.round(n.at[2])} m, ${Math.round(g - n.at[2])} m below the marker` : ''; };
const nodePos = (n) => { const sz = PURITY[n.purity] || 6; return V(n.at[0], n.at[1], Math.max(n.at[2], groundAt(n.at[0], n.at[1])) + sz * 0.7 + 1.5); };
for (const [item, idx] of Object.entries(nodesBy)) {
  const c = RES_COLOR[item] || '#cccccc';
  const im = new THREE.InstancedMesh(nodeGeo, new THREE.MeshLambertMaterial({ color: c, emissive: c, emissiveIntensity: 0.35 }), idx.length);
  const used = idx.filter((i) => world.nodes[i].used);
  const rim = used.length ? new THREE.InstancedMesh(ringGeo, ringMat, used.length) : null;
  idx.forEach((ni, k) => {
    const n = world.nodes[ni], sz = PURITY[n.purity] || 6;
    m4.compose(nodePos(n), q.identity(), s.set(sz, sz * 1.4, sz));
    im.setMatrixAt(k, m4);
  });
  used.forEach((ni, k) => { const n = world.nodes[ni], sz = PURITY[n.purity] || 6; m4.compose(nodePos(n), q.identity(), s.set(sz, sz, sz)); rim.setMatrixAt(k, m4); });
  im.userData = { kind: 'nodes', idx };
  im.computeBoundingSphere();
  scene.add(im); pickables.push(im);
  if (rim) { rim.computeBoundingSphere(); scene.add(rim); }
  nodeMesh[item] = [im, rim].filter(Boolean);
  (layerObjs.nodes ||= []).push(im, ...(rim ? [rim] : []));
}

// ---------- labels (decluttered every few frames) ----------
const labels = [];
function addLabel(text, at, prio, cls = '', layer = 'labels', lift = 6) {
  const d = document.createElement('div');
  d.className = `lbl p${prio} ${cls}`; d.textContent = text;
  const o = new CSS2DObject(d);
  o.position.copy(V(at[0], at[1], Math.max(at[2], groundAt(at[0], at[1]) + lift)));
  o.userData = { prio, el: d, layer };
  labelScene.add(o);
  labels.push(o);
  (layerObjs[layer] ||= []).push(o);
  return o;
}
for (const l of world.labels) addLabel(l.text, l.at, l.prio, l.factory ? 'fac' : l.text.startsWith('★') ? 'me' : '');
let labelsOn = true, idsOn = true, plansApi = null;
let isolated = false;
const mutedWorld = new Map();
function isolatePlans(on) {
  if (on === isolated) return;
  isolated = on;
  invalidate(true);
  if (on) {
    for (const [key, objects] of Object.entries(layerObjs)) {
      if (key === 'plans') continue;
      for (const obj of objects) {
        if (obj.isCSS2DObject || mutedWorld.has(obj)) continue;
        mutedWorld.set(obj, obj.visible);
        obj.visible = false;
      }
    }
  } else {
    for (const [obj, visible] of mutedWorld) obj.visible = visible;
    mutedWorld.clear();
  }
}
$('plansOnly').checked = params.get('isolate') === '1';
$('plansOnly').onchange = () => isolatePlans($('plansOnly').checked);

// ---------- building ids: "CPG9" = type and number, the same ids as the save report; search also takes x,y ----------
const IDS = [], byTag = new Map(), idLabel = new Map();
const toks = (s) => String(s || '').toLowerCase().replace(/([a-z])(-?\d)/g, '$1 $2').split(/[\s,]+/).filter(Boolean);
const stateCls = (st) => (!st ? '' : st === 'running' ? 'run' : st.startsWith('output full') ? 'full' : st.startsWith('starved') ? 'starved' : 'partial');
const LOGI = /^(SPL|SSP|PSP|MRG|PMG|PMP|VLV|PJN) /;
const addId = (x, t, k) => {
  if (!x.tag || byTag.has(x.tag)) return;
  byTag.set(x.tag, IDS.length);
  IDS.push({ tag: x.tag, t, k, x, toks: toks(x.tag), xy: [Math.round(x.at[0]), Math.round(x.at[1])], text: `${x.name} ${x.recipe || ''} ${x.state || ''}`.toLowerCase() });
};
P.machines.forEach((m, k) => addId(m, 'm', k)); P.containers.forEach((c, k) => addId(c, 'c', k)); P.others.forEach((o, k) => addId(o, 'o', k));
for (const e of IDS) {
  const o = addLabel(e.tag, e.x.top || [e.x.at[0], e.x.at[1], e.x.at[2] + 4], 2, `id ${stateCls(e.x.state)}`, 'ids', 1);
  o.userData.reach = LOGI.test(e.tag) ? 70 : e.x.cat === 'vehicles' ? 120 : 220;
  idLabel.set(e.tag, o);
}
let selTag = null;
function markId(tag) {
  if (selTag && idLabel.get(selTag)) { const u = idLabel.get(selTag).userData; u.sel = false; u.el.classList.remove('sel'); }
  selTag = tag || null;
  if (selTag && idLabel.get(selTag)) { const u = idLabel.get(selTag).userData; u.sel = true; u.el.classList.add('sel'); }
}
function search(q) {   // an id ("CPG9", "cpg 9", "cpg"), x,y ("636,-913": nearest first, within 30 m), else names, recipes, states
  const qt = toks(q), ql = String(q || '').toLowerCase().trim(), nq = ql.replace(/[^a-z0-9]/g, '');
  if (!qt.length) return [];
  const xy = ql.match(/^(-?\d+(?:\.\d+)?)\s*[, ]\s*(-?\d+(?:\.\d+)?)$/);
  const out = [];
  IDS.forEach((e, i) => {
    const t = e.tag.toLowerCase(), d = xy ? Math.hypot(e.xy[0] - +xy[1], e.xy[1] - +xy[2]) : Infinity;
    const score = t === nq ? 0 : d <= 30 ? 1 + d / 100 : nq && t.startsWith(nq) && /^[a-z]+\d*$/.test(nq) ? 2 : e.text.includes(ql) ? 3 : -1;
    if (score >= 0) out.push({ i, score });
  });
  return out.sort((a, b) => a.score - b.score || IDS[a.i].tag.localeCompare(IDS[b.i].tag, 'en', { numeric: true }));
}
const cpos = new THREE.Vector3();
function declutter() {
  const placed = [], W = innerWidth, H = innerHeight;
  const d0 = camera.position.distanceTo(controls.target);
  const pr = (o) => (o.userData.sel ? 99 : o.userData.prio);
  const candidates = [];
  for (const o of labels) {
    const u = o.userData;
    o.visible = false;
    if ((isolated && u.layer !== 'plans') || u.hidden || (!u.always && !u.sel && !(u.layer === 'ids' ? idsOn : labelsOn))) continue;
    const reach = u.always || u.sel ? 1e9 : u.reach ?? (u.prio >= 9 ? 1e9 : u.prio >= 6 ? 5000 : u.prio >= 4 ? 2500 : 9000);
    u.d = camera.position.distanceToSquared(o.position);
    if (u.d >= reach * reach || (u.prio === 3 && d0 < 250)) continue;
    cpos.copy(o.position).project(camera);
    if (cpos.z < -1 || cpos.z >= 1 || Math.abs(cpos.x) >= 1.05 || Math.abs(cpos.y) >= 1.05) continue;
    u.x = ((cpos.x + 1) / 2) * W; u.y = ((1 - cpos.y) / 2) * H;
    candidates.push(o);
  }
  for (const o of candidates.sort((a, b) => pr(b) - pr(a) || a.userData.d - b.userData.d)) {
    const u = o.userData, { x, y } = u, w = (u.w ||= u.el.offsetWidth || u.el.textContent.length * 7 + 12), h = 17;
    let ok = true;
    for (const r of placed) if (Math.abs(r.x - x) < (r.w + w) / 2 + 3 && Math.abs(r.y - y) < h + 1) { ok = false; break; }
    if (ok) placed.push({ x, y, w });
    o.visible = ok;
  }
}

// ---------- highlight ----------
const ROLE = { make: ['#3ddc84', 'makes it'], up: ['#5aa9ff', 'upstream supply'], use: ['#ffa94d', 'uses it'], store: ['#d77dff', 'stores it'],
  low: ['#ff5c5c', 'below 50%'], pick: ['#ffffff', 'selected'], fac: ['#3ddc84', 'in the factory'] };
const DIM = new THREE.Color('#3b4048'), DIMS = new THREE.Color('#5d636b');
function paint(fn, roles) {
  invalidate();
  meshes.forEach((im, gi) => {
    const g = world.groups[gi];
    for (let ii = 0; ii < g.n; ii++) {
      const c = fn ? fn(gi, ii) : null;
      if (c) col.set(c); else if (fn) col.copy(g.cat === 'structure' ? DIMS : DIM); else col.set(g.color);
      im.setColorAt(ii, col);
    }
    im.instanceColor.needsUpdate = true;
  });
  for (const lm of lineMats) lm.opacity = fn ? 0.3 : 1;
  const lg = $('legend');
  if (fn && roles) {
    lg.innerHTML = roles.map((r) => `<span class="sw" style="background:${ROLE[r][0]}"></span> ${ROLE[r][1]} &nbsp; `).join('') + '<button id="clearHl">Clear (Esc)</button>';
    lg.style.display = 'block';
    $('clearHl').onclick = clearAll;
  } else lg.style.display = 'none';
}
const roleFn = (mRole, cRole) => (gi, ii) => {
  const r = owner.get(KEY(gi, ii));
  if (!r) return null;
  const role = r.t === 'm' ? mRole.get(r.k) || (machineStore.has(r.k) && cRole?.get(machineStore.get(r.k))) : cRole?.get(r.k);
  return role ? ROLE[role][0] : null;
};

// ---------- production chains ----------
const makers = new Map(), users = new Map();
const push = (mp_, k, v) => { if (!mp_.has(k)) mp_.set(k, []); mp_.get(k).push(v); };
P.machines.forEach((m, k) => { for (const [it] of m.out) push(makers, it, k); for (const [it] of m.in) push(users, it, k); });
const balOf = new Map(P.balance.map((b) => [b.item, b]));
const totOf = new Map(P.totals.map((t) => [t.item, t]));
function chain(item) {
  const role = new Map();
  for (const k of makers.get(item) || []) role.set(k, 'make');
  for (const k of users.get(item) || []) if (!role.has(k)) role.set(k, 'use');
  const seen = new Set([item]), levels = [];
  let q_ = [...(makers.get(item) || [])];
  while (q_.length) {
    const next = [], lvl = [];
    for (const k of q_) for (const [it] of P.machines[k].in) {
      if (seen.has(it)) continue;
      seen.add(it); lvl.push(it);
      for (const k2 of makers.get(it) || []) if (!role.has(k2)) { role.set(k2, 'up'); next.push(k2); }
    }
    if (lvl.length) levels.push(lvl);
    q_ = next;
  }
  const stores = new Map();
  P.containers.forEach((c, k) => { if (c.items[item] > 0) stores.set(k, 'store'); });
  return { role, levels, stores };
}
const recipeSummary = (ks) => {
  const by = {};
  for (const k of ks) { const m = P.machines[k], key = `${m.name} (${m.recipe})`; (by[key] ||= []).push(m); }
  return Object.entries(by).sort((a, b) => b[1].length - a[1].length)
    .map(([key, ms]) => `${ms.length} × ${esc(key)} <span class="dim">${pct(ms.reduce((a, m) => a + m.util, 0) / ms.length)}</span>`).join('<br>');
};
const chipI = (it, extra = '') => `<span class="chip" data-item="${esc(it)}">${esc(it)}${extra}</span>`;
function showChain(item, fit = true) {
  const { role, levels, stores } = chain(item);
  paint(roleFn(role, stores), ['make', 'up', 'use', 'store']);
  const b = balOf.get(item), t = totOf.get(item);
  const mk = [...role].filter(([, r]) => r === 'make').map(([k]) => k), us = [...role].filter(([, r]) => r === 'use').map(([k]) => k);
  const u = b?.unit === 'm3' ? ' m³' : '';
  card(`<h3>${esc(item)}</h3>
    ${b ? `<div>Made <b>${f1(b.madeNow)}</b>${u}/min now <span class="dim">(max ${f1(b.madeMax)})</span> · used <b>${f1(b.usedNow)}</b> <span class="dim">(max ${f1(b.usedMax)})</span> ·
      net <b class="${b.netNow >= 0 ? 'pos' : 'neg'}">${b.netNow > 0 ? '+' : ''}${f1(b.netNow)}</b></div>` : '<div class="dim">Not made or used by any machine.</div>'}
    <div>In storage: <b>${f1(t?.stored || 0)}</b>${u} in ${t?.places || 0} places · in machine buffers ${f1(t?.inMachines || 0)}</div>
    <h2>Made by</h2><div>${recipeSummary(mk) || '<span class="dim">nothing: brought in by hand, trucks, trains or drones</span>'}</div>
    <h2>Used by</h2><div>${recipeSummary(us) || '<span class="dim">nothing</span>'}</div>
    ${levels.length ? `<h2>Upstream, step by step</h2>${levels.map((l, i) => `<div>${i + 1}. ${l.map((it) => chipI(it)).join('')}</div>`).join('')}` : ''}`);
  const near = [...mk, ...us].length ? [...mk, ...us] : [...role.keys()];   // frame the makers and users; upstream may be far away
  if (fit) fitTo(near.flatMap((k) => P.machines[k].ref.slice(0, 1)).concat(near.length ? [] : [...stores.keys()].flatMap((k) => P.containers[k].ref.slice(0, 1))));
  markRow('balance', item); markRow('inventory', item);
}
function showStored(item) {
  const { stores } = chain(item);
  paint(roleFn(new Map(), stores), ['store']);
  const list = [...stores.keys()].map((k) => P.containers[k]).sort((a, b) => b.items[item] - a.items[item]);
  card(`<h3>${esc(item)}: where it is stored</h3>
    <div>${f1(totOf.get(item)?.stored || 0)} in ${list.length} places. ${chipI(item, ' → production chain')}</div><h2>Places</h2>
    ${list.map((c) => `<div class="row" data-cont="${P.containers.indexOf(c)}"><span>${esc(c.name)}</span><span class="n">${f1(c.items[item])}</span></div>`).join('')}`);
  fitTo(list.flatMap((c) => c.ref.slice(0, 1)));
  markRow('inventory', item);
}

// ---------- cards: details of what you select ----------
function card(html) { $('cardBody').innerHTML = html; $('card').style.display = 'block'; }
function clearAll() { paint(null); $('card').style.display = 'none'; markRow('balance', null); markRow('inventory', null); markId(null); plansApi?.clear(); }
$('cardX').onclick = clearAll;
const io = (arr) => arr.map(([it, r, u]) => `${chipI(it)} <span class="dim">${f1(r)}${u === 'm3' ? ' m³' : ''}/min</span>`).join(' ') || '<span class="dim">-</span>';
const items = (o) => Object.entries(o || {}).sort((a, b) => b[1] - a[1]).map(([it, n]) => `${chipI(it)} <span class="dim">${f1(n)}</span>`).join(' ') || '<span class="dim">empty</span>';
const chipT = (t) => (t ? `<span class="chip tag" data-find="${esc(t)}">${esc(t)}</span>` : '');
const tagH = (t) => (t ? `<span class="tag">${esc(t)}</span> ` : '');
const why = (m) => (m.state && m.state !== 'running' ? `<div>Why: <b class="${stateCls(m.state) === 'partial' ? '' : 'neg'}">${esc(m.state)}</b></div>` : '');
function netHtml(id) {
  const n = P.networks.find((x) => x.id === id);
  if (!n) return '';
  return `<h2>Pipe network</h2><div>${esc(n.id)}: supply <b>${f1(n.supply)}</b> of demand <b>${f1(n.demand)}</b> m³/min${n.short > 0 ? ` · <b class="neg">short ${f1(n.short)}</b>` : ''}</div>
    <div>${n.machines.map(chipT).join('')}</div>`;
}
const where = (at) => `<div class="dim">x ${Math.round(at[0])}, y ${Math.round(at[1])}, z ${Math.round(at[2])} m · ${dist(at)} from the HUB</div>`;
const dist = (at) => { const d = Math.hypot(at[0] - O.x, at[1] - O.y); return d >= 1000 ? `${(d / 1000).toFixed(1)} km ${dir(at)}` : `${Math.round(d)} m ${dir(at)}`; };
const dir = (at) => ['N', 'NE', 'E', 'SE', 'S', 'SW', 'W', 'NW'][(Math.round((Math.atan2(at[0] - O.x, -(at[1] - O.y)) * 180) / Math.PI / 45) + 8) % 8];
function showMachine(k) {
  const m = P.machines[k];
  paint(roleFn(new Map([[k, 'pick']]), null), ['pick']);
  const store = machineStore.has(k) ? P.containers[machineStore.get(k)] : null;
  markId(m.tag);
  card(`<h3>${tagH(m.tag)}${esc(m.name)} · ${esc(m.recipe || '')}</h3>
    <div>${m.factory ? `Factory <span class="chip" data-factory="${esc(m.factory)}">${esc(m.factory)}</span> · ` : ''}clock ${pct(m.clock)} · productivity <b class="${m.util < 0.5 ? 'neg' : 'pos'}">${pct(m.util)}</b> <span class="dim">(last ~5 min)</span></div>
    ${why(m)}<h2>In</h2><div>${io(m.in)}</div><h2>Out</h2><div>${io(m.out)}</div>
    <h2>Buffers now</h2><div>${items(m.buffer)}</div>${store ? `<h2>Station inventory</h2><div>${items(store.items)}</div>` : ''}${netHtml(m.network)}${where(m.at)}`);
}
function showContainer(k) {
  const c = P.containers[k];
  paint(roleFn(new Map(), new Map([[k, 'pick']])), ['pick']);
  markId(c.tag);
  card(`<h3>${tagH(c.tag)}${esc(c.name)}</h3><div>${items(c.items)}</div><div class="dim" style="margin-top:4px">Click an item for its chain.</div>${where(c.at)}`);
}
const keysOf = (refs) => new Set(refs.map(([gi, ii]) => KEY(gi, ii)));
function showOther(k) {
  const o = P.others[k], ks = keysOf(o.ref);
  paint((gi, ii) => (ks.has(KEY(gi, ii)) ? ROLE.pick[0] : null), ['pick']);
  markId(o.tag);
  const itemOrText = (it) => (balOf.has(it) || totOf.has(it) ? chipI(it) : `<b>${esc(it)}</b>`);
  card(`<h3>${tagH(o.tag)}${esc(o.name)}</h3>${o.rules?.length ? `<h2>Sort rules</h2>${o.rules.map(([out, it]) => `<div>${esc(out)}: ${itemOrText(it)}</div>`).join('')}<div class="dim">Outputs as named in the save.</div>` : ''}${where(o.at)}`);
}
function selectId(i, go = true) {
  const e = IDS[i];
  if (!e) return;
  (e.t === 'm' ? showMachine : e.t === 'c' ? showContainer : showOther)(e.k);
  if (!go) return;
  const b = new THREE.Box3();   // frame the whole building: every part, and its id label above it
  for (const [gi, ii] of e.x.ref || []) { const g = world.groups[gi], p = instPos(gi, ii), h = Math.max(...g.size) / 2; b.expandByPoint(p.clone().addScalar(h)); b.expandByPoint(p.clone().addScalar(-h)); }
  if (b.isEmpty()) b.expandByPoint(V(...e.x.at));
  if (e.x.top) b.expandByPoint(V(...e.x.top));
  const sz = b.getSize(new THREE.Vector3());
  fly(b.getCenter(new THREE.Vector3()), Math.max(LOGI.test(e.tag) ? 45 : 55, Math.max(sz.x, sz.y, sz.z) * 1.9 + 15), 0.6);
}
function showNet(i) {
  const n = P.networks[i], ms = new Set(n.machines);
  const role = new Map();
  P.machines.forEach((m, k) => { if (ms.has(m.tag)) role.set(k, m.kind === 'extraction' ? 'make' : stateCls(m.state) === 'starved' ? 'low' : 'use'); });
  paint(roleFn(role, null), ['make', 'use', 'low']);
  card(`<h3>${esc(n.id)}</h3>${netHtml(n.id).replace(/^<h2>Pipe network<\/h2>/, '')}<div class="dim" style="margin-top:4px">Full rates of the extractors and machines joined by this pipe. Green: extractors, orange: users, red: starved.</div>`);
  fitTo([...role.keys()].flatMap((k) => P.machines[k].ref.slice(0, 1)));
}
function showNode(ni) {
  const n = world.nodes[ni];
  const miner = P.machines.find((m) => m.kind === 'extraction' && Math.hypot(m.at[0] - n.at[0], m.at[1] - n.at[1]) < 8);
  card(`<h3>${esc(n.item)} node · ${esc(n.purity)}</h3>
    <div>${n.used ? `Mined by ${esc(miner ? `${miner.tag ? miner.tag + ' · ' : ''}${miner.name}, ${f1(miner.out[0]?.[1] || 0)}/min, productivity ${pct(miner.util)}` : 'one of your extractors')}` : '<b class="pos">Free</b>'} · ${esc(n.kind)}</div>
    ${cave(n) ? `<div class="warn">${esc(cave(n).slice(3))}</div>` : ''}${where(n.at)}`);
  fly(nodePos(n), 160);
}
function showFactory(id) {
  const f = P.factories.find((x) => x.id === id);
  const ks = P.machines.map((m, k) => (m.factory === id ? k : -1)).filter((k) => k >= 0);
  paint(roleFn(new Map(ks.map((k) => [k, P.machines[k].util < 0.5 ? 'low' : 'fac'])), null), ['fac', 'low']);
  card(`<h3>${esc(f.id)}: ${esc(f.name)}</h3><div>${f.n} machines · average productivity ${f.util}%</div>
    <h2>Makes, net per minute now</h2><div>${f.products.map(([it, r]) => chipI(it, ` <span class="dim">${f1(r)}</span>`)).join(' ') || '<span class="dim">-</span>'}</div>
    <h2>Needs from outside</h2><div>${f.inputs.map(([it, r]) => chipI(it, ` <span class="dim">${f1(r)}</span>`)).join(' ') || '<span class="dim">-</span>'}</div>
    <h2>Machines</h2><div>${recipeSummary(ks)}</div>`);
  fitTo(ks.flatMap((k) => P.machines[k].ref.slice(0, 1)));
}
function showLow(recipe) {
  const ks = P.machines.map((m, k) => (m.recipe === recipe && m.util < 0.5 ? k : -1)).filter((k) => k >= 0);
  paint(roleFn(new Map(ks.map((k) => [k, 'low'])), null), ['low']);
  const m = P.machines[ks[0]];
  card(`<h3>${esc(recipe)}: ${ks.length} below 50%</h3><div>${esc(m.name)} · productivity ${ks.map((k) => pct(P.machines[k].util)).join(', ')}</div>
    <h2>Needs</h2><div>${io(m.in)}</div>
    <h2>Machines</h2>${ks.map((k) => { const x = P.machines[k]; return `<div class="row" data-find="${esc(x.tag || '')}"><b class="tag">${esc(x.tag || '-')}</b><span class="n">${pct(x.util)}</span></div><div class="dim">${esc(x.state || '')}</div>`; }).join('')}`);
  fitTo(ks.flatMap((k) => P.machines[k].ref.slice(0, 1)));
}
document.addEventListener('click', (e) => {
  const el = e.target.closest('[data-item],[data-factory],[data-cont],[data-node],[data-low],[data-stored],[data-find],[data-id],[data-net]');
  if (!el) return;
  if (el.dataset.find !== undefined) { if (byTag.has(el.dataset.find)) selectId(byTag.get(el.dataset.find)); }
  else if (el.dataset.id !== undefined) selectId(+el.dataset.id);
  else if (el.dataset.net !== undefined) showNet(+el.dataset.net);
  else if (el.dataset.item) showChain(el.dataset.item);
  else if (el.dataset.stored) showStored(el.dataset.stored);
  else if (el.dataset.factory) showFactory(el.dataset.factory);
  else if (el.dataset.cont) { const k = +el.dataset.cont; showContainer(k); flyRef(P.containers[k].ref[0], 60); }
  else if (el.dataset.node) showNode(+el.dataset.node);
  else if (el.dataset.low) showLow(el.dataset.low);
});

// ---------- panel ----------
$('title').textContent = `${M.session || M.file} · tier ${M.tier}`;
$('sub').innerHTML = `Saved ${esc(M.saved)} · played ${esc(M.play)}<br>Designer ${esc(M.designer)} · Space Elevator ${esc(M.spaceElevator?.current)} delivered, next ${esc(M.spaceElevator?.target)}`;
$('credit').textContent = mp.credit + (tiles ? '' : ' (wiki map image)') + (tmeta.source.startsWith('approximate') ? ' · terrain heights approximate' : ' · terrain: ' + tmeta.source.split(';')[0]);
$('terrainNote').textContent = tmeta.source.startsWith('approximate') ? 'Heights are approximate (interpolated from ground samples; your buildings and rails pull the ground to them). The imagery is exact. Use the offset if the ground hides something.' : '';
function renderFind() {
  const q = $('find').value, res = search(q), box = $('findRes');
  const itemsHit = q.trim().length > 1 ? [...new Set([...balOf.keys(), ...totOf.keys()])].filter((it) => it.toLowerCase().includes(q.trim().toLowerCase())).slice(0, 3) : [];
  if (!q.trim()) { box.style.display = 'none'; return; }
  box.innerHTML = itemsHit.map((it) => `<div class="row" data-item="${esc(it)}"><span class="dim">item</span><span>${esc(it)}</span><span class="n">chain →</span></div>`).join('') +
    res.slice(0, 30).map(({ i }) => { const e = IDS[i], x = e.x; return `<div class="row" data-id="${i}"><b class="tag">${esc(e.tag)}</b><span>${esc(x.name)}${x.recipe ? ` · ${esc(x.recipe)}` : ''}</span>
      <span class="n">${x.util !== undefined ? `<span class="${stateCls(x.state) === 'run' ? 'pos' : stateCls(x.state) === 'partial' ? '' : 'neg'}">${pct(x.util)}</span>` : ''}</span></div>`; }).join('') +
    (res.length > 30 ? `<div class="dim">${res.length - 30} more: type more of the id</div>` : '') + (!res.length && !itemsHit.length ? '<div class="dim">nothing found</div>' : '');
  box.style.display = 'block';
}
$('find').oninput = renderFind;
$('find').onkeydown = (e) => { if (e.key === 'Enter') { const r = search($('find').value)[0]; if (r) selectId(r.i); } else if (e.key === 'Escape') { $('find').value = ''; renderFind(); $('find').blur(); } };
document.querySelectorAll('#tabs button').forEach((b) => (b.onclick = () => tab(b.dataset.tab)));
function tab(name) {
  isolatePlans(name === 'plans' && $('plansOnly').checked);
  document.querySelectorAll('#tabs button').forEach((x) => x.classList.toggle('on', x.dataset.tab === name));
  document.querySelectorAll('section').forEach((x) => x.classList.toggle('on', x.id === 'tab-' + name));
}
// layers
const counts = {};
for (const g of world.groups) counts[g.cat] = (counts[g.cat] || 0) + g.n;
const catColor = (c) => world.groups.find((g) => g.cat === c && !/PowerPole|ConveyorAttachment|#1|#2/.test(g.key))?.color || world.groups.find((g) => g.cat === c)?.color || '#999';
const layerRows = [
  ...Object.keys(CATS).filter((c) => counts[c]).map((c) => [c, CATS[c], catColor(c), counts[c]]),
  ...Object.keys(LINES).filter((k) => layerObjs['l_' + k]).map((k) => ['l_' + k, LINES[k][0], LINES[k][1], lineCount[k]]),
  ['nodes', 'Resource nodes', RES_COLOR.Bauxite, world.nodes.length],
  ['labels', 'Labels', '#ffffff', world.labels.length],
  ['ids', 'Building ids (near the camera)', '#9aa3ad', IDS.length],
];
for (const [key, name, color, n] of layerRows) {
  const el = document.createElement('label');
  el.className = 'layer';
  el.innerHTML = `<input type="checkbox" checked><span class="sw" style="background:${color}"></span>${esc(name)}<span class="n">${n.toLocaleString('en-US')}</span>`;
  el.querySelector('input').onchange = (e) => {
    invalidate(key in CATS);
    if (key === 'labels') labelsOn = e.target.checked;
    else if (key === 'ids') idsOn = e.target.checked;
    else for (const o of layerObjs[key] || []) o.visible = e.target.checked;
  };
  $('layers').appendChild(el);
}
$('terrainOn').onchange = (e) => { for (const t of terrains) t.visible = e.target.checked; invalidate(); };
$('shadowOn').onchange = (e) => { sun.castShadow = e.target.checked; invalidate(true); };
$('off').oninput = (e) => { terrainOffset = +e.target.value; for (const t of terrains) t.position.y = terrainOffset; $('offV').textContent = e.target.value; invalidate(); };
const terrainMaterials = new Set(terrains.map(t => t.material));
$('opa').oninput = (e) => {
  for (const mat of terrainMaterials) {
    mat.opacity = +e.target.value;
    const transparent = mat.opacity < 0.99;
    if (mat.transparent === transparent) continue;
    mat.transparent = transparent; mat.depthWrite = !transparent; mat.needsUpdate = true;
  }
  invalidate();
};
// production
const pw = P.power;
const genLow = P.machines.filter((m) => m.kind === 'power' && m.state !== 'running').sort((a, b) => a.util - b.util);
$('powerLine').innerHTML = `Power: <b>${pw.nowMW}</b> MW generated now of ${pw.maxMW} MW installed (${Object.entries(pw.generators).map(([k, v]) => `${v} × ${esc(k)}`).join(', ')}).` +
  (genLow.length ? `<h2>Generators below full power (${genLow.length})</h2>` + genLow.map((m) => `<div class="row" data-find="${esc(m.tag || '')}"><b class="tag">${esc(m.tag || '-')}</b><span class="n">${pct(m.util)}</span></div><div class="dim">${esc(m.state)}</div>`).join('') : '');
const shortNets = P.networks.map((n, i) => [n, i]).filter(([n]) => n.short > 0);
$('nets').innerHTML = shortNets.map(([n, i]) => `<div class="row" data-net="${i}"><span>${esc(n.id)}</span><span class="n neg">${f1(n.supply)} of ${f1(n.demand)}</span></div>`).join('') || '<span class="dim">none</span>';
$('factories').innerHTML = P.factories.map((f) => `<div class="row" data-factory="${esc(f.id)}"><b>${esc(f.id)}</b><span>${esc(f.name)}</span><span class="n">${f.n} · ${f.util}%</span></div>`).join('');
let balSort = ['madeNow', -1];
function renderBalance() {
  const flt = $('balFilter').value.toLowerCase();
  const rows = P.balance.filter((b) => b.item.toLowerCase().includes(flt)).sort((a, b) => (a[balSort[0]] > b[balSort[0]] ? 1 : a[balSort[0]] < b[balSort[0]] ? -1 : 0) * balSort[1]);
  const th = (k, t, tip) => `<th data-sort="${k}" title="${tip}">${t}${balSort[0] === k ? (balSort[1] < 0 ? ' ▾' : ' ▴') : ''}</th>`;
  $('balance').innerHTML = `<tr>${th('item', 'Item', 'item')}${th('madeNow', 'Made', 'made per minute now (max in the tooltip)')}${th('usedNow', 'Used', 'used per minute now')}${th('netNow', 'Net', 'made minus used, now')}${th('stock', 'Stock', 'in storage')}</tr>` +
    rows.map((b) => `<tr class="click" data-item="${esc(b.item)}" title="max: made ${f1(b.madeMax)}, used ${f1(b.usedMax)} · ${b.makers} makers, ${b.users} users">
      <td>${esc(b.item)}${b.unit === 'm3' ? ' <span class="dim">m³</span>' : ''}</td><td>${f1(b.madeNow)}</td><td>${f1(b.usedNow)}</td>
      <td class="${b.netNow > 0.05 ? 'pos' : b.netNow < -0.05 ? 'neg' : 'dim'}">${b.netNow > 0 ? '+' : ''}${f1(b.netNow)}</td><td class="dim">${f1(totOf.get(b.item)?.stored || 0)}</td></tr>`).join('');
}
for (const b of P.balance) b.stock = totOf.get(b.item)?.stored || 0;
$('balance').onclick = (e) => { const t = e.target.closest('th'); if (!t) return; const k = t.dataset.sort; balSort = [k, balSort[0] === k ? -balSort[1] : k === 'item' ? 1 : -1]; renderBalance(); };
$('balFilter').oninput = renderBalance;
renderBalance();
const lowBy = {};
P.machines.forEach((m) => { if (m.kind !== 'power' && m.util < 0.5 && m.recipe) (lowBy[m.recipe] ||= []).push(m); });
$('low').innerHTML = Object.entries(lowBy).sort((a, b) => b[1].length - a[1].length).map(([r, ms]) => `<div class="row" data-low="${esc(r)}"><span>${ms.length} × ${esc(ms[0].name)}</span><span>${esc(r)}</span>
  <span class="n">${pct(ms.reduce((a, m) => a + m.util, 0) / ms.length)}</span></div>`).join('') || '<span class="dim">none</span>';
// inventory
const stored = P.totals.filter((t) => t.stored > 0);
$('invLine').innerHTML = `${P.containers.filter((c) => Object.keys(c.items).length).length} of ${P.containers.length} storage places hold something (containers, HUB, stations, tanks).`;
function renderInv() {
  const flt = $('invFilter').value.toLowerCase();
  const mx = Math.max(...stored.map((t) => t.stored), 1);
  $('inventory').innerHTML = '<tr><th>Item</th><th>Stored</th><th>Places</th><th title="inside machines: input and output buffers">Machines</th><th title="net per minute now">Net</th></tr>' +
    stored.filter((t) => t.item.toLowerCase().includes(flt)).map((t) => { const b = balOf.get(t.item); return `<tr class="click" data-stored="${esc(t.item)}">
      <td>${esc(t.item)}<div class="bar"><i style="width:${(Math.sqrt(t.stored / mx) * 100).toFixed(1)}%;background:#d77dff"></i></div></td><td>${f1(t.stored)}</td><td>${t.places}</td><td class="dim">${f1(t.inMachines)}</td>
      <td class="${b ? (b.netNow > 0.05 ? 'pos' : b.netNow < -0.05 ? 'neg' : 'dim') : 'dim'}">${b ? (b.netNow > 0 ? '+' : '') + f1(b.netNow) : '-'}</td></tr>`; }).join('');
}
$('invFilter').oninput = renderInv;
renderInv();
$('places').innerHTML = P.containers.map((c, k) => [c, k]).filter(([c]) => Object.keys(c.items).length).sort((a, b) => Object.values(b[0].items).reduce((x, y) => x + y, 0) - Object.values(a[0].items).reduce((x, y) => x + y, 0))
  .map(([c, k]) => `<div class="row" data-cont="${k}"><span>${esc(c.name)}</span><span class="dim">${esc(Object.entries(c.items).sort((a, b) => b[1] - a[1]).slice(0, 3).map(([i, n]) => `${f1(n)} ${i}`).join(', '))}</span></div>`).join('');
// resources
const RES_ORDER = ['Bauxite', 'Raw Quartz', 'Sulfur', 'Caterium Ore', 'Coal', 'Iron Ore', 'Copper Ore', 'Limestone', 'Crude Oil', 'Water', 'Nitrogen Gas', 'SAM', 'Uranium', 'Geyser'];
const resKeys = Object.keys(nodesBy).sort((a, b) => ((RES_ORDER.indexOf(a) + 99) % 99) - ((RES_ORDER.indexOf(b) + 99) % 99) || a.localeCompare(b));
$('resources').innerHTML = resKeys.map((item) => {
  const idx = nodesBy[item], used = idx.filter((i) => world.nodes[i].used).length;
  const free = idx.filter((i) => !world.nodes[i].used).sort((a, b) => Math.hypot(world.nodes[a].at[0] - O.x, world.nodes[a].at[1] - O.y) - Math.hypot(world.nodes[b].at[0] - O.x, world.nodes[b].at[1] - O.y));
  const byP = (p) => idx.filter((i) => world.nodes[i].purity === p).length;
  return `<div class="res"><label class="layer"><input type="checkbox" data-res="${esc(item)}" checked><span class="sw" style="background:${RES_COLOR[item] || '#ccc'}"></span><b>${esc(item)}</b>
    <span class="n">${idx.length} nodes · ${used} yours</span></label>
    <div class="dim">${byP('pure')} pure, ${byP('normal')} normal, ${byP('impure')} impure${free.length ? ' · nearest free:' : ' · none free'}</div>
    ${free.slice(0, 3).map((i) => { const n = world.nodes[i], dz = n.at[2] - (M.hub?.[2] ?? 0); return `<div class="row grid3" data-node="${i}"><span>${esc(n.purity)}</span><span>${dist(n.at)}</span><span class="n">${dz >= 0 ? '+' : ''}${Math.round(dz)} m vs HUB</span></div>`; }).join('')}</div>`;
}).join('');
document.querySelectorAll('[data-res]').forEach((cb) => (cb.onchange = (e) => { for (const o of nodeMesh[cb.dataset.res]) o.visible = e.target.checked; invalidate(); e.stopPropagation(); }));
function markRow(table, item) { document.querySelectorAll(`#${table} tr`).forEach((tr) => tr.classList.toggle('sel', !!item && (tr.dataset.item === item || tr.dataset.stored === item))); }

// ---------- camera ----------
let anim = null;
function fly(target, dist_, elev = 0.75, az = null, instant = false) {
  invalidate();
  const off = camera.position.clone().sub(controls.target);
  const a = az ?? (off.lengthSq() > 1 ? Math.atan2(off.x, off.z) : 0.6);
  const to = new THREE.Vector3(target.x + dist_ * Math.cos(elev) * Math.sin(a), target.y + dist_ * Math.sin(elev), target.z + dist_ * Math.cos(elev) * Math.cos(a));
  if (instant) { controls.target.copy(target); camera.position.copy(to); controls.update(); return; }
  anim = { t0: performance.now(), fromP: camera.position.clone(), fromT: controls.target.clone(), toP: to, toT: target.clone() };
}
const flyRef = (ref, d) => ref && fly(instPos(...ref), d);
function fitTo(refs) {
  if (!refs.length) return;
  const b = new THREE.Box3();
  for (const r of refs) b.expandByPoint(instPos(...r));
  const c = b.getCenter(new THREE.Vector3()), sz = b.getSize(new THREE.Vector3());
  fly(c, Math.max(80, Math.max(sz.x, sz.z) * 1.15 + 60));
}
const hubV = M.hub ? V(...M.hub) : new THREE.Vector3();
const views = {
  hub: (i) => fly(hubV, 380, 0.62, 0.7, i),
  warehouse: (i) => fly(V(1012, -848, 146), 218, 0.44, -1.01, i),
  southrail: (i) => fly(V(1190, -128, 154), 1310, 0.98, -1.48, i),
  yard: (i) => fly(V(1290, 584, 175), 146, 0.49, 0.7, i),
  coal8: (i) => fly(V(545, -987, 104), 260, 0.86, 0.1, i),
  hubgrid: (i) => fly(V(599, -825, 104), 249, 1.04, 0.4, i),
  utility: (i) => fly(V(591, -611, 121), 128, 0.59, 0.65, i),
  base: (i) => { const c = baseBox.getCenter(new THREE.Vector3()), sz = baseBox.getSize(new THREE.Vector3()); fly(c, Math.max(sz.x, sz.z) * 0.95 + 200, 0.8, 0.5, i); },
  me: (i) => M.player && fly(V(...M.player), 120, 0.5, null, i),
  plan: (i) => { const c = baseBox.getCenter(new THREE.Vector3()), sz = baseBox.getSize(new THREE.Vector3()); fly(c, Math.max(sz.x, sz.z) * 0.9 + 120, Math.PI / 2 - 0.001, 0, i); },
  map: (i) => fly(new THREE.Vector3((mp.west + mp.east) / 2 - O.x, 0, (mp.north + mp.south) / 2 - O.y), 9500, 1.15, 0.0, i),
  top: () => { invalidate(); const t = controls.target.clone(), d = camera.position.distanceTo(t); anim = { t0: performance.now(), fromP: camera.position.clone(), fromT: t.clone(), toP: new THREE.Vector3(t.x, t.y + d, t.z + 0.01), toT: t }; },
};
$('goHub').onclick = () => views.hub(); $('goBase').onclick = () => views.base(); $('goMe').onclick = () => views.me();
$('goWarehouse').onclick = () => views.warehouse();
Promise.all(['svg','dxf'].map(ext => fetch('/data/HM1.' + ext, {method:'HEAD'})))
  .then(files => { $('hmGuide').hidden = !files.every(file => file.ok); })
  .catch(() => {});
$('goMap').onclick = () => views.map(); $('goTop').onclick = () => views.top();
addEventListener('keydown', (e) => {
  if (document.querySelector('dialog.preview[open]')) return;
  if (e.target.tagName === 'INPUT') return;
  if (e.key === '/') { e.preventDefault(); $('find').focus(); return; }
  if (e.key === 'Escape') { clearAll(); clearMeasure(); }
  const v = { h: 'hub', b: 'base', m: 'map', t: 'top' }[e.key.toLowerCase()];
  if (v) views[v]();
});

// ---------- picking: hover, click, measure ----------
const ray = new THREE.Raycaster(), mouse = new THREE.Vector2();
ray.params.Line2 = { threshold: 6 };   // lines (belts, rails, power, the plans' links): hover within a few pixels
// Large batches are static in scene coordinates. Test 32 m cells first,
// then let Three do exact mesh and screen-space line intersections. Keep the
// source IDs and order for selection, including coincident parts and lineInfo.
function indexPicking(obj) {
  const line = obj.isLineSegments2, geo = obj.geometry;
  const count = line ? geo.instanceCount : obj.count;
  if (count < 64) return;
  const cells = new Map(), box = new THREE.Box3(), v = new THREE.Vector3();
  const matrix = new THREE.Matrix4();
  const { instanceStart, instanceEnd } = geo.attributes;
  if (!line && !geo.boundingBox) geo.computeBoundingBox();
  for (let i = 0; i < count; i++) {
    if (line) {
      box.makeEmpty().expandByPoint(v.fromBufferAttribute(instanceStart, i)).expandByPoint(v.fromBufferAttribute(instanceEnd, i));
    } else {
      // Stage and roof cutaways can temporarily replace the matrix with ZERO.
      if (obj.userData.base) matrix.fromArray(obj.userData.base, i * 16);
      else obj.getMatrixAt(i, matrix);
      box.copy(geo.boundingBox).applyMatrix4(matrix);
    }
    box.getCenter(v);
    const key = Math.floor(v.x / 32) + ',' + Math.floor(v.z / 32);
    if (!cells.has(key)) cells.set(key, { bounds: new THREE.Box3(), ids: [] });
    const cell = cells.get(key);
    cell.bounds.union(box); cell.ids.push(i);
  }
  const candidates = [];
  const part = line ? new LineSegments2(new LineSegmentsGeometry().setPositions(new Float32Array(count * 6)), obj.material)
    : new THREE.Mesh(geo, obj.material);
  if (line) {
    // Broad bounds stay conservative as the scratch segment list changes.
    part.geometry.boundingBox = geo.boundingBox;
    part.geometry.boundingSphere = geo.boundingSphere;
  }
  obj.raycast = (caster, hits) => {
    candidates.length = 0;
    const cam = caster.camera;
    const margin = line ? (obj.material.linewidth + caster.params.Line2.threshold) /
      (cam.projectionMatrix.elements[5] * obj.material.resolution.y) : 0;
    for (const { bounds, ids } of cells.values()) {
      box.copy(bounds);
      if (line) box.expandByScalar(margin * (bounds.distanceToPoint(caster.ray.origin) + bounds.getSize(v).length()));
      if (caster.ray.intersectsBox(box)) candidates.push(...ids);
    }
    if (!candidates.length) return;
    candidates.sort((a, b) => a - b);
    if (line) {
      const { instanceStart: a, instanceEnd: b } = part.geometry.attributes;
      for (let k = 0; k < candidates.length; k++) {
        const id = candidates[k];
        a.setXYZ(k, instanceStart.getX(id), instanceStart.getY(id), instanceStart.getZ(id));
        b.setXYZ(k, instanceEnd.getX(id), instanceEnd.getY(id), instanceEnd.getZ(id));
      }
      part.geometry.instanceCount = candidates.length;
      const start = hits.length;
      part.raycast(caster, hits);
      for (let k = start; k < hits.length; k++) {
        hits[k].object = obj; hits[k].faceIndex = candidates[hits[k].faceIndex];
      }
    } else for (const id of candidates) {
      obj.getMatrixAt(id, part.matrixWorld);
      if (part.matrixWorld.elements[0] === 0 && part.matrixWorld.elements[1] === 0 && part.matrixWorld.elements[2] === 0) continue;
      const start = hits.length;
      part.raycast(caster, hits);
      for (let k = start; k < hits.length; k++) {
        hits[k].object = obj; hits[k].instanceId = id;
      }
    }
  };
}

let hoverEvt = null, lastTip = '';
function hideTip() {
  hoverEvt = null;
  $('tip').style.display = 'none';
  canvas.style.cursor = '';
}
canvas.addEventListener('pointermove', (e) => {
  if (down || e.buttons) return;
  hoverEvt = e;
  requestFrame();
});
canvas.addEventListener('pointerleave', hideTip);
canvas.addEventListener('pointercancel', () => { down = null; hideTip(); });
canvas.addEventListener('wheel', hideTip, { passive: true });
function pick(e, terrain = true) {
  mouse.set((e.clientX / innerWidth) * 2 - 1, -(e.clientY / innerHeight) * 2 + 1);
  ray.setFromCamera(mouse, camera);
  const hit = ray.intersectObjects(pickables.filter((p) => p.visible), false)[0];
  const th = terrain && !hit && sea.visible ? ray.intersectObjects(terrains.filter(t => t.visible), false)[0] : null;
  return { hit, point: hit?.point || th?.point || null };
}
function describe(hit) {
  const u = hit.object.userData;
  if (u.kind === 'plan' || u.kind === 'planlink' || u.kind === 'planline') return plansApi?.describe(hit) || null;
  if (u.kind === 'line') {   // the save's belts, pipes, hypertubes, rails and power lines
    const i = hit.faceIndex ?? 0, k = u.ends.findIndex((e) => i < e), lab = k >= 0 ? u.info[k][1] : LINES[u.key][0];
    const [x, y, z] = G(hit.point);
    return { html: `<b>${esc(lab)}</b><br><span class="dim">${esc(LINES[u.key][0])} · built · ${Math.round(x)}, ${Math.round(y)}, ${Math.round(z)} m</span>`, act: null };
  }
  if (u.kind === 'nodes') { const n = world.nodes[u.idx[hit.instanceId]]; return { html: `<b>${esc(n.item)}</b> node, ${esc(n.purity)} · ${n.used ? 'mined by you' : 'free'}<br><span class="dim">${dist(n.at)} from the HUB${cave(n)}</span>`, act: () => showNode(u.idx[hit.instanceId]) }; }
  const g = world.groups[u.gi], r = owner.get(KEY(u.gi, hit.instanceId));
  if (r?.t === 'm') {
    const m = P.machines[r.k];
    const st = machineStore.has(r.k) ? P.containers[machineStore.get(r.k)] : null;
    return { html: `${m.tag ? `<b class="tag">${esc(m.tag)}</b> ` : ''}<b>${esc(m.name)}</b> · ${esc(m.recipe || '')}<br>productivity ${pct(m.util)} · clock ${pct(m.clock)}${m.factory ? ` · ${esc(m.factory)}` : ''}<br>` +
      (m.state && m.state !== 'running' ? `<span class="${stateCls(m.state) === 'partial' ? 'dim' : 'neg'}">${esc(m.state)}</span><br>` : '') +
      `<span class="dim">in</span> ${esc(m.in.map(([i, v]) => `${i} ${f1(v)}`).join(', ') || '-')}<br><span class="dim">out</span> ${esc(m.out.map(([i, v]) => `${i} ${f1(v)}`).join(', ') || '-')}` +
      (st ? `<br><span class="dim">holds</span> ${esc(Object.entries(st.items).slice(0, 4).map(([i, n]) => `${f1(n)} ${i}`).join(', ') || 'nothing')}` : ''), act: () => showMachine(r.k) };
  }
  if (r?.t === 'c') {
    const c = P.containers[r.k];
    return { html: `${c.tag ? `<b class="tag">${esc(c.tag)}</b> ` : ''}<b>${esc(c.name)}</b><br>${esc(Object.entries(c.items).sort((a, b) => b[1] - a[1]).slice(0, 6).map(([i, n]) => `${f1(n)} ${i}`).join(', ') || 'empty')}`, act: () => showContainer(r.k) };
  }
  if (r?.t === 'o') { const o = P.others[r.k]; return { html: `<b class="tag">${esc(o.tag)}</b> ${esc(o.name)}${o.rules?.length ? '<br>' + esc(o.rules.map(([a, b]) => `${a}: ${b}`).join(' · ')) : ''}`, act: () => showOther(r.k) }; }
  const t = g.inst.slice(hit.instanceId * 7, hit.instanceId * 7 + 3);
  return { html: `${esc(g.info[hit.instanceId])}<br><span class="dim">${t.map((v) => Math.round(v)).join(', ')} m</span>`, act: null };
}
function hover() {
  if (!hoverEvt) return;
  const e = hoverEvt; hoverEvt = null;
  const { hit, point } = pick(e);
  const tip = $('tip');
  const d = hit && (hit.instanceId !== undefined || hit.object.userData.kind !== 'plan') ? describe(hit) : null;
  if (d) {
    if (lastTip !== d.html) tip.innerHTML = lastTip = d.html;
    tip.style.left = Math.min(e.clientX + 14, innerWidth - 390) + 'px'; tip.style.top = e.clientY + 12 + 'px'; tip.style.display = 'block';
    canvas.style.cursor = 'pointer';
  } else { tip.style.display = 'none'; canvas.style.cursor = ''; }
  if (point) {
    const [x, y, z] = G(point), gz = groundAt(x, y) + terrainOffset;
    $('coords').textContent = `x ${Math.round(x)}  y ${Math.round(y)}  z ${Math.round(z)} m · ground ≈ ${Math.round(gz)} m · ${dist([x, y])} from HUB`;
  }
}
let down = null;
canvas.addEventListener('pointerdown', (e) => { hideTip(); down = [e.clientX, e.clientY]; });
canvas.addEventListener('pointerup', (e) => {
  const start = down;
  down = null;
  if (!start || Math.hypot(e.clientX - start[0], e.clientY - start[1]) > 4 || e.button !== 0) return;
  const { hit, point } = pick(e, e.shiftKey);
  if (e.shiftKey) { if (point) measure(point); return; }
  if (hit && (hit.instanceId !== undefined || hit.object.userData.kind !== 'plan')) describe(hit)?.act?.();
});
// measure: shift-click two points
let mA = null, mObjs = [];
const mMat = new LineMaterial({ color: '#ffdc00', linewidth: 3, depthTest: false });
lineMats.push(mMat);
function clearMeasure() { invalidate(); for (const o of mObjs) { o.removeFromParent(); o.geometry?.dispose(); const i = labels.indexOf(o); if (i >= 0) labels.splice(i, 1); } mObjs = []; mA = null; }
function measure(p) {
  invalidate();
  if (!mA || mObjs.length > 1) { clearMeasure(); mA = p.clone(); const d = document.createElement('div'); d.className = 'lbl measure'; d.textContent = 'A'; const o = new CSS2DObject(d); o.position.copy(p); o.userData = { prio: 11, el: d, always: true }; labelScene.add(o); labels.push(o); mObjs.push(o); return; }
  const a = G(mA), b = G(p), h = Math.hypot(b[0] - a[0], b[1] - a[1]), dz = b[2] - a[2];
  const ln = new LineSegments2(new LineSegmentsGeometry().setPositions([mA.x, mA.y, mA.z, p.x, p.y, p.z]), mMat);
  ln.renderOrder = 10; scene.add(ln); mObjs.push(ln);
  const d = document.createElement('div'); d.className = 'lbl measure';
  d.textContent = `${h.toFixed(1)} m (${(h / 8).toFixed(1)} foundations) · height ${dz >= 0 ? '+' : ''}${dz.toFixed(1)} m · ${Math.hypot(h, dz).toFixed(1)} m direct`;
  const o = new CSS2DObject(d); o.position.copy(mA.clone().add(p).multiplyScalar(0.5)); o.userData = { prio: 11, el: d, always: true };
  labelScene.add(o); labels.push(o); mObjs.push(o);
}

// ---------- compass: north is game -y (three -z); turns with the camera's azimuth ----------
let compassAz = null;
function updateCompass() {
  const az = controls.getAzimuthalAngle();   // 0 = camera south of the target, looking north
  if (compassAz !== null && Math.abs(az - compassAz) < 0.003) return;
  compassAz = az;
  $('rose').setAttribute('transform', `rotate(${(az * 180) / Math.PI} 44 44)`);
  [['cN', 0], ['cE', 1], ['cS', 2], ['cW', 3]].forEach(([id, k]) => {
    const a = az + (k * Math.PI) / 2, el = $(id);
    el.setAttribute('x', (44 + 36 * Math.sin(a)).toFixed(1)); el.setAttribute('y', (44 - 36 * Math.cos(a)).toFixed(1));
  });
}
$('compass').onclick = () => fly(controls.target.clone(), camera.position.distanceTo(controls.target), controls.getPolarAngle() < 0.01 ? Math.PI / 2 - 0.001 : Math.PI / 2 - controls.getPolarAngle(), 0);

// ---------- plans: planned bases from the planner (plans.mjs) as ghost models, with stages, materials, drawings, blueprints ----------
// Index saved tiles before plan roof cutaways can hide them.
pickables.forEach(indexPicking);
const savedCount = pickables.length;
plansApi = await initPlans({ THREE, scene, V, groundAt, getJSON, esc, f1, $, card, fly, LineMaterial, LineSegments2, LineSegmentsGeometry, lineMats, addLabel, pickables,
  savedGroups: world.groups, savedMeshes: meshes,
  terrainSets, invalidate, session: M.session });
pickables.slice(savedCount).forEach(indexPicking);

// ---------- loop ----------
function resize() {
  const w = innerWidth, h = innerHeight;
  invalidate();
  renderer.setSize(w, h, false); labelRenderer.setSize(w, h);
  camera.aspect = w / h; camera.updateProjectionMatrix();
  for (const lm of lineMats) lm.resolution.set(w, h);
}
addEventListener('resize', resize);
resize();
const viewBox = new THREE.Box3(), viewFrustum = new THREE.Frustum();
let shadowR = 0, inputTimer = 0;
function updateSun() {
  const d = camera.position.distanceTo(controls.target);
  const R = Math.min(1500, Math.max(120, d * 0.9));
  const stride = moving || inputTimer ? (d > 4000 ? 8 : d > 1100 ? 4 : d > 300 ? 2 : 1)
    : software ? (d > 4000 ? 4 : d > 1400 ? 2 : 1) : 1;
  viewFrustum.setFromProjectionMatrix(m4.multiplyMatrices(camera.projectionMatrix, camera.matrixWorldInverse));
  for (const grid of terrainSets) grid.updateView(viewFrustum, stride);
  const rescale = Math.abs(R - shadowR) > shadowR * 0.15;
  // A fixed directional light can reuse its depth map through rotation and
  // small pans. Recenter exactly when damping ends.
  if (rescale || sun.target.position.distanceTo(controls.target) > (moving ? shadowR * 0.1 : 0.001)) {
    sun.target.position.copy(controls.target);
    sun.position.copy(controls.target).addScaledVector(SUN_DIR, 3000);
    renderer.shadowMap.needsUpdate = true;
  }
  if (rescale) {
    shadowR = R;
    Object.assign(sun.shadow.camera, { left: -R, right: R, top: R, bottom: -R, near: 100, far: 6000 });
    sun.shadow.camera.updateProjectionMatrix();
  }
  scene.fog.near = d * 2.2 + 600; scene.fog.far = d * 7 + 3000;
}
const ease = (k) => (k < 0.5 ? 2 * k * k : 1 - (-2 * k + 2) ** 2 / 2);
// Only camera motion and scene edits need a WebGL pass. Hover has a separate
// coalesced, DOM-only path. Do not schedule frames while the tab is hidden.
function requestFrame() {
  if (pending || document.hidden || !ready) return;
  pending = true;
  requestAnimationFrame(draw);
}
function invalidate(shadows = false) {
  dirty = true;
  if (shadows) renderer.shadowMap.needsUpdate = true;
  requestFrame();
}
function draw(now) {
  pending = false;
  if (document.hidden) return;
  if (anim) {
    const k = THREE.MathUtils.clamp((now - anim.t0) / 700, 0, 1), e = ease(k);
    camera.position.lerpVectors(anim.fromP, anim.toP, e); controls.target.lerpVectors(anim.fromT, anim.toT, e);
    if (k >= 1) anim = null;
    dirty = true;
  }
  if (dirty || moving) {
    // MapControls also dispatches change from update() while damping.
    moving = controls.update() || !!anim;
    dirty = false;
    camera.updateMatrixWorld();
    // Limit fill rate while navigating. The final damping frame always
    // restores full DPR (including when input ends between two frames).
    const ratio = moving || inputTimer ? Math.min(fullRatio, software ? 0.65 : 0.85, Math.sqrt(900000 / (innerWidth * innerHeight))) : fullRatio;
    if (renderer.getPixelRatio() !== ratio) renderer.setDrawingBufferSize(innerWidth, innerHeight, ratio);
    updateSun();
    updateCompass();
    declutter();
    renderer.render(scene, camera);
    labelRenderer.render(labelScene, camera);
    if (moving) requestFrame();
  }
  if (!moving && !down) hover();
}
controls.addEventListener('change', () => invalidate());
// Wheel zoom can finish inside MapControls' event handler, before the next
// frame sees any damping. Hold the navigation resolution through that burst.
canvas.addEventListener('wheel', () => {
  clearTimeout(inputTimer);
  inputTimer = setTimeout(() => { inputTimer = 0; invalidate(); }, 140);
}, { passive: true });
document.addEventListener('visibilitychange', () => invalidate());
canvas.addEventListener('webglcontextrestored', () => invalidate(true));

// start: close to the HUB; ?view=hub|base|plan|me|map, ?tab=map|prod|inv|res|plans, ?plan=<name>&pstage=S2&ppkg=PP-1, ?item=<name>, ?stored=<name>, ?factory=F1, ?node=<resource>, ?find=<id or text>
(views[params.get('view')] || views.hub)(true);
if (params.get('tab')) tab(params.get('tab'));
if (params.get('item')) showChain(params.get('item'), params.get('fit') !== '0');
if (params.get('stored')) showStored(params.get('stored'));
if (params.get('factory')) showFactory(params.get('factory'));
if (params.get('node')) { const i = (nodesBy[params.get('node')] || []).filter((n) => !world.nodes[n].used).sort((a, b) => Math.hypot(world.nodes[a].at[0] - O.x, world.nodes[a].at[1] - O.y) - Math.hypot(world.nodes[b].at[0] - O.x, world.nodes[b].at[1] - O.y))[0]; if (i !== undefined) showNode(i); }
if (params.get('plan') !== null || params.get('ppkg') || params.get('pstage') || params.get('pbp')) { tab('plans'); plansApi.open(params.get('plan'), params.get('pstage'), params.get('ppkg'), params.get('pbp')); }
if (params.get('find')) { $('find').value = params.get('find'); renderFind(); const r = search(params.get('find'))[0]; if (r) selectId(r.i); }
if (anim && params.get('instant') !== '0') { camera.position.copy(anim.toP); controls.target.copy(anim.toT); anim = null; controls.update(); }
// test hook for shot.mjs: screen position of a machine (index in prod.machines)
window.__viewer = { screenOf: (x, y, z) => { const v = V(x, y, z).project(camera); return [((v.x + 1) / 2) * innerWidth, ((1 - v.y) / 2) * innerHeight]; },
  machineScreen: (k) => { const r = P.machines[k]?.ref[0]; if (!r) return null; const v = instPos(...r).project(camera); return [((v.x + 1) / 2) * innerWidth, ((1 - v.y) / 2) * innerHeight]; },
  find: (recipe) => P.machines.findIndex((m) => m.recipe === recipe),
  search: (q) => search(q).slice(0, 30).map((r) => IDS[r.i].tag),
  lookAt: (x, y, z, d = 150) => { fly(V(x, y, z ?? groundAt(x, y)), d, 0.45, null, true); },
  idScreen: (tag) => { const o = idLabel.get(tag); if (!o) return null; const v = o.position.clone().project(camera); return { x: ((v.x + 1) / 2) * innerWidth, y: ((1 - v.y) / 2) * innerHeight, shown: o.visible }; } };
ready = true;
invalidate(true);
window.__viewerReady = true;
