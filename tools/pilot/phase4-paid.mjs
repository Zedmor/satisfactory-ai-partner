// Read the serialized project ledger. A shipment, a belt or a dock is not a payment.
import fs from 'node:fs';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {parseSave,cls,leaf} from '../planner/savelib.mjs';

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
console.log(receipt);
if(process.argv.includes('--e1')){
 assert.equal(paid[6],500);
 assert.equal(paid[7],500);
 const path=new URL('../planner/runs/e1/commission/elevator-paid.json',import.meta.url);
 fs.writeFileSync(path,JSON.stringify(receipt,null,2)+'\n',{flag:'wx'});
}
