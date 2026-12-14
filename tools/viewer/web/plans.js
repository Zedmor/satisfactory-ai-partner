// Plans tab: planned bases (plans.mjs output) as ghost models on the map, next to what is built. Each plan is a project:
// work packages (sites, links, power lines) at every level (building block, facility, drawings, blueprints, model),
// construction stages with their materials, and the materials checked against the save's storage.
// Called from main.js with the viewer's scene and helpers; returns describe(hit) for the hover tooltip and click.

const MODE = { belt: ['#f2c14e', 1.5, 3], pipe: ['#3fa7d6', 2, 3], truck: ['#ff9f43', 0.6, 4], train: ['#f4f4f4', 0.4, 4], drone: ['#66e0ff', 0, 3],
  power: ['#ff6f91', 10, 2.2], rail: ['#d9d9d9', 0.4, 4],
  rail2: ['#ff5252', 0.6, 6], rail1: ['#ff9e80', 0.6, 3.5], railres: ['#b39ddb', 0.6, 2] };   // a regional plan (L2): double, single (two-way) and reserved track
const LINE = { belts: '#f2c14e', pipes: '#3fa7d6', rails: '#eeeeee', lifts: '#f2c14e' };
const KIND = { hubbox: 'Hub boxes (reserved plots)', stationbox: 'Station boxes (reserved plots)', storage: 'Central storage', outpost: 'Raw material intake', power: 'Power', production: 'Production', block: 'Process block', dock: 'Collector dock',
  tiein: 'Grid tie-in', water: 'Water intake', node: 'Resource node (hand-placed miner)', cross: 'Crossing (bridge or flyover)', hazard: 'Field warning' };
const MARK = { tiein: '#ffd54f', water: '#4fc3f7', node: '#a1887f', cross: '#ff5c5c', dock: '#e040fb', hazard: '#ff814d' };
const MODE_NAME = { belt: 'Belt (planned)', pipe: 'Pipe (planned)', truck: 'Truck road (planned)', train: 'Train route (planned)', drone: 'Drone route (planned)',
  power: 'Power line (planned)', rail: 'Rail track (planned)', rail2: 'Double track, one way per track (planned)', rail1: 'Single track, two-way (planned)',
  railres: 'Reserved corridor: a second way round' };
const kindOf = (p) => (p.kind === 'site' && p.facilityKind === 'block' ? 'block' : p.type);
const HIGHLIGHT = '#3ddc84';
// the building shell can be hidden to look inside; on by default, so a plan shows the whole building as designed
const WHITE = { r: 1, g: 1, b: 1 }, GREEN = { r: 0x3d / 255, g: 0xdc / 255, b: 0x84 / 255 };
const PARTS = [['wall', 'Walls, windows and doors'], ['roof', 'Roofs'], ['structure', 'Columns and stairs']];

export async function initPlans(X) {
  const { THREE, scene, V, groundAt, getJSON, esc, f1, $, card, fly, LineMaterial, LineSegments2, LineSegmentsGeometry, lineMats, addLabel,
    pickables, terrainSets, session, invalidate } = X;
  const idx = (await getJSON('/data/plans/index.json')) || [];
  const plans = (await Promise.all(idx.map((p) => getJSON(`/data/plans/${encodeURIComponent(p.name)}/plan.json`)))).filter(Boolean);
  const body = $('plansBody');
  if (!plans.length) {
    body.innerHTML = `<div class="sub">No plans in this viewer yet. Make one with the planner and add it:<br>
      <code>node tools/viewer/plans.mjs tools/planner/runs/&lt;base-run&gt; tools/viewer/runs/&lt;this-run&gt; --save &lt;file.sav&gt;</code><br>
      or run <code>base.py … --viewer tools/viewer/runs/&lt;this-run&gt;</code>. Then reload.</div>`;
    return { describe: () => null, count: 0 };
  }
  const m4 = new THREE.Matrix4(), q = new THREE.Quaternion(), s = new THREE.Vector3(), col = new THREE.Color(), ZERO = new THREE.Matrix4().makeScale(0, 0, 0);
  const GEO = new THREE.BoxGeometry(1, 1, 1);
  const hide = new Set((new URLSearchParams(location.search).get('phide') || '').split(',').filter(Boolean));
  const partOn = Object.fromEntries(PARTS.map(([k]) => [k, !hide.has(k)]));
  const matFor = (g) => (g.role === 'window' ? new THREE.MeshLambertMaterial({ color: '#ffffff', transparent: true, opacity: 0.38, depthWrite: false })   // glass: see the hall through it
    : g.part ? new THREE.MeshLambertMaterial({ color: '#ffffff' })   // walls, roof, columns, stairs: solid
    : new THREE.MeshLambertMaterial({ color: '#ffffff', transparent: true, opacity: 0.8 }));   // machines and slabs: ghosts
  const rateFmt = (n) => Number.isFinite(n) ? n.toLocaleString('en-US', { maximumFractionDigits: 4 }) : '–';
  const kmFmt = (m) => (m >= 1000 ? `${(m / 1000).toFixed(1)} km` : `${Math.round(m)} m`);
  const fmt = (o, n = 99) => Object.entries(o || {}).slice(0, n).map(([i, v]) => `${f1(v)} ${esc(i)}`).join(', ') || '-';
  const toThree = (arr) => { const f = new Float32Array(arr.length); for (let i = 0; i < arr.length; i += 3) { const v = V(arr[i], arr[i + 1], arr[i + 2]); f[i] = v.x; f[i + 1] = v.y; f[i + 2] = v.z; } return f; };
  const lineObj = (arr, color, width, pick) => {   // pick: userData that makes the line hoverable (a link, a part of a site)
    const mat = new LineMaterial({ color, linewidth: width, transparent: true, opacity: 0.95 });
    lineMats.push(mat);
    const o = new LineSegments2(new LineSegmentsGeometry().setPositions(toThree(arr)), mat);
    scene.add(o);
    if (pick) { o.userData = pick; pickables.push(o); }
    return o;
  };
  const drape = (a, b, mode) => {   // a link across the terrain: on the ground (belts, roads, rails), on poles (power), in the air (drones)
    const [c, off] = MODE[mode] || MODE.belt, d = Math.hypot(b[0] - a[0], b[1] - a[1]), n = Math.max(2, Math.ceil(d / 20)), pts = [];
    for (let i = 0; i <= n; i++) {
      const t = i / n, x = a[0] + (b[0] - a[0]) * t, y = a[1] + (b[1] - a[1]) * t, zl = a[2] + (b[2] - a[2]) * t;
      const z = mode === 'drone' ? zl + 15 + Math.min(120, d * 0.15) * 4 * t * (1 - t) : i === 0 || i === n ? Math.max(zl, groundAt(x, y) + off) : Math.max(groundAt(x, y) + off, Math.min(zl, groundAt(x, y) + off + 4));
      pts.push([x, y, z]);
    }
    const arr = [];
    for (let i = 0; i + 1 < pts.length; i++) arr.push(...pts[i], ...pts[i + 1]);
    return [arr, c];
  };

  // ---------- build every plan ----------
  const P = plans.map((pj, pIdx) => {
    const st = { pj, pIdx, meshes: [], lines: {}, links: {}, outlines: [], labels: {}, visible: pIdx === 0, stage: null, sel: null,
      stageOf: pj.packages.map((p) => pj.stages.findIndex((x) => x.id === p.stage)) };
    pj.geometry.groups.forEach((g, gi) => {
      const im = new THREE.InstancedMesh(GEO, matFor(g), g.n);
      if (g.role === 'window') im.renderOrder = 2;
      s.set(g.size[0], g.size[2], g.size[1]);
      for (let i = 0; i < g.n; i++) {
        const t = g.inst.slice(i * 7, i * 7 + 7);
        q.set(-t[3], -t[5], -t[4], t[6]);
        m4.compose(V(t[0], t[1], t[2]), q, s);
        im.setMatrixAt(i, m4); im.setColorAt(i, col.set(g.color));
      }
      im.userData = { kind: 'plan', p: pIdx, gi, base: im.instanceMatrix.array.slice() };
      im.castShadow = im.receiveShadow = true;
      scene.add(im); pickables.push(im); st.meshes.push(im);
    });
    for (const [pi, kinds] of Object.entries(pj.geometry.lines)) {
      st.lines[pi] = Object.entries(kinds).filter(([, a]) => a.length).map(([k, a]) => lineObj(a, LINE[k], k === 'rails' ? 3 : 1.6, { kind: 'planline', p: pIdx, pi: +pi, what: k }));
    }
    for (const o of pj.geometry.outlines) {
      const arr = []; for (let i = 0; i + 1 < o.pts.length; i++) arr.push(...o.pts[i], ...o.pts[i + 1]);
      st.outlines.push([o.pkg, lineObj(arr, o.reserved ? '#ffcc66' : '#7fe3ff', 2, { kind: 'planline', p: pIdx, pi: o.pkg, what: o.reserved ? 'reserved' : 'outline', label: o.label })]);   // reserved: room kept for a dock not built yet
    }
    for (const l of pj.geometry.links) if (l.a && l.b) {   // along the plan's bends when it has them (a power line along a feeder)
      const pts = [l.a, ...(l.via || []), l.b], arr = [];
      let c = null;
      for (let i = 0; i + 1 < pts.length; i++) {
        if (l.fieldRoute) { arr.push(...pts[i], ...pts[i + 1]); c = (MODE[l.mode] || MODE.belt)[0]; continue; }
        if (l.routed) { arr.push(...pts[i].slice(0, 2), pts[i][2] + 0.6, ...pts[i + 1].slice(0, 2), pts[i + 1][2] + 0.6); c = (MODE[l.mode] || MODE.belt)[0]; continue; }   // a planned route: its own heights (on pillars where above the ground)
        const [a_, c_] = drape(pts[i], pts[i + 1], l.mode); arr.push(...a_); c = c_;
      }
      st.links[l.pkg] = lineObj(arr, c, (MODE[l.mode] || MODE.belt)[2], { kind: 'planlink', p: pIdx, pi: l.pkg });
    }
    st.marks = [];   // grid tie-in, water intake, resource nodes: a mast from the ground with a label
    for (const m of pj.geometry.markers || []) {
      const g = m.socket ? m.at[2] : groundAt(m.at[0], m.at[1]), top = m.socket ? g + 2 : Math.max(m.at[2], g + 12);
      const arr = [m.at[0], m.at[1], g, m.at[0], m.at[1], top];
      if (m.port) arr.push(m.at[0], m.at[1], Math.min(top, m.at[2]), ...m.port);
      st.marks.push([m.pkg, lineObj(arr, MARK[m.kind] || '#ffffff', 2.2, { kind: 'planline', p: pIdx, pi: m.pkg, what: 'marker', label: m.text }), addLabel(m.text, [m.at[0], m.at[1], top + 2], 4, 'plan', 'plans', 1)]);
    }
    for (const l of pj.geometry.labels) st.labels[l.pkg] = addLabel(l.text, l.at, 7, 'plan', 'plans', 1);
    return st;
  });

  // ---------- terrain: cut down under a visible plan's slabs, put back when hidden ----------
  const orig = new Map();   // geometry -> Map(vertex -> height)
  function carve(st, on) {
    for (const { geometry, g, refresh } of terrainSets) {
      const pos = geometry.attributes.position, dx = (g.east - g.west) / (g.nx - 1), dy = (g.south - g.north) / (g.ny - 1);
      if (!orig.has(geometry)) orig.set(geometry, new Map());
      const O = orig.get(geometry);
      let changed = false;
      for (const p of st.pj.packages) {
        const fp = p.footprint;
        if (!fp) continue;
        const j0 = Math.max(0, Math.floor((fp.x0 - 2 - g.west) / dx)), j1 = Math.min(g.nx - 1, Math.ceil((fp.x1 + 2 - g.west) / dx));
        const i0 = Math.max(0, Math.floor((fp.y0 - 2 - g.north) / dy)), i1 = Math.min(g.ny - 1, Math.ceil((fp.y1 + 2 - g.north) / dy));
        for (let i = i0; i <= i1; i++) for (let j = j0; j <= j1; j++) {
          const k = i * g.nx + j;
          if (on) { if (!O.has(k)) O.set(k, pos.getY(k)); const z = Math.min(O.get(k), fp.z - 0.4); if (z !== pos.getY(k)) { pos.setY(k, z); changed = true; } }
          else if (O.has(k)) { pos.setY(k, O.get(k)); O.delete(k); changed = true; }
        }
      }
      if (changed) { pos.needsUpdate = true; refresh(); }
    }
  }

  // A finished roof exists twice, as a planned slab and as individual save tiles.
  // Only match whole, surveyed 8 m tile grids at the exact roof elevation.
  const roofTiles = new Map();
  const coord = (x,y,z) => [x,y,z].map(v => Math.round(v*100)).join('/');
  for (const [gi,g] of (X.savedGroups || []).entries()) {
    if (g.cat !== 'structure' || !g.key.startsWith('Build_Foundation_') || g.size.join() !== '8,8,1') continue;
    for (let i=0;i<g.n;i++) {
      const [x,y,z,qx,qy] = g.inst.slice(7*i,7*i+5);
      if (Math.abs(qx)+Math.abs(qy)>0.001) continue;
      const key = coord(x,y,z), mesh = X.savedMeshes[gi];
      const base = new THREE.Matrix4();
      mesh.getMatrixAt(i,base);
      roofTiles.set(key, roofTiles.has(key) ? null : {mesh,i,base,owners:[],hidden:false});
    }
  }
  for (const st of P) {
    st.cutaway = new Set();
    for (const g of st.pj.geometry.groups) {
      const [width,depth,height]=g.size;
      if (g.part!=='roof' || height!==1 || width%8 || depth%8) continue;
      for (let i=0;i<g.n;i++) {
        const pi=g.pkg[i], [x,y,z,qx,qy,qz,qw]=g.inst.slice(i*7,i*7+7);
        if (!st.pj.packages[pi].asBuilt || Math.abs(qx)+Math.abs(qy)>0.001) continue;
        const tiles=[], cos=1-2*qz*qz, sin=2*qw*qz;
        for (let u=4-width/2;u<width/2;u+=8) for (let v=4-depth/2;v<depth/2;v+=8)
          tiles.push(roofTiles.get(coord(x+cos*u-sin*v,y+sin*u+cos*v,z)));
        if (tiles.every(Boolean)) for (const tile of tiles) {
          tile.owners.push([st,pi]);
          st.cutaway.add(tile);
        }
      }
    }
  }
  // ---------- show: whole plan, or built up to a stage (later stages hidden, this stage highlighted) ----------
  let partVersion = 0;
  function apply(st) {
    const k = st.stage, show = (pi) => st.visible && (k === null || st.stageOf[pi] <= k), hot = (pi) => k !== null && st.stageOf[pi] === k;
    const stageChanged = st.drawnStage !== k;
    const colorsChanged = stageChanged || st.drawnSelection !== st.sel;
    invalidate(stageChanged || st.drawnVisible !== st.visible || st.drawnParts !== partVersion);
    st.drawnVisible = st.visible;
    st.drawnParts = partVersion;
    st.meshes.forEach((im) => {
      const g = st.pj.geometry.groups[im.userData.gi], base = im.userData.base;
      im.visible = st.visible && (!g.part || partOn[g.part]);
      if (!st.visible || !colorsChanged) return;
      for (let i = 0; i < g.n; i++) {
        const pi = g.pkg[i];
        if (stageChanged) im.setMatrixAt(i, show(pi) ? m4.fromArray(base, i * 16) : ZERO);
        col.set(g.color);   // selected: towards white, this stage: towards green; keeps walls, windows and doors apart
        if (st.sel === pi) col.lerp(WHITE, g.part ? 0.45 : 1); else if (hot(pi)) col.lerp(GREEN, g.part ? 0.55 : 1);
        im.setColorAt(i, col);
      }
      im.instanceColor.needsUpdate = true;
      if (stageChanged) {
        im.instanceMatrix.needsUpdate = true;
        im.computeBoundingSphere();
      }
    });
    if (st.visible) { st.drawnStage = k; st.drawnSelection = st.sel; }
    for (const [pi, objs] of Object.entries(st.lines)) for (const o of objs) o.visible = show(+pi);
    for (const [pi, o] of st.outlines) { o.visible = show(pi); o.material.color.set(hot(pi) ? HIGHLIGHT : st.sel === pi ? '#ffffff' : '#7fe3ff'); }
    for (const [pi, o] of Object.entries(st.links)) {
      const pkg = st.pj.packages[pi], chosen = st.sel === +pi;
      o.visible = show(+pi);
      o.material.opacity = hot(+pi) || chosen ? 1 : 0.85;
      o.material.linewidth = (MODE[pkg.type] || MODE.belt)[2] * (hot(+pi) || chosen ? 1.8 : 1);
      // A heightfield cannot show the space underneath cliff overhangs.
      const trace = chosen && pkg.fieldRoute;
      o.material.depthTest = !trace;
      o.material.depthWrite = !trace;
      o.renderOrder = trace ? 5 : 0;
    }
    for (const [pi, o] of Object.entries(st.labels)) { o.userData.hidden = !show(+pi); }
    for (const [pi, ln, lb] of st.marks || []) { ln.visible = show(pi); if (lb) lb.userData.hidden = !show(pi); }
    for (const [pi, m] of st.fills) m.visible = show(pi);
    for (const tile of st.cutaway) {
      const hidden = !partOn.roof && tile.owners.some(([plan,pi]) =>
        plan.visible && (plan.stage===null || plan.stageOf[pi]<=plan.stage));
      if (hidden===tile.hidden) continue;
      tile.hidden=hidden;
      tile.mesh.setMatrixAt(tile.i,hidden ? ZERO : tile.base);
      tile.mesh.instanceMatrix.needsUpdate=true;
    }
  }
  // fill under slabs where the (approximate) ground falls away: optional in the game (foundations need no support), shown for looks
  const fillMat = new THREE.MeshLambertMaterial({ color: '#8c939c', transparent: true, opacity: 0.45 });
  for (const st of P) {
    st.fills = [];
    st.pj.packages.forEach((p, pi) => {
      const f = p.footprint;
      if (!f) return;
      let lo = Infinity;
      for (let a = 0; a <= 4; a++) for (let b = 0; b <= 4; b++) lo = Math.min(lo, groundAt(f.x0 + ((f.x1 - f.x0) * a) / 4, f.y0 + ((f.y1 - f.y0) * b) / 4));
      const h = f.z - 1 - lo;
      if (!(h > 1.5)) return;
      const m = new THREE.Mesh(GEO, fillMat);
      m.scale.set(f.x1 - f.x0, h, f.y1 - f.y0);
      m.position.copy(V((f.x0 + f.x1) / 2, (f.y0 + f.y1) / 2, lo + h / 2));
      m.castShadow = m.receiveShadow = true;
      scene.add(m); st.fills.push([pi, m]);
    });
  }
  P.forEach((st) => { if (st.visible) carve(st, true); apply(st); });

  // ---------- panel ----------
  let cur = P[0];
  const pkgIdx = (st, id) => { const i = st.pj.packages.findIndex((p) => p.id === id); return i >= 0 ? i : st.pj.packages.findIndex((p) => p.id === String(id).replace(/\.\d+$/, '')); };   // F-P1.1: part 1 of F-P1
  const flyPkg = (st, pi) => {
    const p = st.pj.packages[pi];
    if (p.kind === 'site') {   // camera from the URL for checks: caz (azimuth, degrees), cel (elevation, radians), cd (distance factor)
      const f = p.footprint, c = f ? [(f.x0 + f.x1) / 2, (f.y0 + f.y1) / 2, f.z] : p.at, Q = new URLSearchParams(location.search);
      const span = f ? Math.max(f.x1 - f.x0, f.y1 - f.y0) : Math.max(...(p.size || [90]));
      const narrow = innerWidth - 740 < 0.78 * innerHeight;
      const azimuth = narrow && p.size?.[0] > p.size?.[1] * 2 ? 1.39 : 0.36;
      fly(V(c[0], c[1], c[2] + 8), Math.max(120, span * (narrow ? 1.95 : 1.6)) * (+Q.get('cd') || 1),
        +Q.get('cel') || (p.type === 'production' ? 1.12 : 0.79), Q.get('caz') !== null ? (+Q.get('caz') * Math.PI) / 180 : azimuth);
      return;
    }
    const l = st.pj.geometry.links.find((x) => x.pkg === pi);
    if (l?.fieldRoute && l.via?.length) {
      const points = [l.a, ...l.via, l.b];
      const bounds = [0,1,2].map(i => [Math.min(...points.map(p=>p[i])),Math.max(...points.map(p=>p[i]))]);
      const center = bounds.map(([a,b])=>(a+b)/2);
      const span = Math.max(...bounds.map(([a,b])=>b-a));
      fly(V(...center),Math.max(200,span*(innerWidth<1200?2.2:1.6)),1.14,.17);
      return;
    }
    if (l?.a && l?.b) fly(V((l.a[0] + l.b[0]) / 2, (l.a[1] + l.b[1]) / 2, (l.a[2] + l.b[2]) / 2), Math.max(200, Math.hypot(l.a[0] - l.b[0], l.a[1] - l.b[1]) * 1.1), 0.9);
  };
  const flyPlan = (st) => { const e = st.pj.extent; fly(V(st.pj.center[0], st.pj.center[1], st.pj.center[2]), Math.max(500, Math.max(e[2] - e[0], e[3] - e[1]) * 1.1), 0.85); };
  const file = (st, f) => `/data/plans/${encodeURIComponent(st.pj.name)}/files/${f.split('/').map(encodeURIComponent).join('/')}`;
  function blueprintDownloads(st, packageIds) {
    return (st.pj.library?.list || []).filter(b => b.downloads && packageIds.has(b.id)).map(b =>
      `<div style="margin:6px 0"><b>${esc(b.name)}</b> · ${b.downloads.map(d =>
        `<a download="${esc(d.filename)}" href="${file(st,d.href)}">${esc(d.filename.split('.').pop().toUpperCase())}</a>`
      ).join(' + ')}</div>`).join('');
  }
  const stageChip = (st, id) => `<span class="chip" data-pstage="${esc(id)}">${esc(id)}</span>`;
  const pkgChip = (st, id) => `<span class="chip tag" data-ppkg="${esc(id)}">${esc(id)}</span>`;
  const gatesTxt = (g) => Object.entries(g || {}).map(([k, v]) => `<span class="${v.pass ? 'pos' : 'neg'}">${k} ${v.pass ? 'pass' : 'FAIL'}</span>`).join(' · ');
  const bomTable = (st, s) => {
    const sv = st.pj.meta.save, stock = s.stock;
    const crafts = (sv && stock?.forCrafts) || {}, hasC = Object.keys(crafts).length > 0;   // ingredients of the items crafted by hand
    const rows = [...new Set([...Object.keys(s.bom), ...Object.keys(crafts), ...Object.keys((sv && stock?.short) || {})])];
    return `<table><tr><th>Material</th><th>Stage</th><th>Running</th>${sv ? `${hasC ? '<th>Crafts</th>' : ''}<th>Stored</th><th>Short</th>` : ''}</tr>` +
      rows.map((i) => `<tr title="${esc(stock?.eta?.[i] || '')}"><td>${esc(i)}</td><td>${s.bom[i] ? f1(s.bom[i]) : '-'}</td><td class="dim">${f1(s.cumulative[i] || 0)}</td>` +
        (sv ? `${hasC ? `<td class="dim">${crafts[i] ? f1(crafts[i]) : '-'}</td>` : ''}<td class="dim">${f1(Math.max(0, (s.cumulative[i] || 0) + (crafts[i] || 0) - (stock.short[i] || 0)))}</td><td class="${stock.short[i] ? 'neg' : 'pos'}">${stock.short[i] ? f1(stock.short[i]) : '✓'}</td>` : '') + '</tr>').join('') + '</table>' +
      (sv && hasC ? '<div class="dim" style="margin-top:4px">Crafts: ingredients of the items crafted by hand (running); short = running + crafts - stored.</div>' : '') +
      (sv && !stock.covered ? `<div class="dim" style="margin-top:4px">Short: hover a row for how long your base needs to make it (net production now).</div>` : '');
  };
  // Linked survey models are alternatives. Fetch geometry only when requested.
  async function loadStudy(st) {
    if (st.loading || st.model) return;
    st.loading = true;
    st.error = false;
    try {
      const { GLTFLoader } = await import('three/addons/loaders/GLTFLoader.js');
      const { scene: model } = await new GLTFLoader().loadAsync(file(st, 'model.bin'));
      const origin = model.userData.gameOrigin;
      if (origin?.length !== 3 || !origin.every(Number.isFinite)) throw Error('Missing game coordinates');
      model.position.copy(V(...origin));
      for (const layer of model.children) {
        const name = layer.userData.name || layer.name;
        // Use this save's terrain and track. The optional second hall is an outline.
        layer.visible = !/^(Survey[ _]terrain|Existing[ _]railway|Line[ _]B|B1–B4)/.test(name);
      }
      model.visible = st.visible;
      scene.add(model);
      invalidate(true);
      st.model = model;
    } catch (err) {
      st.error = true;
      console.warn('Could not load study', err);
    } finally {
      st.loading = false;
      if (cur === st) render();
    }
  }

  function visible(st, on) {
    if (st.visible !== on) {
      st.visible = on;
      carve(st, on);
      apply(st);
    }
    if (st.model) st.model.visible = on;
    else if (on && st.pj.study) loadStudy(st);
  }

  function select(st) {
    for (const other of P) if (other !== st) visible(other, false);
    cur = st;
    visible(st, true);
    render();
    body.closest('section').scrollTop = 0;
  }

  function studyPanel(st) {
    const state = st.model ? 'Model loaded' : st.error ? 'Model unavailable · open the original below' : st.loading ? 'Loading 3D model…' : 'Layer hidden';
    return `<h2>Hamburg · alternative site</h2>
      <div class="sub">Compare this earlier design with P1 and P4. Its materials and power island belong to a separate project.</div>
      <div class="sub" data-study-status>${state}</div>
      ${st.pj.packages.map(p => `<div class="row" data-ppkg="${esc(p.id)}"><b class="tag">${esc(p.id)}</b>
        <span>${esc(p.what)}<br><span class="dim">${p.size.join(' × ')} m · ${p.tiles} stamps</span></span><span class="n">Go</span></div>`).join('')}
      <h2>Issued drawings and files</h2>
      <div><a target="_blank" rel="noopener" href="http://localhost:3033/">CAD, blueprints and field guide</a></div>
      <div><a target="_blank" rel="noopener" href="http://localhost:3033/aluminum-model.html">Interactive model</a> ·
      <a target="_blank" rel="noopener" href="http://localhost:3033/architecture-study.html">Architecture</a> ·
      <a target="_blank" rel="noopener" href="http://localhost:3033/project-map.html">Survey map</a></div>
      <h2>Materials before external routes</h2>
      <table><tr><th>Item</th><th>A + power</th><th>Extra for B</th></tr>
      ${st.pj.study.bill.map(([item, a, b]) => `<tr><td>${esc(item)}</td><td>${f1(a)}</td><td>${f1(b)}</td></tr>`).join('')}</table>`;
  }

  function fieldPanel(st) {
    const lines = [];
    for (const p of st.pj.packages) {
      if (p.kind !== 'link' || p.existing || p.future || !/^rail/.test(p.type)) continue;
      const r = p.route, reasons = [];
      if (!r) reasons.push('alignment needed');
      if (r?.minClearM < 0) reasons.push(`${f1(-r.minClearM)} m below terrain`);
      if (r && r.steepestGrade > r.gradeMax + 0.001) reasons.push(`${f1(r.steepestGrade * 100)}% grade`);
      if (r?.minRadiusM != null && r.minRadiusM < 20) reasons.push(`${f1(r.minRadiusM)} m radius`);
      if (reasons.length) lines.push(`<div>${pkgChip(st, p.id)} ${esc(p.from)} → ${esc(p.to)} · ${reasons.join(' · ')}</div>`);
    }
    const checks = st.pj.fieldChecks || [];
    return (lines.length ? `<details class="sub"><summary class="neg">${lines.length} rail sections need survey or rerouting</summary>${lines.join('')}</details>` : '') +
      (checks.length ? `<details class="sub"><summary>Field checks (${checks.length})</summary><ul>${checks.map(s => `<li>${esc(s)}</li>`).join('')}</ul></details>` : '');
  }


  function render() {
    const pj = cur.pj, sm = pj.summary, sv = pj.meta.save;
    const byKind = (k) => pj.packages.map((p, pi) => [p, pi]).filter(([p]) => (k === 'link' ? p.kind === 'link' && p.type !== 'power' : k === 'power-line' ? p.kind === 'link' && p.type === 'power' : p.kind === 'site' && kindOf(p) === k));
    const grid = sm.power?.source === 'grid';
    const row = ([p, pi]) => `<div class="row" data-ppkg="${esc(p.id)}"><b class="tag">${esc(p.id)}</b><span>${esc(p.what)}${p.lengthM ? ` <span class="dim">${kmFmt(p.lengthM)}</span>` : ''}</span><span class="n">${esc(p.stage)}</span></div>`;
    const shell = PARTS.filter(([k]) => P.some((st) => st.pj.geometry.groups.some((g) => g.part === k)));
    const selector = `<div>${P.map((st) => `<label class="layer"><input type="checkbox" data-pvis="${st.pIdx}" ${st.visible ? 'checked' : ''}><b class="${st === cur ? 'pos' : ''}" data-pplan="${st.pIdx}" style="cursor:pointer">${esc(st.pj.meta.name)}</b>
        <span class="n"><button data-pfly="${st.pIdx}">Go</button></span></label>`).join('')}</div>`;
    if (pj.study) { body.innerHTML = selector + studyPanel(cur); return; }
    body.innerHTML = `
      ${selector}
      ${pj.plannedUnlocks?.length ? `<div class="neg">Planned research · ${esc(pj.plannedUnlocks.join(', '))}</div>` : ''}
      ${fieldPanel(cur)}
      ${shell.length ? `<div class="sub" style="margin-bottom:2px">Show: ${shell.map(([k, t]) => `<label style="margin-right:8px;white-space:nowrap"><input type="checkbox" data-ppart="${k}" ${partOn[k] ? 'checked' : ''}> ${t}</label>`).join('')}</div>` : ''}
      <div class="sub" style="margin-bottom:2px">Lines (hover or click one): ${[['belt', 'belt'], ['truck', 'truck road'], ['train', 'train route'], ['rail', 'rail track'], ['power', 'power line'], ['pipe', 'pipe']].map(([m, t]) => `<span style="white-space:nowrap;margin-right:6px"><span style="display:inline-block;width:14px;height:3px;vertical-align:middle;background:${MODE[m][0]}"></span> ${t}</span>`).join('')}${P.some((st) => st.pj.packages.some((p) => /^rail[12r]/.test(p.type))) ? [['rail2', 'double track'], ['rail1', 'single track'], ['railres', 'reserved corridor']].map(([m, t]) => `<span style="white-space:nowrap;margin-right:6px"><span style="display:inline-block;width:14px;height:3px;vertical-align:middle;background:${MODE[m][0]}"></span> ${t}</span>`).join('') : ''}<span style="white-space:nowrap;margin-right:6px"><span style="display:inline-block;width:14px;height:3px;vertical-align:middle;background:#ffcc66"></span> reserved dock</span><span style="white-space:nowrap"><span style="display:inline-block;width:14px;height:3px;vertical-align:middle;background:${MARK.cross}"></span> crossing</span></div>
      <div class="sub">Tier ${pj.meta.tier} · ${sm.sites} sites · ${sm.links} links · ${sm.powerLines} power lines · ${sm.machines} machines · ${sm.tiles} blueprint tiles · ${sm.handPlaced} placed by hand<br>
        ${sm.power?.text ? esc(sm.power.text) : grid ? `Power from the grid: <span class="chip" data-pgrid="1">tie-in (${sm.power.tieIn.slice(0, 2).map((v) => Math.round(v)).join(', ')})</span> ${f1(sm.power.spareMW)} MW spare for ${f1(sm.power.totalDemandMW)} MW (${f1(sm.power.requiredMW)} MW with the margin)`
          : `Power ${f1(sm.power.supplyMW)} MW for ${f1(sm.power.totalDemandMW)} MW (margin ${sm.power.marginPct}%)`} · gates ${sm.gatesPass === null ? '<b>none</b> <span class="dim">(a high-level plan: each piece gets its own base.json and gates)</span>' : `<b class="${sm.gatesPass ? 'pos' : 'neg'}">${sm.gatesPass ? 'PASS' : 'FAIL'}</b>`}<br>
        ${Object.values(sm.gates || {}).flatMap(g => g.failed || []).map(msg => `<div class="neg">${esc(msg)}</div>`).join('')}
        ${pj.checks.ok ? (pj.plannedUnlocks?.length ? 'Materials checked with the planned research included.' : `All materials can be made with ${esc(pj.checks.basis)}.`) : `<span class="neg">Not makeable with ${esc(pj.checks.basis)}: ${esc(pj.checks.notMakeable.join(', '))}</span>`}
        ${sv ? `<br>Materials checked against ${esc(sv.file)} (saved ${esc(sv.saved)}).` : ''}</div>
      <h2>Stages <span class="dim">(click: build up to it)</span></h2>
      <div class="row" data-pstage=""><b>All</b><span>the whole plan</span><span class="n"></span></div>
      ${pj.stages.map((s) => `<div class="row" data-pstage="${esc(s.id)}"><b class="tag">${esc(s.id)}</b><span>${esc(s.title)}<br><span class="dim">${esc(s.delivers.join('; '))}</span></span>
        <span class="n">${sv ? (s.stock.covered ? '<span class="pos">in stock</span>' : `<span class="neg">${Object.keys(s.stock.short).length} short</span>`) : `${Object.keys(s.bom).length} items`}</span></div>`).join('')}
      <h2>Building blocks</h2>
      ${['hubbox', 'stationbox', 'power', 'outpost', 'storage', 'block', 'production'].map((k) => [k, byKind(k)]).filter(([, x]) => x.length).map(([k, rows]) => `<div class="dim" style="margin-top:4px">${KIND[k]}</div>${rows.map(row).join('')}`).join('')}
      ${(pj.geometry.markers || []).length ? `<div class="dim" style="margin-top:4px">Tie-in and intakes</div>${pj.geometry.markers.map((m) => `<div class="row" ${m.kind === 'tiein' ? 'data-pgrid="1"' : `data-ppkg="${esc(m.dockTag || pj.packages[m.pkg]?.id || '')}"`}><b class="tag">${esc(KIND[m.kind] || m.kind)}</b><span>${esc(m.text)}</span><span class="n">${esc(pj.packages[m.pkg]?.stage || '')}</span></div>`).join('')}` : ''}
      <h2>Transport links</h2>${byKind('link').map(row).join('') || '<span class="dim">none</span>'}
      <h2>Power lines</h2>${byKind('power-line').map(row).join('') || '<span class="dim">none</span>'}
      ${pj.library ? `<h2>Blueprint library <span class="dim">(${pj.library.blueprints} blueprints, ${pj.library.placements} placements)</span></h2>
        ${pj.plannedUnlocks?.length ? '<div class="neg">Design study. Complete the planned research and recheck the build before installing.</div>' : `<div class="dim">Install once: <code>scripts/install-blueprints.sh tools/planner/runs/${esc(pj.meta.run)}/${esc(pj.library.dir || "library")} "${esc(session || '<SessionName>')}"</code>. Click a blueprint to see where it goes.</div>`}
        ${pj.library.list.map((b) => `<div class="row" data-pbp="${esc(b.id)}"><b class="tag">${esc(b.id)}</b><span>${esc(b.kind)} <span class="dim">${(b.sizeM || []).slice(0, 2).map((v) => Math.round(v)).join('×')} m</span><br><span class="dim">${fmt(b.bom, 3)}</span></span><span class="n">×${b.placements}</span></div>`).join('')}` : ''}
      <h2>Bill of materials (${pj.bom.items} items)</h2><div>${fmt(pj.bom.total, 14)}${pj.bom.items > 14 ? ' …' : ''}</div><div class="dim">${esc(pj.bom.note)}</div>
      ${pj.siteDrawings?.length ? `<h2>Site plan</h2>${pj.siteDrawings.filter((f) => f.endsWith('.png')).map((f) => `<a href="${file(cur, f)}" target="_blank" rel="noopener">${esc(f.split('/').pop())}</a>`).join(' · ')}` : ''}`;
  }
  function showStage(st, id) {
    st.stage = id ? st.pj.stages.findIndex((s) => s.id === id) : null;
    st.sel = null; apply(st);
    if (!id) { card(`<h3>${esc(st.pj.meta.name)}</h3><div>The whole plan: ${st.pj.stages.length} stages, ${st.pj.packages.length} work packages.</div><h2>Materials</h2><div>${fmt(st.pj.bom.total)}</div>`); return; }
    const s = st.pj.stages[st.stage];
    card(`<h3>${esc(s.id)} · ${esc(s.title)}</h3><div>${esc(s.why)}</div>
      <div style="margin-top:4px">Delivers: <b>${esc(s.delivers.join('; '))}</b></div>
      <div>${s.power.text ? `Power: ${esc(s.power.text)}` : `Power after this stage: ${f1(s.power.supplyMW)} MW ${s.power.source === 'grid' ? 'spare at the grid tie-in' : 'supply'}, ${f1(s.power.demandMW)} MW demand${s.power.ok ? '' : ' <b class="neg">short</b>'}`}</div>
      ${s.power.grid ? `<div class="dim">The save's grid: ${f1(s.power.grid.installedMW)} MW installed, ${f1(s.power.grid.currentMW)} MW running now (context).</div>` : ''}
      ${s.tasks?.length ? `<h2>Tasks</h2>${s.tasks.map((t) => `<div>${esc(t.text)}${t.check ? ` <span class="dim">(${t.check.covered ? `${f1(t.check.fromStorage)} from storage${t.check.fromMachines ? `, ${f1(t.check.fromMachines)} from machine outputs${t.check.takeFrom?.length ? `: ${esc(t.check.takeFrom.join(', '))}` : ''}` : ''}` : `<span class="neg">short ${f1(t.check.short)}</span>`})</span>` : ''}</div>`).join('')}` : ''}
      ${s.stock?.crafts?.length || s.stock?.mine?.length ? `<h2>By hand</h2>${[...(s.stock.crafts || []), ...(s.stock.mine || [])].map((c) => `<div>${esc(c.text)}</div>`).join('')}` : ''}
      <h2>Build</h2><div>${s.packages.map((id) => pkgChip(st, id)).join('')}</div>
      <h2>Materials</h2>${bomTable(st, s)}`);
    const sites = s.sites.map((id) => st.pj.packages.find((p) => p.id === id)).filter((p) => p?.footprint);
    if (sites.length) {
      const xs = sites.flatMap((p) => [p.footprint.x0, p.footprint.x1]), ys = sites.flatMap((p) => [p.footprint.y0, p.footprint.y1]);
      fly(V((Math.min(...xs) + Math.max(...xs)) / 2, (Math.min(...ys) + Math.max(...ys)) / 2, sites[0].footprint.z), Math.max(250, Math.max(Math.max(...xs) - Math.min(...xs), Math.max(...ys) - Math.min(...ys)) * 1.2), 0.85);
    }
  }
  function showGrid(st) {   // the power card for grid supply: spare at the tie-in against the running demand, stage by stage
    const pw = st.pj.summary.power, g = st.pj.summary.grid;
    card(`<h3>Grid supply · tie-in (${pw.tieIn.slice(0, 2).map((v) => Math.round(v)).join(', ')})</h3>
      <div>${f1(pw.spareMW)} MW planning allowance. Verify the live circuit under load before connecting. Demand ${f1(pw.totalDemandMW)} MW, ${f1(pw.requiredMW)} MW with the ${pw.marginPct}% margin.</div>
      ${g ? `<div class="dim">The save: ${f1(g.installedMW)} MW of generators installed, ${f1(g.currentMW)} MW running now.</div>` : ''}
      <table><tr><th>Stage</th><th>Demand MW</th><th>Spare MW</th><th></th></tr>${st.pj.stages.map((s) => `<tr><td>${esc(s.id)}</td><td>${f1(s.power.demandMW)}</td><td class="dim">${f1(s.power.supplyMW)}</td><td class="${s.power.ok ? 'pos' : 'neg'}">${s.power.ok ? '✓' : 'short'}</td></tr>`).join('')}</table>
      <h2>Power lines</h2>${st.pj.packages.filter((p) => p.kind === 'link' && p.type === 'power').map((p) => `<div>${pkgChip(st, p.id)} ${esc(p.what)} <span class="dim">${kmFmt(p.lengthM || 0)}</span></div>`).join('')}`);
    const m = (st.pj.geometry.markers || []).find((x) => x.kind === 'tiein');
    if (m) fly(V(m.at[0], m.at[1], m.at[2]), 220, 0.8);
  }
  let bpLines = null;
  function showBlueprint(st, id) {
    const b = st.pj.library?.list.find((x) => x.id === id);
    if (!b) return;
    if (bpLines) { scene.remove(bpLines); bpLines.geometry.dispose(); bpLines = null; }
    invalidate();
    const arr = [];
    for (const t of st.pj.geometry.tiles || []) if (t.bp === id) for (let i = 0; i + 1 < t.pts.length; i++) arr.push(...t.pts[i], ...t.pts[i + 1]);
    if (arr.length) { bpLines = lineObj(arr, HIGHLIGHT, 4); bpLines.renderOrder = 3; }
    const total = Object.fromEntries(Object.entries(b.bom).map(([k, v]) => [k, v * b.placements]));
    card(`<h3>${esc(b.id)} · ${esc(b.kind)}</h3><div>${(b.sizeM || []).map((v) => f1(v)).join(' × ')} m · placed <b>${b.placements}×</b> · file <code>${esc(b.file)}</code></div>
      <h2>Where</h2>${b.uses.map((u) => `<div>${pkgChip(st, u.site)} ${esc(u.tiles.join(', '))}${u.placements > u.tiles.length ? ` <span class="dim">(${u.placements} with cells)</span>` : ''}</div>`).join('')}
      <h2>Materials</h2><table><tr><th>Material</th><th>Each</th><th>All ${b.placements}</th></tr>${Object.entries(b.bom).map(([k, v]) => `<tr><td>${esc(k)}</td><td>${f1(v)}</td><td class="dim">${f1(total[k])}</td></tr>`).join('')}</table>
      <div class="dim">${esc(st.pj.library.note)}</div>`);
    const xs = [], ys = [];
    for (let i = 0; i < arr.length; i += 3) { xs.push(arr[i]); ys.push(arr[i + 1]); }
    if (xs.length) fly(V((Math.min(...xs) + Math.max(...xs)) / 2, (Math.min(...ys) + Math.max(...ys)) / 2, arr[2]), Math.max(200, Math.max(Math.max(...xs) - Math.min(...xs), Math.max(...ys) - Math.min(...ys)) * 1.1), 0.85);
  }
  function showDock(st, tag) {
    const marker = st.pj.geometry.markers?.find(m => m.dockTag === tag && m.dockAt);
    if (!marker) return false;
    visible(st, true);
    st.sel = marker.pkg;
    apply(st);
    card(`<h3>${esc(tag)} · collector dock</h3>
      <div>Dock (m) · ${marker.dockAt.map(f1).join(', ')}</div>
      <p>${esc(marker.dockNote || '')}</p><div class="dim">${esc(marker.text)}</div>
      <p>Collector ${pkgChip(st, st.pj.packages[marker.pkg].id)}</p>`);
    fly(V(...marker.at), 150, 1.03, 0);
    return true;
  }
  function showPkg(st, pi, go = true) {
    const p = st.pj.packages[pi], f = p.files || {};
    visible(st, true);
    st.sel = pi; apply(st);
    if (st.pj.study) {
      card(`<h3>${esc(p.what)}</h3><div>${p.size.join(' × ')} m · ${p.tiles} stamps</div>
        <div>Center (m) · ${p.at.join(', ')}</div><div>${p.future ? 'Reserved footprint only' : 'Proposed location'}</div>`);
      if (go) flyPkg(st, pi);
      return;
    }
    const counts = p.equipment?.storage && p.equipment.process + p.equipment.storage === p.machines
      ? `${p.equipment.process} process machines · ${p.equipment.storage} storage units`
      : `${p.machines || 0} machines`;
    const thumbs = (f.drawings || []).filter((x) => x.endsWith('.png'));
    const bpDir = st.pj.library?.dir === 'installed' ? 'installed' : f.blueprints?.[0]?.split('/').slice(0,-1).join('/');
    const downloads = blueprintDownloads(st, new Set((p.blueprints || []).map(b => b.id)));
    const facts = p.facts || {};
    const block = p.kind === 'link'
      ? `<div>${esc(p.from)} → ${esc(p.to)} · ${esc(p.type)}${p.tier ? ` ${esc(p.tier)}` : ''}${p.units ? ` · ${p.units} unit${p.units > 1 ? 's' : ''}` : ''} · ${kmFmt(p.lengthM || 0)}${p.utilisation !== undefined ? ` · ${Math.round(p.utilisation * 100)}% used` : ''}</div>
         ${p.freight ? `<div>${esc(p.what)}</div>` : ''}
         ${p.items ? `<div>${p.freight ? 'Design capacity' : 'Carries'} · ${p.items.map((i) => `${esc(i.item)} ${rateFmt(i.rate)}/min`).join(', ')}</div>` : ''}${p.trip ? `<div class="dim">Round trip ${p.trip.roundTripMin} min · ${p.trip.vehicles || p.trip.cars || 1} vehicle(s)</div>` : ''}
         ${p.route ? `<div>Route: ${kmFmt(p.route.lengthM)} (straight ${kmFmt(p.route.straightM)}), grade ${Math.round(p.route.grade * 1000) / 10} % (steepest ${Math.round(p.route.steepestGrade * 1000) / 10} %, limit ${Math.round(p.route.gradeMax * 100)} %), up to ${f1(p.route.maxAboveGroundM)} m above the ground${p.route.minRadiusM ? `, tightest curve ${f1(p.route.minRadiusM)} m` : ''}</div>` : ''}
         ${p.road ? `<div>Road: ${p.road.lanes} lane${p.road.lanes > 1 ? 's' : ''}, ${p.road.widthM} m wide, ${p.road.foundations} foundations</div>` : ''}
         ${p.collector ? `<div>Collector line inside ${esc(p.from)}: ${kmFmt(p.collector.lengthM)} of belt past ${p.collector.mergers} docks, a merger at each (hover a dock marker)</div>` : ''}
         ${p.crossings?.length ? `<h2>Crossings (${p.crossings.length})</h2>${p.crossings.map((c) => `<div><b>${esc(c.with)}</b> at ${c.at.slice(0, 2).map((v) => Math.round(v)).join(', ')}: <span class="dim">${p.type === 'belt' ? (c.kind === 'rail' ? 'the belt over the track on conveyor poles (about 8 m clear for trains)' : 'over or under it on poles or lifts') : c.kind === 'rail' ? 'a road bridge over the track (or the track over the road)' : c.kind === 'belt or pipe' ? 'the belt or pipe over the road on supports (5 m clear)' : 'pass over or under it'}</span></div>`).join('')}` : ''}
         ${p.fieldRoute?'<div class="dim">The selected route stays visible through terrain.</div>':`<div class="dim">${esc(p.handBuilt || '')}</div>`}
         ${p.conveyor || p.freight ? `<h2>Field drawing</h2>${[...thumbs,...(f.dxf||[])].map(x=>`<a href="${file(st,x)}" target="_blank" rel="noopener">${esc(x.split('/').pop())}</a>`).join(' · ')}` : ''}`
      : p.type === 'storage' ? `<div>${esc(p.what)}</div><table><tr><th>Bay</th><th>Item</th><th>Capacity</th><th>In/out /min</th><th>Buffer</th></tr>${(facts.bays || []).map((b) => `<tr><td>${esc(b.tag)}</td><td>${esc(b.item)}</td><td>${f1(b.capacity)}</td><td>${f1(b.inRate)} / ${f1(b.outRate)}</td><td>${b.bufferMin ? `${Math.round(b.bufferMin)} min` : '-'}</td></tr>`).join('')}</table>`
      : p.type === 'outpost' ? `<div>${esc(p.what)}</div>${(facts.nodes || []).map((n) => `<div>${esc(n.item)} node, ${esc(n.purity)} · Miner ${esc(n.miner)} · ${f1(n.rate)}/min</div>`).join('')}`
      : p.type === 'power' ? `<div>${esc(p.what)}</div><div class="dim">Water: ${facts.water?.extractors || 0} extractors${facts.water?.confirmed ? '' : ' (check the water in the game)'}</div>`
      : `<div>${esc(p.what)}</div><div>Needs: ${Object.entries(facts.inputs || {}).map(([i, r]) => `${esc(i)} ${rateFmt(r)}/min`).join(', ') || '-'}</div><div class="dim">${f1(p.powerMW)} MW</div>`;
    card(`<h3>${esc(p.id)} · ${esc(p.kind === 'site' ? KIND[kindOf(p)] || p.type : p.existing ? (MODE_NAME[p.type] || p.type).replace('(planned)', '(installed)') : MODE_NAME[p.type] && /^rail/.test(p.type) ? MODE_NAME[p.type] : `${p.type} link`)}</h3>
      <div>${esc(p.title)}</div><div>Stage ${stageChip(st, p.stage)}${p.powerMW > 0 ? ` · ${p.operation?'kit':p.peakLoad?'peak':'draws'} ${f1(p.powerMW)} MW` : p.powerMW < 0 ? ` · makes ${f1(-p.powerMW)} MW` : ''}</div>
      ${p.operation ? `<h2>Operating settings · ${rateFmt(p.operation.rate)}/min</h2>
        <div>${esc(p.operation.arrivals)} arrivals in ${esc(p.operation.seconds)} s · ${f1(p.operation.power)} MW process load</div>
        ${Object.entries(p.operation.inputs).map(([name,n]) => `<div>${esc(name)} · ${rateFmt(n)}${['Water','Nitrogen Gas'].includes(name)?' m³':''}/min</div>`).join('')}` : ''}
      <h2>1 · ${p.operation?'Original blueprint':'Building block'}</h2>${block}
      ${Object.entries(facts.external || {}).map(([item, input]) => `<div>External supply · ${esc(item)} ${rateFmt(input.rate)}/min${input.stockHours ? ` · ${f1(input.stockHours * 60)} min buffer` : ''}</div><div class="dim">${esc(input.note || '')}</div>`).join('')}
      ${p.type === 'production' && facts.water?.perMin ? `<div>Fresh water · ${f1(facts.water.perMin)} m³/min · ${facts.water.extractors} extractor${facts.water.extractors === 1 ? '' : 's'}</div>` : ''}
      ${p.kind === 'site' ? `<h2>2 · Facility</h2><div>${p.size ? `${p.size.map((v) => f1(v)).join(' × ')} m · ` : ''}${counts} · ${p.tiles || 0} tiles${f.layout ? ` · <span class="dim">${esc(f.layout)}</span>` : ''}</div>
        ${p.fieldNote ? `<div class="dim">${esc(p.fieldNote)}</div>` : p.fill ? `<div class="dim">Ground falls ${f1(p.fill.groundRangeM)} m under it (approximate terrain). Optional fill to the ground: ${f1(p.fill.foundations)} foundations 8×4 (the game does not need it).</div>` : ''}
        <h2>3 · Drawings</h2>${thumbs.length ? `<div>${thumbs.map((x) => `<a href="${file(st, x)}" target="_blank" rel="noopener" title="${esc(x.split('/').pop())}"><img src="${file(st, x)}" alt="${esc(x.split('/').pop())}" style="width:96px;height:64px;object-fit:cover;border:1px solid #353c45;border-radius:4px;margin:2px"></a>`).join('')}</div>` : '<div class="dim">none (run base.py with --drawings)</div>'}
        ${f.review ? `<div><a href="${file(st, f.review)}" target="_blank" rel="noopener">Drawing set and review page</a>${f.dxf?.length ? ` · ${f.dxf.length} DXF` : ''}</div>` : ''}
        <h2>4 · Blueprints</h2>${p.blueprints?.length ? `<div>${p.tiles} tiles from ${p.blueprints.length} library blueprints: ${p.blueprints.map((b) => `<span class="chip tag" data-pbp="${esc(b.id)}">${esc(b.id)}${b.count > 1 ? ` ×${b.count}` : ''}</span>`).join('')}</div>` : ''}${f.blueprints?.length ? `<div>${f.blueprints.length} blueprint files (${p.tiles} tiles${f.blueprints.some((x) => /ASSEMBLED/.test(x)) ? ' + the assembled building' : ''})</div>
          ${st.pj.plannedUnlocks?.length ? `<div class="neg">Design study · requires ${esc(st.pj.plannedUnlocks.join(', '))}</div>` : `<div class="dim">Install: <code>scripts/install-blueprints.sh tools/planner/runs/${esc(st.pj.meta.run)}/${esc(bpDir)} "${esc(session || '<SessionName>')}"</code></div>`}` : p.installedNote ? `<div class="dim">${esc(p.installedNote)}</div>` : '<div class="dim">No blueprint files in this view.</div>'}
        ${downloads ? `<div class="dim">Download both files for each blueprint. ${esc(st.pj.library.note || '')}</div>${downloads}` : ''}
        ${p.asBuilt ? `<div class="dim">As built: ${esc(p.asBuilt.note)}</div>` : ''}
        ${p.handPlaced?.length ? `<h2>Place by hand</h2>${p.handPlaced.map((h) => `<div><b class="tag">${esc(h.tag)}</b> ${esc(h.name)} <span class="dim">${esc(h.reason || '')}</span></div>`).join('')}` : ''}
        ${p.handRouted?.runs?.length ? `<h2>Route by hand</h2>${p.handRouted.runs.map((r) => `<div><b class="tag">${esc(r.id)}</b> ${esc(r.kind)} ${esc(r.tier || '')}${r.lengthM ? ` · ${f1(r.lengthM)} m` : r.beltM !== undefined ? ` · ${f1(r.beltM + r.liftM)} m` : ''}${r.asBuilt ? ` <span class="dim">as built (drawn ${f1(r.drawnM)} m)</span>` : ''}</div>`).join('')}` : ''}
        ${p.parts?.length ? `<h2>Built in parts</h2>${p.parts.map((q) => `<div>${stageChip(st, q.stage)} <b>${esc(q.id)}</b> ${esc(q.what)} <span class="dim">${f1(q.powerMW)} MW</span></div>`).join('')}` : ''}
        ${p.docks?.input?.length || p.docks?.output?.length ? `<h2>Docks</h2>${(p.docks.input||[]).map((d) => `<div>in <b class="tag">${esc(d.tag)}</b> ${esc(d.item)} ${rateFmt(d.ratePerMin)}/min${d.stock ? ` · first fill ${f1(d.stock)}` : ''}</div>`).join('')}${(p.docks.output||[]).map((d) => `<div>out <b class="tag">${esc(d.tag)}</b> ${esc(d.item)} ${rateFmt(d.ratePerMin)}/min (${esc(d.kind)})</div>`).join('')}` : ''}
        ${p.tasks?.length ? `<h2>Tasks</h2>${p.tasks.map((t) => `<div>${esc(t.text)} <span class="dim">(${esc(t.stage || '')})</span></div>`).join('')}` : ''}
        <h2>5 · Model</h2><div>Shown on the map (ghost). <button data-ppkgfly="${esc(p.id)}">Go to it</button></div>` : ''}
      <h2>Materials</h2><div>${fmt(p.bom)}</div><div class="dim">${esc(p.bomSource)}</div>
      ${Object.keys(p.gates || {}).length ? `<h2>Gates</h2><div>${gatesTxt(p.gates)}</div>${Object.values(p.gates).flatMap((g) => g.failed.concat(g.warnings)).slice(0, 4).map((w) => `<div class="dim">${esc(w)}</div>`).join('')}` : ''}`);
    if (go) flyPkg(st, pi);
  }
  body.addEventListener('change', (e) => {
    if (e.target.dataset.ppart) { partOn[e.target.dataset.ppart] = e.target.checked; partVersion++; P.forEach(apply); return; }
    const v = e.target.dataset.pvis;
    if (v === undefined) return;
    const st = P[+v];
    visible(st, e.target.checked);
    if (st.pj.study && cur === st) render();
  });
  document.addEventListener('click', (e) => {
    const el = e.target.closest('[data-pstage],[data-ppkg],[data-pplan],[data-pfly],[data-ppkgfly],[data-pbp],[data-pgrid]');
    if (!el) return;
    if (el.dataset.pgrid !== undefined) { showGrid(cur); return; }
    if (el.dataset.pbp !== undefined) { showBlueprint(cur, el.dataset.pbp); return; }
    if (el.dataset.pfly !== undefined) { select(P[+el.dataset.pfly]); flyPlan(cur); e.preventDefault(); return; }
    if (el.dataset.pplan !== undefined) { select(P[+el.dataset.pplan]); flyPlan(cur); e.preventDefault(); return; }
    if (el.dataset.pstage !== undefined) { showStage(cur, el.dataset.pstage); return; }
    if (el.dataset.ppkgfly !== undefined) { flyPkg(cur, pkgIdx(cur, el.dataset.ppkgfly)); return; }
    if (el.dataset.ppkg !== undefined) {
      const pi = pkgIdx(cur, el.dataset.ppkg);
      if (pi >= 0) showPkg(cur, pi);
      else showDock(cur, el.dataset.ppkg);
    }
  });
  select(cur);

  return {
    count: P.length,
    describe(hit) {
      const u = hit.object.userData;
      if (u.kind === 'planlink' || u.kind === 'planline') {   // a link, or a line of a site (belts, rails, outlines, markers)
        const st = P[u.p], p = st.pj.packages[u.pi];
        if (!p) return null;
        const head = u.kind === 'planlink' ? `${esc((MODE_NAME[p.type] || p.type).replace('(planned)', p.existing || p.future ? '' : '(planned)'))}${p.existing ? ' <span class="dim">(installed)</span>' : p.future ? ' <span class="dim">(reserved corridor)</span>' : ''}`
          : u.what === 'marker' || u.what === 'reserved' || u.what === 'outline' ? esc(u.label || (u.what === 'reserved' ? 'reserved' : p.id)) : `${esc({ belts: 'Belts', pipes: 'Pipes', rails: 'Rails', lifts: 'Lifts' }[u.what] || u.what)} of ${esc(p.id)}`;
        const facts = p.kind === 'link' ? `${esc(p.from)} → ${esc(p.to)}${p.lengthM ? ` · ${kmFmt(p.lengthM)}` : ''}${p.tier ? ` · ${esc(p.tier)}` : ''}${p.items?.length ? `<br>${esc(p.items.slice(0, 4).map((i) => `${i.item} ${rateFmt(i.rate)}/min`).join(', '))}${p.items.length > 4 ? ` +${p.items.length - 4} more` : ''}` : ''}${p.crossings?.length ? `<br>${p.crossings.length} crossing${p.crossings.length > 1 ? 's' : ''} (click for the list)` : ''}`
          : esc(p.what);
        return { html: `<span class="dim">plan ${esc(st.pj.meta.name)}</span><br><b>${head}</b><br>${esc(p.id)}: ${facts}<br><span class="dim">stage ${esc(p.stage)}</span>`,
          act: () => { cur = st; render(); showPkg(st, u.pi, false); } };
      }
      if (u.kind !== 'plan') return null;
      const st = P[u.p], g = st.pj.geometry.groups[u.gi], pi = g.pkg[hit.instanceId], p = st.pj.packages[pi];
      return { html: `<span class="dim">plan ${esc(st.pj.meta.name)}</span><br><b>${esc(g.info[hit.instanceId])}</b><br>${esc(p.id)}: ${esc(p.what)} · stage ${esc(p.stage)}`,
        act: () => { cur = st; render(); showPkg(st, pi, false); } };
    },
    open(name, stage, pkg, bp) {
      const st = P.find((x) => x.pj.name === name) || P[0];
      select(st);
      if (bp) showBlueprint(st, bp);
      else if (pkg && pkgIdx(st, pkg) >= 0) showPkg(st, pkgIdx(st, pkg));
      else if (pkg && showDock(st, pkg)) return;
      else if (stage && st.pj.stages.some(s => s.id === stage)) showStage(st, stage);
      else flyPlan(st);
    },
    clear() { for (const st of P) { st.sel = null; st.stage = null; apply(st); } if (bpLines) { scene.remove(bpLines); bpLines = null; } },
  };
}
