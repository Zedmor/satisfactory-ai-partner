// Usage: node make-survey-save.cjs source.sav project-map-data.json output.sav
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const {createHash} = require('node:crypto');
const {Parser} = require('../../../tools/bp-lab/node_modules/@etothepii/satisfactory-file-parser/build/index.js');

const [source, map, target] = process.argv.slice(2);
if (!source || !map || !target || !target.endsWith('.sav') || fs.existsSync(target)) {
  throw new Error('Supply a source save, the project map JSON and a new .sav filename.');
}
const raw = fs.readFileSync(source);
const parse = (name, buffer) => Parser.ParseSave(name, new Uint8Array(buffer).buffer);
function encode(save) {
  const chunks = [];
  const append = bytes => chunks.push(Buffer.from(bytes));
  Parser.WriteSave(save, append, append);
  return Buffer.concat(chunks);
}
function markers(save) {
  const manager = Object.values(save.levels).flatMap(l => l.objects ?? [])
    .find(o => o.typePath === '/Script/FactoryGame.FGMapManager');
  return manager.properties.mMapMarkers;
}
function markerGuid(id) {
  const b = createHash('sha256').update('Hamburg aluminum survey/' + id).digest();
  return [0,4,8,12].map(i => b.readUInt32LE(i));
}
function linear(hex) {
  const value = parseInt(hex,16)/255;
  return value <= .04045 ? value/12.92 : ((value+.055)/1.055)**2.4;
}
const save = parse(source,raw);
assert.equal(save.header.sessionName,'test');
assert(encode(save).equals(raw),'Unedited save does not round-trip byte for byte');
const {points,colors} = JSON.parse(fs.readFileSync(map));
const ids = new Set(points.map(p => markerGuid(p.id).join(',')));
assert.equal(ids.size,points.length);
const collection = markers(save);
const template = collection.values.find(m => m.properties.MapMarkerType?.value?.value.endsWith('::RT_MapMarker'));
assert(template,'No native marker template in this save');
const existing = collection.values.filter(m => !ids.has(m.properties.markerGuid?.value?.join(',')));
for (const p of points) {
  assert(p.xyz.length===3 && p.xyz.every(Number.isFinite));
  const marker = structuredClone(template), props=marker.properties;
  props.markerGuid.value=markerGuid(p.id);
  props.Name.value=p.id+' '+p.label;
  props.CategoryName.value='Aluminum / '+p.layer;
  const [r,g,b]=colors[p.layer].slice(1).match(/../g).map(linear);
  props.Color.value={r:Math.fround(r),g:Math.fround(g),b:Math.fround(b),a:1};
  props.CompassViewDistance.value.value='ECompassViewDistance::CVD_Off';
  for (const [i,k] of ['X','Y','Z'].entries()) props.Location.value.properties[k].value=Math.round(p.xyz[i]*100);
  existing.push(marker);
}
assert(existing.length<=250,'Marker count exceeds 250');
collection.values=existing;
save.header.saveName=path.basename(target,'.sav');
const written=encode(save), decoded=parse(source,written);
assert.deepEqual(decoded.levels,save.levels);
assert.deepEqual(decoded.header,save.header);
assert(encode(decoded).equals(written),'Marked save does not round-trip');
const temp=target+'.'+process.pid+'.tmp';
try {
  fs.writeFileSync(temp,written,{flag:'wx'});
  fs.copyFileSync(temp,target,fs.constants.COPYFILE_EXCL);
  assert(fs.readFileSync(target).equals(written));
} finally { if (fs.existsSync(temp)) fs.unlinkSync(temp); }
console.log(points.length+' project markers, '+existing.length+' total. Verified '+path.basename(target));
