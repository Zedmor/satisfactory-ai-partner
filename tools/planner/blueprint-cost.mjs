// Per-piece construction takeoff shared by the procurement report and the native stamp header.
const arcM = (values) => {   // arc length (m) of an Unreal spline (cubic Hermite between points)
  const sp = values.map((v) => v.properties); let L = 0;
  for (let i = 1; i < sp.length; i++) {
    const p0 = sp[i - 1].Location.value, p1 = sp[i].Location.value, m0 = sp[i - 1].LeaveTangent.value, m1 = sp[i].ArriveTangent.value; let prev = null;
    for (let k = 0; k <= 64; k++) {
      const t = k / 64, t2 = t * t, t3 = t2 * t, a = 2 * t3 - 3 * t2 + 1, b = t3 - 2 * t2 + t, c = -2 * t3 + 3 * t2, d = t3 - t2;
      const P = ['x', 'y', 'z'].map((ax) => a * p0[ax] + b * m0[ax] + c * p1[ax] + d * m1[ax]);
      if (prev) L += Math.hypot(P[0] - prev[0], P[1] - prev[1], P[2] - prev[2]); prev = P;
    }
  }
  return L / 100;
};
const PIPE = /^Build_Pipeline(NoIndicator)?(MK2)?(_NoIndicator)?_C$/;
export function pieceCost(o, cls) {
  let length = null, countPiece = false;
  let k = 1;
  if (cls === 'Build_PipeHyper_C') {
    const L = arcM(o.properties?.mSplineData?.values ?? []);
    if (!Number.isFinite(L) || L <= 0) throw new Error('Missing Hypertube geometry');
    k = Math.max(1, Math.round(L / 2)); length = L; countPiece = true;
  } else if (PIPE.test(cls)) {
    const L = arcM(o.properties.mSplineData?.values ?? []);
    k = Math.max(1, Math.round(L / 4)); length = L; countPiece = true;
  } else if (cls === 'Build_RailroadTrack_C') {
    const L = arcM(o.properties.mSplineData?.values ?? []);
    k = 1 + Math.max(0, Math.ceil((L - 18) / 12 - 1e-9)); length = L; countPiece = true;
  } else if (/^Build_Beam(_Painted)?_C$/.test(cls) && o.properties?.mLength) {
    length = o.properties.mLength.value / 100;
    k = Math.max(1, Math.ceil(length / 4 - 1e-9));
    countPiece = true;
  } else if (cls === 'Build_RailroadTrackIntegrated_C') {
    k = 0;
  } else if (/ConveyorBeltMk/.test(cls)) {
    const v = o.properties.mSplineData?.values ?? []; let L = 0;
    for (let i = 1; i < v.length; i++) { const a = v[i - 1].properties.Location.value, b = v[i].properties.Location.value; L += Math.hypot(b.x - a.x, b.y - a.y, b.z - a.z) / 100; }
    k = L / 2; length = L;
  } else if (/ConveyorLiftMk/.test(cls)) {
    const h = Math.abs(o.properties.mTopTransform?.value?.properties?.Translation?.value?.z ?? 0) / 100;
    k = h / 2; length = h;
  } else if (cls === 'Build_PowerLine_C') { k = 3; }
  return { multiplier: k, length, countPiece };
}

export function stampCost(objects, buildings, templates) {
  const totals = new Map();
  for (const o of objects) {
    if (o.type !== 'SaveEntity') continue;
    const cls = o.typePath.split('.').at(-1);
    if (cls === 'FGDockingStationInfo' || cls === 'Build_RailroadTrackIntegrated_C') continue;
    // The game data index has only a descriptor for entrances. The live
    // Recipe_PipeHyperStart_C charges these three parts for each end.
    const recipe = buildings[cls]?.buildCost ?? (cls === 'Build_PipeHyperStart_C' ? [
      { itemClassName: 'Desc_SteelPlateReinforced_C', amount: 4 },
      { itemClassName: 'Desc_Rotor_C', amount: 4 },
      { itemClassName: 'Desc_SteelPipe_C', amount: 10 }
    ] : undefined);
    if (!recipe?.length) throw new Error('Missing construction recipe for ' + cls);
    const { multiplier } = pieceCost(o, cls);
    for (const { itemClassName, amount } of recipe) {
      totals.set(itemClassName, (totals.get(itemClassName) ?? 0) + amount * multiplier);
    }
  }
  const refs = new Map();
  for (const id of templates.loaded) {
    for (const [ref] of templates.bps[id].header.itemCosts) refs.set(ref.pathName.split('.').at(-1), ref);
  }
  return [...totals].sort(([a], [b]) => a.localeCompare(b)).map(([cls, total]) => {
    const ref = refs.get(cls);
    if (!ref) throw new Error('Missing native item descriptor for ' + cls);
    const amount = Math.ceil(total);
    if (!Number.isSafeInteger(amount) || amount <= 0 || amount > 2147483647) throw new Error('Invalid stamp cost for ' + cls);
    return [ref, amount];
  });
}
