// Usage: node tools/showcase/outputs.mjs PRIVATE_CHECKPOINT_DIRECTORY
// Emit only item names and hourly estimates. Never serialize a save object into site data.
import fs from 'node:fs';
import {join} from 'node:path';
import {createHash} from 'node:crypto';
import {analyze, loadGameData, parseSave} from '../planner/savelib.mjs';
const data=loadGameData();
const catalog=JSON.parse(fs.readFileSync(new URL('./saves.json',import.meta.url)));
const fallback=['Concrete','Iron Plate','Steel Beam','Plastic','Motor','Cable','Screws'];
const series={
 'research-lot':['Cooling System','Fused Modular Frame','Aluminum Casing','Heat Sink','Alclad Aluminum Sheet'],
 handoff:['Concrete','Steel Beam','Plastic','Computer'],
 survey:['Concrete','Iron Plate','Steel Beam','Motor'],
 early:['Concrete','Iron Plate','Steel Beam','Plastic'],
 products:['Concrete','Steel Beam','Aluminum Casing','Alclad Aluminum Sheet'],
 quartz:['Silica','Aluminum Ingot','Aluminum Casing','Alclad Aluminum Sheet'],
 rail:['Concrete','Aluminum Scrap','Aluminum Ingot','Aluminum Casing'],
 aluminum:['Aluminum Scrap','Aluminum Ingot','Aluminum Casing','Alclad Aluminum Sheet'],
 controls:['Motor','Computer','Aluminum Casing','Alclad Aluminum Sheet'],
 tier8:['Computer','Heavy Modular Frame','Motor','Aluminum Casing'],
 advanced:['Aluminum Ingot','Aluminum Casing','Alclad Aluminum Sheet','Computer'],
 g3:['Coal','Petroleum Coke','Plastic','Aluminum Ingot'],
 radio:['Quartz Crystal','Crystal Oscillator','Computer','Aluminum Casing'],
 startup:['Radio Control Unit','Crystal Oscillator','Computer','Aluminum Casing'],
 iron:['Assembly Director System','Adaptive Control Unit','Heavy Modular Frame','Iron Plate'],
 elevator:['Assembly Director System','Adaptive Control Unit','Supercomputer','Radio Control Unit'],
 crude:['Plastic','Circuit Board','Computer','Supercomputer'],
 sink:['Plastic','Concrete','Screws','Iron Plate'],
 oil:['Assembly Director System','Magnetic Field Generator','Computer','Plastic'],
 nitrogen:['Fused Modular Frame','Heat Sink','Cooling System','Modular Engine'],
 rockets:['Thermal Propulsion Rocket','Nuclear Pasta','Turbo Motor','Cooling System'],
 halfway:['Thermal Propulsion Rocket','Nuclear Pasta','Pressure Conversion Cube','Copper Powder'],
 glazing:['Turbo Motor','Thermal Propulsion Rocket','Cooling System','Pressure Conversion Cube'],
 access:['Cooling System','Turbo Motor','Thermal Propulsion Rocket','Nuclear Pasta'],
 pier:['Turbo Motor','Thermal Propulsion Rocket','Cooling System','Nuclear Pasta'],
 paid:['Nuclear Pasta','Thermal Propulsion Rocket','Copper Powder','Cooling System','Fused Modular Frame','Aluminum Casing'],
 launch:['Aluminum Casing','Cooling System','Fused Modular Frame','Copper Powder','Alclad Aluminum Sheet','Steel Pipe'],
 'split-feeds':['Fused Modular Frame','Cooling System','Heat Sink','Turbo Motor'],
 'cube-supply':['Pressure Conversion Cube','Copper Powder','Nuclear Pasta','Copper Ingot']
};
for(const {id,sha} of catalog){
 if(process.argv[3] && id!==process.argv[3])continue;
 if(!/^[a-z][a-z0-9-]+$/.test(id))throw Error('Invalid ID');
 const path=join(process.argv[2],id+'.sav');
 if(createHash('sha256').update(fs.readFileSync(path)).digest('hex')!==sha)throw Error(id);
 // The viewer rounds the displayed balance to tenths per minute. Sum before
 // rounding so a quarter of a Nuclear Pasta per minute stays at 15 per hour.
 const {machines}=analyze(parseSave(path),data);
 const rates=new Map();
 for(const m of machines)for(const [item,rate] of m.out)
  rates.set(item,(rates.get(item)||0)+rate*m.util*60);
 for(const [item,total] of rates)rates.set(item,Math.round(total));
 const output=[...new Set([...(series[id]||series.halfway),...fallback])]
  .filter(name=>rates.get(name)>0).slice(0,4).map(name=>[name,rates.get(name)]);
 console.log(JSON.stringify({id,sha,output}));
}
