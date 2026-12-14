'use strict';
const $=s=>document.querySelector(s);
const D=JSON.parse($('#snapshot').textContent);
const esc=v=>String(v).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const time=t=>new Date(t*1000).toLocaleString('en-US',{month:'short',day:'numeric',hour:'numeric',minute:'2-digit',timeZoneName:'short'});
const fmt=n=>Number(n).toLocaleString('en-US',{maximumFractionDigits:2});
const sum=k=>D.lines.reduce((n,l)=>n+l[k],0);
const active=sum('active'),units=sum('units'), done=D.jobs.filter(j=>j.state==='done').sort((a,b)=>b.at-a.at);
const open=D.jobs.filter(j=>!['done','cancelled'].includes(j.state)).sort((a,b)=>a.rank-b.rank);
const job=k=>D.jobs.find(j=>j.id===k);
const areas=D.sites?.labels||{}, keys=D.sites?.plans||{};
const plan=a=>D.plans.find(p=>p.name===(keys[a]||a));
const label=a=>areas[a]||'Factory operations';
function place(area){
 const a=area||'factory',p=plan(a),v=D.sites.views?.[a];
 const target=p?'plan='+encodeURIComponent(p.name):v?'view='+encodeURIComponent(v):'';
 return target?'<a class="location" href="map.html?'+target+'">'+esc(label(a))+' ↗</a>':'<span class="location">'+esc(label(a))+'</span>';
}
const media=a=>{
 if(a==='l2')return [...Object.entries(D.media.l2||{}),['Hamburg-to-Works-drawing',D.media.p1?.['P1-freight']]].filter(([,src])=>src);
 if(!a)return [['Factory-telemetry-example',D.media.c8?.['C8-curve']]].filter(([,src])=>src);
 return Object.entries(D.media[a]||{});
};
const preview=path=>D.cards?.[path]||path;
const image=(path,title)=>'<button class="picture" data-image="'+esc(path)+'" aria-label="Enlarge '+esc(title)+'"><img loading="lazy" decoding="async" src="'+esc(preview(path))+'" alt="'+esc(title)+'"></button>';
function bar(current,total){return '<div class="progress"><i style="width:'+Math.min(100,100*current/Math.max(total,1))+'%"></i></div>'}
const phase5=D.phase===5;
const orderNames=phase5?['Nuclear Pasta','Biochemical Sculptor','AI Expansion Server','Ballistic Warp Drive']:['Assembly Director System','Magnetic Field Generator','Thermal Propulsion Rocket','Nuclear Pasta'];
const orderKeys=phase5?['pasta','sculptors','servers','drives']:['directors','magnets','rockets','pasta'];
const recent=(D.deliveries||[]).map(([at,paid])=>({at,paid}));
const previousHour=(D.launch&&!phase5)?null:recent.find(s=>Math.abs(D.at-s.at-3600)<=90);
function goals(){
 return '<section class="wrap goals" aria-label="Space Elevator orders">'+D.elevator.map((r,i)=>{
  const filled=r.delivered>=r.goal,k=orderNames.indexOf(r.item);
  const baseline=previousHour?.paid[k];
  const delta=Number.isFinite(baseline)?r.delivered-baseline:null;
  const change=delta>0?'<span class="mint">+'+fmt(delta)+' in the last hour</span>':
   filled?'Trace production':delta===0?'No deliveries in the last hour':fmt(r.goal-r.delivered)+' still needed';
  return '<a class="goal '+(filled?'success':'')+'" href="#operations/'+(orderKeys[k]||'')+'">'+
   '<small>0'+(i+1)+' &nbsp; / &nbsp; '+(filled?'✓ DELIVERED':Math.floor(100*r.delivered/r.goal)+'%')+'</small>'+
   '<strong>'+esc(r.item)+'</strong><div><b>'+fmt(r.delivered)+'</b> / '+fmt(r.goal)+'</div>'+
   bar(r.delivered,r.goal)+'<div class="pace">'+change+'<span aria-hidden="true">→</span></div></a>';
 }).join('')+'</section>';
}
function spark(values,color='#83d6be'){
 if(!values.length)return '';
 const top=Math.max(.01,...values);
 return '<svg class="spark" viewBox="0 0 200 48" preserveAspectRatio="none" aria-hidden="true"><polyline points="'+values.map((v,i)=>[i*200/(values.length-1||1),46-v*43/top].join(',')).join(' ')+'" fill="none" stroke="'+color+'" stroke-width="2" vector-effect="non-scaling-stroke"/></svg>';
}
function grid(){
 const a=D.power.power_consumed,b=D.power.power_capacity;
 const draw=a.at(-1)[1],cap=b.at(-1)[1];
 const max=Math.max(...a.concat(b).map(v=>v[1]));
 function curve(rows,col){
  let prev;
  const d=rows.map(([t,v])=>{const cmd=t-prev<=75?'L':'M';prev=t;return cmd+(t-D.at+3600)/12+' '+(96-v*90/max)}).join(' ');
  return '<path d="'+d+'" stroke="'+col+'" stroke-width="2" fill="none" vector-effect="non-scaling-stroke"/>';
 }
 return '<div class="box"><div class="eyebrow">Power · previous hour</div><h3>'+fmt(draw)+' <em>MW drawn</em></h3><svg class="power" viewBox="0 0 300 102" preserveAspectRatio="none" role="img" aria-label="Amber power usage and green capacity in megawatts">'+curve(a,'#ffaf44')+curve(b,'#79d8bd')+'</svg><div class="pair"><span>Capacity</span><b class="mint">'+fmt(cap)+' MW</b></div><div class="pair"><span>Spare across grids</span><b>'+fmt(cap-draw)+' MW</b></div></div>';
}
function aside(){
 return '<aside><div class="box"><div class="eyebrow">Factory snapshot</div><h3>'+active+' <em>/ '+units+' units active</em></h3>'+bar(active,units)+'<div class="pair"><span>Production lines</span><b>'+D.lines.length+'</b></div><div class="pair"><span>Completed orders</span><b>'+done.length+'</b></div><a class="more" href="#operations">Explore operations →</a></div>'+grid()+'<div class="box"><div class="eyebrow">Engineering library</div><h3>'+D.plans.length+' <em>3D plans</em></h3><p>Compare the proposed layout with the saved factory. Select a site to inspect its equipment and materials.</p><a class="more" href="map.html?plan=p1">Visit Aluminum Works ↗</a><p>Save · '+esc(D.saved)+'</p></div></aside>';
}
const checkpoints=D.saves||[];
const milestones=D.milestones||[];
const feed=[...milestones.map(m=>({...m,j:job(m.job),source:'Milestone'})),...checkpoints.map(s=>({...s,j:s,source:'Saves'})),...D.reports.map(r=>({...r,j:job(r.job),source:'Discord'})).filter(r=>r.j),...done.map(j=>({j,at:j.at,title:j.title,source:'Completed'}))].sort((a,b)=>b.at-a.at);
const locations=r=>[...new Set([r.j.area||'factory',...(r.panels||[]).map(p=>p.area)])];
const reportArt=r=>!r.panels?'':'<div class="gallery plates">'+r.panels.map(p=>'<figure>'+image(p.src,p.caption)+'<figcaption>'+esc(p.caption)+'<br>'+place(p.area)+'</figcaption></figure>').join('')+'</div>';
// Resolve only reviewed snapshot paths. Photo order is editorial, not filename order.
const drawings={'ga-L1':'Floor plan','pfd':'Process flow diagram','site-plan':'Site plan','site-plan-detail-a':'Site plan detail',
 'C8-curve':'Accelerator power trial','C8-field':'Accelerator layout','C6-dispatch':'Copper dispatch','C6-survey':'Workshop survey',
 'C7-field':'Assembly layout','C5-services':'Service connections','E1-survey':'Assembly bay survey','E1-deliveries':'Order deliveries',
 'P1-freight':'Hamburg freight route','P1-feeder':'Station feeder','P1-bauxite':'Bauxite conveyor','P1-water':'Intake and process water',
 'O2-main':'Shore crossing profile','O2-plant':'Polymer plant layout','G3':'Fuel generation plan','G6':'Geothermal connections',
 'N1':'Well and feeder','N3-duty':'Water well commissioning','W1':'Wiring hall plan','Propulsion':'Motor and rocket halls'};
const assets=new Map();
for(const [area,bank] of Object.entries(D.media)){
 for(const [name,src] of Object.entries(bank)){
  const shot=D.sites.photos?.[area]?.[name];
  if(!shot&&assets.get(src)?.shot)continue;
  assets.set(src,{area,shot:!!shot,caption:shot||drawings[name]||name.replaceAll('-',' ')});
 }
}
function slides(r){
 const {j}=r,area=j.area||'factory';
 if(r.source==='Saves'){
  const selected=new Map([[j.cover,{src:j.cover,caption:j.photo,alt:j.title+' · '+j.photo,shot:true}]]);
  for(const {src,caption,cad} of j.panels||[]){
   if(!selected.has(src))selected.set(src,{src,caption,cad,alt:j.title+' · '+caption,shot:!!assets.get(src)?.shot});
  }
  return [...selected.values()];
 }
 const panels=r.source==='Completed'?D.reports.filter(report=>report.job===j.id).flatMap(report=>report.panels||[]):r.panels||[];
 const captions=new Map(panels.map(p=>[p.src,p]));
 const shots=Object.keys(D.sites.photos?.[area]||{}).map(k=>D.media[area]?.[k]);
 const extras=D.sites.supplements?.[area]?.map(key=>{
  const [bank,name]=key.includes('/')?key.split('/'):[area,key];
  return D.media[bank]?.[name];
 })??media(j.area).map(([,src])=>src);
 const annotated=panels.map(p=>p.src);
 // Every report opens with a site view, followed by its checkpoint or project drawing.
 const order=[D.sites.jobs?.[j.id]&&j.cover,...annotated,...shots,...extras,j.cover];
 const photos=order.filter(src=>assets.get(src)?.shot);
 const paths=new Set([...photos,...annotated,j.cover,...extras].filter(Boolean));
 const [bank,key]=(r.checkpoint?'cad/'+r.checkpoint:D.sites.cad[area]).split('/');
 const drawing=D.media[bank][key];
 paths.delete(drawing);
 const frames=[...paths].map(src=>{
  const asset=assets.get(src),panel=captions.get(src);
  const caption=panel?.caption||asset?.caption||'Site illustration';
  const site=panel?.area||asset?.area||area;
  return {src,caption,alt:label(site)+' · '+caption,shot:asset?.shot};
 });
 const title=bank==='cad'?checkpoints.find(s=>s.id===key)?.title||label(area):label(area);
 const caption='CAD · '+(bank==='cad'?'Saved layout':'Project drawing');
 frames.splice(1,0,{src:drawing,caption,alt:title+' · '+caption,cad:true});
 return frames;
}
const arrow=(direction,d)=>'<button class="slide-'+direction+'" aria-label="'+direction+' image"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="'+d+'"/></svg></button>';
const galleries=new WeakMap();
function carousel(el,r){
 const items=r.images??=slides(r),n=items.length;
 if(!n){el.className='stamp';el.textContent='✓';return}
 const first=items[r.index??=0];
 el.innerHTML=image(first.src,first.alt);
 const button=el.querySelector('.picture'),img=button.querySelector('img');
 button.setAttribute('aria-haspopup','dialog');
 img.draggable=false;
 button.classList.toggle('drawing',!first.shot);
 if(n===1){
  if(r.source==='Saves'){
   const rows=checkpoints.slice().reverse();
   galleries.set(button,{items:rows.map(s=>({src:s.cover,alt:s.title+' · '+s.photo})),index:()=>rows.findIndex(s=>s.id===r.id)});
  }
  return;
 }
 el.setAttribute('role','group');
 el.setAttribute('aria-roledescription','carousel');
 el.setAttribute('aria-label',r.title);
 el.insertAdjacentHTML('beforeend','<div class="slide-bar">'+arrow('previous','M15 5l-7 7 7 7')+
  '<div role="status" aria-atomic="true"><span></span><b></b></div>'+arrow('next','M9 5l7 7-7 7')+'</div>');
 const caption=el.querySelector('[role=status] span'),count=el.querySelector('[role=status] b');
 function select(index){
  r.index=(index+n)%n;
  const item=items[r.index];
  if(button.dataset.image!==item.src){
   button.dataset.image=item.src;
   img.src=preview(item.src);
   img.alt=item.alt;
   button.setAttribute('aria-label','Enlarge '+item.alt);
   button.classList.toggle('drawing',!item.shot);
  }
  caption.textContent=caption.title=item.caption;
  count.textContent=(r.index+1)+' / '+n;
  el.style.setProperty('--progress',(r.index+1)*100/n+'%');
 }
 galleries.set(button,{items,index:()=>r.index,select});
 select(r.index);
 el.querySelector('.slide-previous').onclick=()=>select(r.index-1);
 el.querySelector('.slide-next').onclick=()=>select(r.index+1);
 el.onkeydown=e=>{
  if(e.altKey||e.ctrlKey||e.metaKey)return;
  const moves={ArrowLeft:r.index-1,ArrowRight:r.index+1,Home:0,End:n-1};
  if(Object.hasOwn(moves,e.key)){e.preventDefault();select(moves[e.key])}
 };
 let start,swiped=false;
 button.onpointerdown=e=>{
  swiped=false;
  start=e.isPrimary&&e.pointerType!=='mouse'?e:null;
 };
 button.onpointercancel=()=>{start=null};
 button.onpointerup=e=>{
  if(start?.pointerId!==e.pointerId)return;
  const dx=e.clientX-start.clientX,dy=e.clientY-start.clientY;
  start=null;
  if(Math.abs(dx)<Math.max(36,Math.abs(dy)*1.5))return;
  swiped=true;
  select(r.index+(dx<0?1:-1));
 };
 button.onclick=e=>{if(swiped&&e.detail){e.stopPropagation();swiped=false}};
}
function news(initial){
 const sites=[...new Set(feed.flatMap(locations))].sort((a,b)=>label(a).localeCompare(label(b)));
 $('#content').innerHTML=hero()+launchStatus()+goals()+intro()+
 '<div class="wrap split"><div><div class="row" id="updates"><div class="feed-title"><h2>Build feed</h2><a href="feed.xml" aria-label="Subscribe to the RSS feed">RSS ↗</a></div><div class="tabs"><button class="on">All</button><button>Discord</button><button>Completed</button><button>Milestones</button><button>Saves</button></div></div><div class="tools feed-tools"><input type="search" placeholder="Search build updates" aria-label="Search build updates"><select aria-label="Build site"><option value="">All sites</option>'+sites.map(a=>'<option value="'+esc(a)+'">'+esc(label(a))+'</option>').join('')+'</select><span id="count" role="status"></span></div><div id="feed"></div><button id="more">Show more ↓</button></div>'+aside()+'</div>';
 let filter=initial==='milestones'?'Milestones':'All',limit=7;
 function markTab(){
  document.querySelectorAll('.tabs button').forEach(b=>{
   b.classList.toggle('on',b.textContent===filter);
   b.setAttribute('aria-pressed',b.textContent===filter);
  });
 }
 markTab();
 function show(){
  const site=$('select').value, term=$('input[type=search]').value.trim().toLowerCase();
  const list=feed.filter(x=>(!site||locations(x).includes(site))&&
   [x.title,x.text,x.j.title,x.j.id,...locations(x).map(label),...(x.panels||[]).map(p=>p.caption)].join(' ').toLowerCase().includes(term)).filter(x=>filter==='All'
   ? x.source!=='Completed'||x.j.id.startsWith('p5-')||!D.reports.some(r=>r.job===x.j.id&&Math.abs(r.at-x.at)<3600)
   : filter==='Milestones'?x.source==='Milestone'||x.source==='Saves'||x.j.id.startsWith('p5-'):filter===x.source);
  $('#count').textContent=list.length+' update'+(list.length===1?'':'s');
  $('#feed').innerHTML=list.slice(0,limit).map(story).join('')||'<p>No matching updates. Try another site, source or keyword.</p>';
  document.querySelectorAll('#feed .carousel').forEach((el,i)=>carousel(el,list[i]));
  $('#more').hidden=limit>=list.length;
 }
 if(sites.includes(initial))$('select').value=initial;
 $('select').onchange=()=>{
  history.replaceState(null,'','#news'+($('select').value?'/'+$('select').value:''));
  limit=7;show();
 };
 $('input[type=search]').oninput=()=>{limit=7;show()};
 document.querySelectorAll('.tabs button').forEach(b=>b.onclick=()=>{
  filter=b.textContent;limit=7;markTab();
  if(filter==='Milestones')$('select').value='';
  history.replaceState(null,'',filter==='Milestones'?'#news/milestones':'#news'+($('select').value?'/'+$('select').value:''));
  show();
 });
 $('#more').onclick=()=>{limit+=10;show()};show();
}
function queue(id){
 const j=job(id);
 if(j){
  const stories=[...D.reports,...milestones].filter(r=>r.job===id).sort((a,b)=>b.at-a.at);
  const location=plan(j.area);
  const shown=new Set(stories.flatMap(r=>(r.panels||[]).map(p=>p.src)));
  const other=media(j.area).filter(([,path])=>!shown.has(path));
  const related=feed.some(x=>locations(x).includes(j.area||'factory'));
  $('#content').innerHTML='<div class="wrap detail"><a class="more" href="#queue">← Work orders</a><div class="eyebrow">'+esc(j.state)+' · Priority '+j.rank+' · '+time(j.at)+'</div><h1>'+esc(j.title)+'</h1>'+place(j.area)+(location?' &nbsp; <em>Plan center · '+location.center.map(Math.round).join(', ')+' m</em>':'')+
   checkpointLink(j)+
   (related?'<p><a class="more" href="#news/'+(j.area||'factory')+'">All updates from this site →</a></p>':'')+
   (j.deps.length?'<p>Depends on '+j.deps.filter(job).map(k=>'<a href="#queue/'+k+'">'+esc(job(k).title)+'</a>').join(' · ')+'</p>':'')+
   stories.map(r=>'<div class="report box" id="report-'+(r.id||Math.round(r.at*1000))+'"><small class="violet">'+(r.id?'Phase 5 · Milestone':'Discord · Satisfactory Foreman')+' &nbsp; / &nbsp; '+time(r.at)+'</small><h2>'+esc(r.title)+'</h2><p>'+esc(r.text)+'</p>'+reportArt(r)+'</div>').join('')+
   (other.length?'<h2>Site photos & drawings</h2><div class="gallery">'+other.map(([name,p])=>'<figure>'+image(p,name)+'<figcaption>'+esc(name.replaceAll('-',' '))+'</figcaption></figure>').join('')+'</div>':'')+'</div>';return;
 }
 $('#content').innerHTML='<div class="wrap heading"><div class="eyebrow">Foreman · Construction queue</div><h1>Work orders</h1><p>'+open.length+' open by priority &nbsp; / &nbsp; '+done.length+' completed, newest first</p></div><div class="wrap"><div class="tools"><input type="search" placeholder="Find a project" aria-label="Find a project"><select aria-label="Order status"><option>All</option><option>Open</option><option>Completed</option><option>Cancelled</option></select></div><div id="orders"></div></div>';
 function render(){
  const key=$('input[type=search]').value.toLowerCase(),f=$('select').value;
  const lists={Open:open,Completed:done,Cancelled:D.jobs.filter(j=>j.state==='cancelled')};
  $('#orders').innerHTML=Object.entries(lists).filter(([k])=>f==='All'||f===k).map(([k,v])=>{
   const items=v.filter(j=>(j.id+' '+label(j.area)+' '+j.title).toLowerCase().includes(key));
   return items.length?'<h2>'+k+'</h2>'+items.map(j=>'<a class="order" href="#queue/'+j.id+'"><small class="'+(k==='Completed'?'mint':'gold')+'">'+(k==='Open'?'P'+j.rank+' · ':'')+esc(j.state)+'</small><b>'+esc(j.title)+'</b><span>'+time(j.at)+' &nbsp; →</span></a>').join(''):'';
  }).join('')||'<p>No matching orders.</p>';
 }
 if(id==='phase5')$('input[type=search]').value='p5-';
 $('select').onchange=$('input[type=search]').oninput=render; render();
}
function stock(){
 const assigned=D.bays.filter(b=>b.Bay), low=assigned.filter(b=>['Low','Empty'].includes(b.State));
 $('#content').innerHTML='<div class="wrap heading"><div class="eyebrow">Grafana · Warehouses</div><h1>Hamburg inventory</h1><p>'+assigned.length+' assigned materials at HM-1. '+low.length+' bays below target or empty. Outside stock can include production buffers reserved for other lines.</p></div>'+warehouseTour(assigned,low)+'<div class="wrap split" id="inventory"><div><div class="tools"><input type="search" placeholder="Find a material" aria-label="Find a material"><select aria-label="Stock level"><option>All materials</option><option>Low or empty</option><option>No bay</option><option>At target</option></select></div><div id="bays"></div></div><aside><div class="box"><div class="eyebrow">Physical storage</div><h3>'+D.stores.reduce((s,v)=>s+v.Bins,0)+' <em>containers</em></h3><a class="more" href="map.html?view=warehouse">See the warehouse in 3D ↗</a>'+D.stores.map(s=>'<div class="pair"><b>'+esc(s.Location)+'</b><span>'+s.Used+'% used</span></div>'+bar(s.Used,100)+'<em>'+s.Bins+' bins · '+s.Empty+' empty · '+s.Full+' full</em>').join('')+'</div></aside></div>';
 function render(){
  const f=$('select').value,q=$('input[type=search]').value.toLowerCase();
  const rows=D.bays.filter(b=>b.Material.toLowerCase().includes(q)&&(f==='All materials'||f===b.State||(f==='Low or empty'&&low.includes(b)))).sort((a,b)=>Number(!!b.Bay)-Number(!!a.Bay));
  $('#bays').innerHTML='<div class="bay"><small>Material</small><small>Bay</small><small>Stock / goal</small><small>Outside</small></div>'+rows.map(b=>'<a class="bay" href="map.html?stored='+encodeURIComponent(b.Material)+'"><span>'+esc(b.Material)+' ↗</span><span>'+esc(b.Bay||'—')+'</span><span class="'+(low.includes(b)?'gold':b.Bay?'mint':'')+'">'+(b.Bay?fmt(b['In bay'])+' / '+fmt(b.Target):'No bay')+'</span><span>'+fmt(b.Outside)+'</span></a>').join('');
 }
 $('select').onchange=$('input[type=search]').oninput=render;render();
 showWarehouse();
 document.querySelectorAll('[data-bay]').forEach(b=>b.onclick=()=>{
   $('select').selectedIndex=0;$('input[type=search]').value=b.dataset.bay;render();$('#inventory').scrollIntoView();
 });
}

let stopTimeline;
function route(){
 stopTimeline?.();
 stopTimeline=null;
 document.querySelectorAll('dialog[open]').forEach(d=>d.close());
 const [view,id,report]=location.hash.slice(1).split('/');
 const page=['queue','operations','stock','how','saves','timeline'].includes(view)?view:'news';
 document.querySelectorAll('nav a').forEach(a=>{
  const current=a.hash==='#'+(page==='timeline'?'saves':page);
  a.classList.toggle('selected',current);
  if(current)a.setAttribute('aria-current','page');else a.removeAttribute('aria-current');
 });
 if(page==='timeline'&&checkpoints.length){
  window.scrollTo(0,0);
  stopTimeline=timeline(id);
  return;
 }
 if(page==='queue')queue(id);else if(page==='operations')operations(id);else if(page==='stock')stock();else if(page==='how')how();else if(page==='saves'||page==='timeline')archive();else news(id);
 const chapter=page==='saves'&&checkpoints.find(s=>s.id===id);
 const title=chapter?.title||(page==='operations'&&id&&$('#op-feature h2')?.textContent?
  $('#op-feature h2').textContent+' · Operations':$('#content h1')?.textContent)||'The AI Foreman';
 document.title=title+' · Satisfactory Factory Dispatch';
 if((page==='saves'||page==='how')&&id&&document.getElementById('chapter-'+id))document.getElementById('chapter-'+id).scrollIntoView();
 else if(page==='news'&&id&&($('select').value||id==='milestones'))$('#updates').scrollIntoView();
 else if(page==='queue'&&report&&document.getElementById('report-'+report))document.getElementById('report-'+report).scrollIntoView();
 else window.scrollTo(0,0);
}
const photo=$('#photo');
const large=photo.querySelector('img'),closePhoto=photo.querySelector('button');
photo.setAttribute('aria-label','Image viewer');
photo.insertAdjacentHTML('beforeend',arrow('previous','M15 5l-7 7 7 7')+arrow('next','M9 5l7 7-7 7'));
const previous=photo.querySelector('.slide-previous'),next=photo.querySelector('.slide-next');
const description=photo.querySelector('small');
description.setAttribute('role','status');
description.setAttribute('aria-atomic','true');
let viewing,startTouch;
function showSlide(index){
 const n=viewing.items.length;
 viewing.index=(index+n)%n;
 const item=viewing.items[viewing.index];
 viewing.select?.(viewing.index);
 large.alt=item.alt;
 large.src=item.src;
 previous.hidden=next.hidden=n===1;
 description.textContent=(n===1?'':(viewing.index+1)+' / '+n+'  ·  ')+item.alt;
}
document.addEventListener('click',e=>{
 const cad=e.target.closest('.cad-open');
 const b=cad?cad.closest('article').querySelector('.picture'):e.target.closest('[data-image]');
 if(!b)return;
 const gallery=galleries.get(b);
 if(gallery)viewing={...gallery,index:gallery.index()};
 else {
  const group=b.closest('.gallery,.archive,.guide,.op-cover');
  const buttons=group?[...group.querySelectorAll('[data-image]')]:[b];
  viewing={items:buttons.map(el=>({src:el.dataset.image,alt:el.querySelector('img').alt})),index:buttons.indexOf(b)};
 }
 showSlide(cad?viewing.items.findIndex(item=>item.cad):viewing.index);
 photo.showModal();
});
previous.onclick=()=>showSlide(viewing.index-1);
next.onclick=()=>showSlide(viewing.index+1);
closePhoto.onclick=()=>photo.close();
photo.onclick=e=>{if(e.target===photo)photo.close()};
// A fling can swallow the next synthesized mouse click on mobile browsers.
// Commit a single stationary tap on release and cancel its synthetic click.
for(const control of [closePhoto,previous,next]){
 let down;
 control.addEventListener('touchstart',e=>{down=e.touches.length===1?e.touches[0]:null},{passive:true});
 control.addEventListener('touchcancel',()=>{down=null});
 control.addEventListener('touchend',e=>{
  const t=e.changedTouches[0],first=down;
  down=null;
  if(!first||first.identifier!==t.identifier||!e.cancelable)return;
  e.preventDefault();
  if(Math.hypot(t.clientX-first.clientX,t.clientY-first.clientY)<12&&
     control.contains(document.elementFromPoint(t.clientX,t.clientY)))control.click();
 },{passive:false});
}
photo.onclose=()=>{viewing=startTouch=null;large.removeAttribute('src')};
photo.onkeydown=e=>{
 if(e.altKey||e.ctrlKey||e.metaKey)return;
 const moves={ArrowLeft:viewing.index-1,ArrowRight:viewing.index+1,Home:0,End:viewing.items.length-1};
 if(Object.hasOwn(moves,e.key)){e.preventDefault();showSlide(moves[e.key])}
};
large.onpointerdown=e=>{startTouch=e.isPrimary&&e.pointerType!=='mouse'?e:null};
large.onpointercancel=()=>{startTouch=null};
large.onpointerup=e=>{
 if(startTouch?.pointerId!==e.pointerId)return;
 const dx=e.clientX-startTouch.clientX,dy=e.clientY-startTouch.clientY;
 startTouch=null;
 if(Math.abs(dx)>Math.max(36,Math.abs(dy)*1.5))showSlide(viewing.index+(dx<0?1:-1));
};
$('#time').textContent=(D.paused?'Paused snapshot':'Snapshot')+' · '+time(D.at);
window.onhashchange=route;route();
