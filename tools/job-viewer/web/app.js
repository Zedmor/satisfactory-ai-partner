'use strict';
const el=id=>document.getElementById(id);
const esc=s=>String(s??'').replace(/[&<>"']/g,v=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[v]));
const when=t=>new Date(t*1000).toLocaleString(undefined,{month:'short',day:'numeric',hour:'2-digit',minute:'2-digit'});
const num=n=>Number(n).toLocaleString();
function readable(note){
  if(!note?.startsWith('{'))return note;
  try{
    const r=JSON.parse(note);
    if(r.stamp&&r.charged&&r.proxy)return 'Placement verified in game. Inventory charged for '+Object.keys(r.charged).length+' materials. Receipt '+r.proxy.replace('FGBlueprintProxy_','')+'.';
  }catch{}
  return note;
}
const stampCost={Cement:'Concrete',SteelPlate:'Steel Beam',SteelPlateReinforced:'Encased Industrial Beam',IronPlateReinforced:'Reinforced Iron Plate',IronRod:'Iron Rod',SteelPipe:'Steel Pipe',IronPlate:'Iron Plate',HighSpeedWire:'Quickwire'};
const state=j=>j.status||(j.blocked?.length&&['queued','waiting'].includes(j.state)?'blocked':j.state);
const badge=s=>'<span class="badge '+esc(s)+'">'+esc(s)+'</span>';
const isDesign=()=>location.hash.startsWith('#designs');
const path=()=>location.hash.split('/')[1]||'';
const link=(id,design=false)=>'#'+(design?'designs':'queue')+'/'+id;
const group={Open:j=>!['done','cancelled'].includes(j.state),Blocked:j=>state(j)==='blocked',Review:j=>j.state==='review',Done:j=>j.state==='done',All:()=>true};
let data,filter='Open',detailKey,view,busy=false,lastList='',lastDetail='',scrollTop=0;
function overview(){
  const e=data.elevator;
  el('lift').innerHTML='<div><div class="tag gold">Space elevator</div><div class="label">'+(e?(e.paused?'Paused':'Deliveries'):'No signal')+'</div></div>'+
    (e?e.items.map(({name,delivered,total})=>'<div class="metric"><div class="sub">'+esc(name)+'</div><div class="value"><strong>'+num(delivered)+'</strong><small> / '+num(total)+'</small></div><div class="track"><i style="width:'+Math.min(100,100*delivered/Math.max(total,1))+'%"></i></div></div>').join(''):'<div class="sub">Game data unavailable</div>');
  const age=Math.round(Date.now()/1000-data.heartbeat),online=age>=-10&&age<100;
  el('status').textContent=data.paused?'Queue paused':!online?'Worker overdue':data.worker==='telemetry offline'?'Telemetry offline':data.worker==='worker error'?'Worker error':'Worker online';
  el('status').classList.toggle('up',el('status').textContent==='Worker online');
  el('updated').textContent='Checked '+new Date(data.time*1000).toLocaleTimeString();
}
function render(reset=false){
  if(!data)return;
  const design=isDesign(),wanted=path(),mobile=matchMedia('(max-width:790px)').matches;
  if(view!==design){el('search').value='';reset=true;view=design}
  const list=design?data.designs:data.jobs,selected=list.find(j=>j.id===wanted);
  const counts=k=>data.jobs.filter(group[k]).length;
  el('views').innerHTML='<a href="#queue" class="'+(!design?'active':'')+'">Queue <small>'+counts('Open')+' open</small></a><a href="#designs" class="'+(design?'active':'')+'">Blueprints <small>'+data.designs.length+'</small></a>';
  if(!design&&selected&&!group[filter](selected)){
    filter=selected.state==='done'?'Done':group.Open(selected)?'Open':'All';
    reset=true;
  }
  el('filters').hidden=design;
  el('filters').innerHTML=design?'':Object.keys(group).map(k=>'<button data-group="'+k+'" class="'+(k===filter?'active':'')+'">'+k+' '+counts(k)+'</button>').join('');
  const q=el('search').value.toLowerCase().trim();
  const show=list.filter(j=>(design||group[filter](j))&&[j.id,j.title,j.note,j.detail,j.kind,j.reason,j.area].join(' ').toLowerCase().includes(q));
  // Filtering preserves the board's priority and completion order, including ties.
  const active=show.find(j=>j.id===wanted)||show[0];
  const focus=mobile&&wanted&&selected&&active===selected;
  document.body.classList.toggle('focus',!!focus);
  const html=show.map(j=>'<a href="'+link(j.id,design)+'" class="job '+(j===active?'selected':'')+'"><div class="line"><span class="code">'+
    (design?'DESIGN · '+esc(j.id.slice(0,8)):(j.state==='done'?when(j.completed??j.changed):'Priority '+j.rank)+' · '+esc(j.id))+'</span>'+badge(state(j))+'</div><b>'+esc(j.title)+'</b><p>'+esc(j.detail||readable(j.note)||j.reason||'Awaiting first check')+'</p></a>').join('')||'<p class="blank">No matching jobs</p>';
  if(lastList!==html){lastList=html;el('items').innerHTML=html}
  if(reset){
    if(focus)scrollTo(0,0);
    else if(mobile){scrollTo(0,scrollTop);scrollTop=0}
    else if(selected)el('items').querySelector('.selected')?.scrollIntoView({block:'nearest'});
  }
  if(mobile&&!focus)return;
  if(!active){el('detail').innerHTML='<p class="blank">Choose a job to inspect it.</p>';detailKey=null;return}
  showDetail(active,design,reset);
}
function refs(title,ids){
  return !ids.length?'':'<h3>'+title+'</h3>'+ids.map(id=>{
    const j=data.jobs.find(j=>j.id===id);
    return '<div><a class="link" href="'+link(id)+'">'+esc(j?.title||id)+' ↗</a>'+(j?badge(state(j)):'')+'</div>';
  }).join('');
}
function showDetail(j,design,reset){
  const box=el('detail'),k=JSON.stringify(j);
  const changed=detailKey!==j.id;
  detailKey=j.id;
  if(!changed&&lastDetail===k&&!reset)return;
  lastDetail=k;
  const assets=data.media[j.area]||[],s=j.stamp;
  const files=assets.filter(p=>p.endsWith('.png'));
  const text=readable(j.note)||j.detail||j.reason||'Awaiting first check';
  const timestamp=!design&&j.state==='done'?'Completed '+when(j.completed??j.changed):'Updated '+when(j.changed);
  const headline='<a class="back" href="'+(design?'#designs':'#queue')+'">← All '+(design?'designs':'jobs')+'</a><div class="line"><span class="code gold">'+(design?'Blueprint · '+esc(j.id.slice(0,8)):esc(j.id)+' / '+esc(j.kind))+'</span>'+badge(state(j))+'</div><h2>'+esc(j.title)+'</h2><div class="sub">'+(design?'Designer':'Priority '+j.rank)+' · '+timestamp+'</div><p>'+esc(text)+'</p>';
  const oldTop=box.scrollTop,oldGallery=box.querySelector('.gallery')?.scrollLeft||0;
  box.innerHTML=headline+(design?'<a class="call" href="/jobs/'+j.id+'/">View all files &amp; renders ↗</a>':
    (j.reason&&!text.includes(j.reason)?'<p class="notice">'+esc(j.reason)+'</p>':'')+
    (s?'<h3>Placement</h3><p>'+esc(s.name)+'<br>XYZ '+esc(s.pose?.slice(0,3).join(', '))+' m · Yaw '+esc(s.pose?.[3])+'°</p><h3>Blueprint cost</h3><div class="spec">'+Object.entries(s.cost||{}).map(([c,n])=>{
      const name=c.replace(/^Desc_|_C$/g,'');return '<span>'+esc(stampCost[name]||name)+' × '+num(n)+'</span>'
    }).join('')+'</div>':'')+
    (files.length?'<h3>'+esc(j.area)+' · Site reference</h3><div class="gallery">'+files.map(p=>'<a href="'+p+'"><img loading="lazy" alt="'+esc(p.split('/').pop())+'" src="'+p+'"><span>'+esc(p.split('/').pop().replace('.png','').replaceAll('-',' '))+' ⤢</span></a>').join('')+'</div>':'')+
    assets.filter(p=>p.endsWith('.dxf')).map(p=>'<a class="link" download href="'+p+'">↓ '+esc(p.split('/').pop())+'</a>').join('')+
    refs('Requires',j.deps)+refs('Needed by',data.jobs.filter(v=>v.deps.includes(j.id)).map(v=>v.id))+
    '<h3>Recent history</h3><div class="history" id="history">Reading receipts…</div>');
  box.scrollTop=changed?0:oldTop;
  if(!changed&&box.querySelector('.gallery'))box.querySelector('.gallery').scrollLeft=oldGallery;
  if(!design)timeline(j.id);
}
async function timeline(id){
  const target=el('history');
  try{
    const r=await fetch('/api/history/'+id);
    if(!r.ok)throw Error();
    const events=await r.json();
    target.innerHTML=events.map(e=>'<div class="hist"><div class="time">'+badge(e.state)+when(e.at)+'</div><p>'+esc(readable(e.note))+'</p></div>').join('')||'<p>No events yet.</p>';
  }catch{target.textContent='Could not read job history.'}
}
function resetSelection(){
  history.replaceState({},'',isDesign()?'#designs':'#queue');
  el('items').scrollTop=0;render();
}
el('filters').onclick=e=>{if(e.target.dataset.group){filter=e.target.dataset.group;resetSelection()}};
el('search').oninput=resetSelection;
el('items').onclick=()=>{scrollTop=window.scrollY};
addEventListener('hashchange',()=>{if(path())el('search').value='';render(true)});
matchMedia('(max-width:790px)').addEventListener('change',()=>render(true));
async function load(){
  if(busy||document.querySelector('dialog[open]'))return;
  busy=el('refresh').disabled=true;
  try{
    const r=await fetch('/api/board',{signal:AbortSignal.timeout(9000)});
    if(!r.ok)throw Error();
    const first=!data;
    data=await r.json();
    el('warning').hidden=true;
    overview();render(first);
  }catch{
    el('warning').hidden=false;el('warning').textContent='Queue unavailable. Any visible values are from the last successful read.';
    el('status').textContent='Disconnected';el('status').classList.remove('up');
  }finally{busy=el('refresh').disabled=false}
}
el('refresh').onclick=load;
document.addEventListener('visibilitychange',()=>{if(!document.hidden)load()});
setInterval(()=>{if(!document.hidden)load()},15000);
load();
