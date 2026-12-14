// Follow one installed session. Never expose the save itself under the web root.
import {execFile} from 'node:child_process';
import {promisify} from 'node:util';
import {mkdtemp,readdir,stat,readFile,rename,rm,copyFile,writeFile} from 'node:fs/promises';
import {fileURLToPath} from 'node:url';
import {join,dirname} from 'node:path';
import {homedir} from 'node:os';
const exec=promisify(execFile);
const here=dirname(fileURLToPath(import.meta.url));
const config=join(homedir(),'.config/satisfactory-pilot/viewer.json');
export async function refresh({directory,session},root=join(here,'runs',session)){
  if(!/^[a-z0-9_-]+$/i.test(session))throw Error('Invalid session');
  const list=(await readdir(directory)).filter(name=>name.toLowerCase().startsWith(session.toLowerCase()+'_autosave_')&&/^[\w-]+\.sav$/i.test(name));
  const files=await Promise.all(list.map(async name=>({name,...await stat(join(directory,name))})));
  const latest=files.sort((a,b)=>b.mtimeMs-a.mtimeMs)[0];
  if(!latest||!latest.size||Date.now()-latest.mtimeMs<6000)return;
  const key=JSON.stringify([latest.name,latest.mtimeMs,latest.size]);
  const marker=join(dirname(root),'.'+session+'-last-save');
  if(await readFile(marker,'utf8').catch(()=>'')===key)return;
  const work=await mkdtemp(join(dirname(root),'.snapshot-'));
  try{
    const copy=join(work,latest.name),src=join(directory,latest.name);
    await copyFile(src,copy);
    const unchanged=async()=>{const s=await stat(src);return s.size===latest.size&&s.mtimeMs===latest.mtimeMs;};
    if(!await unchanged())return;
    await exec(process.execPath,[join(here,'extract.mjs'),copy,work,'--data-only'],{
      env:{PATH:process.env.PATH,HOME:homedir()},timeout:60000});
    const json=async (d,f)=>JSON.parse(await readFile(join(d,f+'.json'),'utf8'));
    const {meta,groups}=await json(work,'world'),prev=(await json(root,'world')).meta;
    if(prev.session!==session||meta.session!==session||!groups.length||meta.saved<prev.saved||
      (await json(work,'analysis')).header.saved!==meta.saved||!(await json(work,'ground')).points.length)
      throw Error('Save validation failed');
    if(!await unchanged())return;
    for(const f of ['ground.json','analysis.json','world.json'])await rename(join(work,f),join(root,f));
    await writeFile(marker,key);
    return meta.saved;
  }finally{await rm(work,{recursive:true,force:true});}
}
export function watchSaves(){
  let active,lastFailed=false;
  const tick=()=>{if(!active)active=readFile(config,'utf8').catch(e=>{if(e.code!=='ENOENT')throw e;})
    .then(async raw=>{if(!raw)return;const saved=await refresh(JSON.parse(raw));lastFailed=false;
      if(saved)console.log('Viewer updated from autosave',saved);})
    .catch(()=>{if(!lastFailed)console.warn('Viewer refresh failed, retaining previous snapshot.');lastFailed=true;})
    .finally(()=>{active=null;});};
  const timer=setInterval(tick,20000);tick();
  return async()=>{clearInterval(timer);await active;};
}
