import * as K from './bp-kit.mjs';
export const PIPE_BEND_R = 1;
const BEND_K90 = 1.523;
// Pipe spline through a polyline (cm, relative to its first point): straight legs, 90-degree corners rounded with radius r
// (game routing in #10013: bend points r before/after the corner, bend tangents 1.523 r; legs: tangents L/2, outer ends unit).
export function pipeSpline(pts, rMaxM = PIPE_BEND_R, k90 = BEND_K90) {
  const segs = []; for (let i = 0; i + 1 < pts.length; i++) { const d = K.sub(pts[i + 1], pts[i]); segs.push({ d: K.unit(d), l: K.len(d) }); }
  const r = []; for (let i = 1; i < segs.length; i++) r.push(Math.min(rMaxM * 100, segs[i - 1].l / 2, segs[i].l / 2));
  const kOf = (a, b) => { const th = Math.acos(Math.max(-1, Math.min(1, K.dot(a, b)))); return k90 * (4 * Math.tan(th / 4)) / (4 * Math.tan(Math.PI / 8)); };
  const P = [{ loc: pts[0], arrive: segs[0].d, leave: null, legDir: segs[0].d }];
  for (let i = 1; i < segs.length; i++) {
    const c = pts[i], a = segs[i - 1].d, b = segs[i].d, k = kOf(a, b) * r[i - 1];
    P.push({ loc: K.sub(c, K.mul(a, r[i - 1])), arrive: null, leave: K.mul(a, k), legDir: a });
    P.push({ loc: K.add(c, K.mul(b, r[i - 1])), arrive: K.mul(b, k), leave: null, legDir: b });
  }
  P.push({ loc: pts[pts.length - 1], arrive: null, leave: segs[segs.length - 1].d, legDir: segs[segs.length - 1].d });
  // straight legs between consecutive points that have no tangent yet: L/2; merge points that coincide (zero-length leg)
  const out = [];
  for (const q of P) {
    const prev = out[out.length - 1];
    if (prev && K.len(K.sub(q.loc, prev.loc)) < 1) { prev.leave = q.leave ?? prev.leave; continue; }
    if (prev) { const l = K.len(K.sub(q.loc, prev.loc)); if (!prev.leave) prev.leave = K.mul(q.legDir, l / 2); if (!q.arrive) q.arrive = K.mul(q.legDir, l / 2); }
    out.push(q);
  }
  return { points: out, corners: segs.length - 1 };
}
export function setPipeSpline(h, sp) {
  const arr = h.e.properties.mSplineData, shape = arr.values[0];
  const v = (a) => ({ x: a[0], y: a[1], z: a[2] });
  arr.values = sp.points.map((q) => { const o = K.jclone(shape); o.properties.Location.value = v(q.loc); o.properties.ArriveTangent.value = v(q.arrive); o.properties.LeaveTangent.value = v(q.leave); return o; });
}
