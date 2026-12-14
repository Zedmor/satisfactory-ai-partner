import {readFile,access,readdir} from 'node:fs/promises';
import {homedir} from 'node:os';
import {join} from 'node:path';

const esc=v=>String(v??'').replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;');
const image=async path=>{
 if(!path)return '';
 const buf=await readFile(path);
 if(buf.length>25*1024*1024||buf.readUInt32BE(0)!==0x89504e47)throw Error('Expected PNG');
 return '<img src="data:image/png;base64,'+buf.toString('base64')+'">';
};
async function executable(){
 const cache=join(homedir(),'.cache','puppeteer','chrome');
 const candidates=[process.env.CHROME_BIN,'/opt/google/chrome/chrome','/usr/bin/chromium',...(await readdir(cache).catch(()=>[])).sort().reverse().map(v=>join(cache,v,'chrome-linux64','chrome'))];
 for(const p of candidates)if(p&&await access(p).then(()=>true,()=>false))return p;
}
export async function jobCard({category,title,status,good=true,panels=[],steps=[],metrics=[],caption}){
 const {chromium}=await import('../tools/viewer/node_modules/playwright-core/index.mjs');
 const pictures=await Promise.all(panels.map(async ([name,path])=>'<figure>'+await image(path)+'<figcaption>'+esc(name)+'</figcaption></figure>'));
 const browser=await chromium.launch({executablePath:await executable(),headless:true});
 try{
  const page=await browser.newPage({viewport:{width:1500,height:400},javaScriptEnabled:false,offline:true});
  await page.setContent(`<!doctype html><meta charset=utf-8><meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src data:;style-src 'unsafe-inline'">
  <style>
  *{box-sizing:border-box}body,figure{margin:0}body{padding:40px 48px;background:#0d1821;color:#f4f6ef;font:25px 'Liberation Sans',Arial,sans-serif;border-top:9px solid #ffb341}
  header,section,nav,main{display:flex;align-items:center;gap:20px}header{justify-content:space-between}h1{margin:7px 0 20px;font-size:50px;line-height:1.1;letter-spacing:-1px}
  b{color:#ffbf5b;text-transform:uppercase;font-size:20px;letter-spacing:3px}
  strong{color:${good?'#6ae1be':'#ffc572'};padding:11px 18px;border:2px solid;border-radius:9px;text-transform:uppercase;font-size:23px}
  figure{flex:1;min-width:0}img{display:block;width:100%;height:395px;object-fit:contain;background:#132430}figcaption{padding:12px 16px;color:#c6d8e2;background:#1c303f;font-size:23px}
  nav{margin:28px 0;gap:16px}nav span{flex:1;text-align:center;font-weight:bold;padding:17px 0;border-radius:6px;background:#244358;font-size:25px}
  nav i{color:#ffbc54;font-size:35px;font-style:normal}main{justify-content:space-between;align-items:stretch}main div{color:#b2c7d4;flex:1;border-left:4px solid #4a8292;padding-left:20px;font-size:22px}em{font-size:32px;display:block;color:white;font-style:normal;font-weight:bold;margin-bottom:4px}
  footer{font-size:23px;line-height:1.4;color:#c1d3de;margin-top:22px;overflow-wrap:anywhere}
  </style><header><div><b>${esc(category)}</b><h1>${esc(title)}</h1></div><strong>${esc(status)}</strong></header>
  <section>${pictures.join('')}</section><nav>${steps.map(s=>'<span>'+esc(s)+'</span>').join('<i>→</i>')}</nav>
  <main>${metrics.map(([k,v])=>'<div><em>'+esc(v)+'</em>'+esc(k)+'</div>').join('')}</main><footer>${esc(caption)}</footer>`);
  return await page.screenshot({type:'jpeg',quality:91,fullPage:true});
 }finally{await browser.close()}
}
export async function designVisual(job){
 if(!/^[0-9a-f-]{36}$/i.test(job.id))throw Error('Invalid job ID');
 const root=new URL('../tools/planner/runs/designer/'+job.id+'/round-1/cad/',import.meta.url);
 const layouts=[['3D model','model-3d.png'],['Floor plan','ga-L1.png'],['Key plan','keyplan.png'],['Process diagram','pfd.png']];
 const panels=[];
 for(const [name,file] of layouts){
  const path=new URL(file,root);
  if(await access(path).then(()=>true,()=>false))panels.push([name,path]);
  if(panels.length===2)break;
 }
 return jobCard({category:'Foreman   /   Blueprint Designer',title:'Design review · '+job.id.slice(0,8),status:job.status,good:job.status==='ready',panels,
   steps:['Design request',panels.length?'Drawing set':'No drawings available',job.status==='ready'?'Ready for review':'Check job log'],
   caption:'Design job · '+String(job.detail??'').slice(0,240)});
}

// Screenshot of the live work board. Static text only, no external URLs or page scripts.
export async function queueVisual(board,focus=[]){
  const {chromium}=await import('../tools/viewer/node_modules/playwright-core/index.mjs');
  const rows=board.jobs.filter(j=>j.state!=='cancelled');
  const done=rows.filter(j=>j.state==='done').sort((a,b)=>b.changed-a.changed);
  const open=rows.filter(j=>j.state!=='done');
  const shown=[...new Set([...focus,...open,...done.slice(0,4)])].slice(0,16);
  const name=board.paused?'Paused':board.worker;
  const row=j=>{
    let note=j.note||'Awaiting check';
    if(j.kind==='stamp'&&j.state==='done'){
      try{
        const {stamp,charged}=JSON.parse(note);
        if(stamp&&charged)note=stamp+'   ·   '+Object.values(charged).reduce((a,b)=>a+b,0).toLocaleString('en-US')+' items charged';
      }catch{}
    }
    return '<article class="'+(focus.includes(j)?'active':'')+'"><b class="'+esc(j.state)+'">'+esc(j.state)+'</b><span>'+esc(j.id)+'</span><strong>'+esc(j.title)+'</strong><div>'+esc(note.slice(0,128))+'</div></article>';
  };
  const browser=await chromium.launch({executablePath:await executable(),headless:true});
  try{
    const page=await browser.newPage({viewport:{width:1560,height:340},javaScriptEnabled:false,offline:true});
    await page.setContent(`<!doctype html><meta charset="utf-8"><meta http-equiv="Content-Security-Policy" content="default-src 'none';style-src 'unsafe-inline'">
    <style>*{box-sizing:border-box}body{margin:0;padding:35px 42px;background:#101d29;color:#fafdfd;font:21px 'Liberation Sans',sans-serif;border-top:8px solid #f9b147}
    header,section{display:flex;align-items:center;justify-content:space-between}header{color:#f9b147;letter-spacing:2px;font-weight:bold;text-transform:uppercase}
    h1{font-size:45px;margin:17px 0}em{font-size:29px;font-style:normal;color:#72dfc6}aside{display:flex;gap:5px;margin:4px 0 28px}i{flex:1;height:11px;background:#2b4356}
    article{display:grid;grid-template-columns:118px 190px 510px 1fr;align-items:center;border-bottom:1px solid #2a465a;padding:14px;gap:17px}
    .active{background:#23445b;border-left:5px solid #79e0cb}b{text-transform:uppercase;font-size:18px;color:#ffd07d}.done,i.done{color:#76e4c9}i.done{background:#58cbb0}.review{color:#ff927d}
    span,div,footer{color:#b6cbd8;overflow-wrap:anywhere}strong{overflow-wrap:anywhere}footer{margin-top:24px;font-size:19px}</style>
    <header>Hamburg &nbsp; / &nbsp; Factory operations<small>${esc(name)}</small></header>
    <section><h1>Construction and commissioning</h1><em>${done.length} / ${rows.length} checks and jobs complete</em></section>
    <aside>${[...done,...open].map(j=>'<i class="'+esc(j.state)+'"></i>').join('')}</aside>
    ${shown.map(row).join('')}
    <footer>Field work requires a verified receipt. Rates must hold for three minutes. &nbsp; · &nbsp; Last worker check ${esc(board.heartbeat?new Date(board.heartbeat*1000).toUTCString():'unavailable')}</footer>`);
    return await page.screenshot({type:'jpeg',quality:92,fullPage:true});
  }finally{await browser.close();}
}
