// Read the serialized project ledger. A shipment, a belt or a dock is not a payment.
import fs from 'node:fs';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {parseSave,cls,leaf,val} from '../planner/savelib.mjs';

const file=process.argv[2];
const digest=()=>createHash('sha256').update(fs.readFileSync(file)).digest('hex');
const hash=digest();
const world=parseSave(file);
assert.equal(world.header.sessionName,'test');
const managers=world.objs.filter(o=>cls(o)==='BP_GamePhaseManager_C');
assert.equal(managers.length,1);
const state=managers[0].properties;
assert.equal(leaf(state.mTargetGamePhase.value.pathName),'GP_Project_Assembly_Phase_4');
assert.equal(leaf(state.mCurrentGamePhase.value.pathName),'GP_Project_Assembly_Phase_3');
const target={7:500,6:500,8:250,9:100};
const paid={};
for(const {properties:p} of state.mTargetGamePhasePaidOffCosts.values){
 const [,id]=/^Desc_SpaceElevatorPart_([6-9])_C$/.exec(leaf(p.ItemClass.value.pathName));
 assert(!Object.hasOwn(paid,id));
 const n=p.amount.value;
 assert(Number.isInteger(n)&&n>=0&&n<=target[id]);
 paid[id]=n;
}
assert.equal(Object.keys(paid).length,4);
assert.equal(hash,digest());
const receipt={saved:fs.statSync(file).mtime.toISOString(),hash,target,paid};
if(!process.argv.includes('--json'))console.log(receipt);
if(process.argv.includes('--full')||process.argv.includes('--after')){
 assert.deepEqual(paid,target,'The saved elevator is not fully paid');
 const tower=save=>{
  const rows=save.objs.filter(o=>cls(o)==='Build_SpaceElevator_C');
  assert.equal(rows.length,1);
  assert.equal(leaf(rows[0].instanceName),'Build_SpaceElevator_C_2147315430');
  return rows[0].instanceName;
 };
 const original=tower(world);
 if(process.argv.includes('--after')){
  // Keep a fully paid checkpoint before interacting with the lever.
  // Launch consumes that ledger and replaces the target in the next save.
  const path=process.argv[process.argv.indexOf('--after')+1];
  assert(path&&path!==file,'Supply a separate post-launch checkpoint');
  const checksum=()=>createHash('sha256').update(fs.readFileSync(path)).digest('hex');
  const afterHash=checksum();
  assert.notEqual(afterHash,hash);
  const after=parseSave(path);
  assert.equal(after.header.sessionName,world.header.sessionName);
  assert.equal(after.header.mapName,world.header.mapName);
  assert(after.header.playDurationSeconds>world.header.playDurationSeconds);
  assert(Number(after.header.saveDateTime)>Number(world.header.saveDateTime));
  assert.equal(tower(after),original);
  const found=after.objs.filter(o=>cls(o)==='BP_GamePhaseManager_C');
  assert.equal(found.length,1);
  const current=leaf(val(found[0],'mCurrentGamePhase').pathName);
  const next=leaf(val(found[0],'mTargetGamePhase').pathName);
  assert.equal(current,'GP_Project_Assembly_Phase_4');
  assert.equal(next,'GP_Project_Assembly_Phase_5');
  assert.equal(checksum(),afterHash);
  assert.equal(digest(),hash);
  const proof={before:hash,after:afterHash,current,next,play:after.header.playDurationSeconds};
  if(process.argv.includes('--json')){
   console.log(JSON.stringify({...proof,paid,paidAt:Math.trunc(Number(world.header.saveDateTime)/1000)}));
  }else console.log(proof);
 }
}
if(process.argv.includes('--e1')){
 assert.equal(paid[6],500);
 assert.equal(paid[7],500);
 const path=new URL('../planner/runs/e1/commission/elevator-paid.json',import.meta.url);
 fs.writeFileSync(path,JSON.stringify(receipt,null,2)+'\n',{flag:'wx'});
}
