'use strict';

// One step per reviewed world. The photograph may come from a later visit.
function timeline(id){
 const rows=checkpoints.slice().reverse(),last=rows.length-1;
 const number=i=>String(i+1).padStart(2,'0');
 const peak=Math.max(...rows.map(r=>r.machines),1);
 const root=$('#content');
 root.innerHTML=`<section class="wrap replay">
  <div class="replay-head"><div><div class="eyebrow">Factory history &nbsp; / &nbsp; ${rows.length} saved worlds</div>
   <h1>The road to Phase 4</h1></div>
   <select aria-label="Jump to milestone">${rows.map((r,i)=>`<option value="${i}">${number(i)} · ${esc(r.title)}</option>`).join('')}</select>
  </div>
  <div class="replay-controls">
   <button type="button" aria-label="Previous milestone">←</button>
   <div class="replay-chart" style="--step:${100/rows.length}%"><div aria-hidden="true">${rows.map(s=>`<i style="height:${100*s.machines/peak}%"></i>`).join('')}</div>
    <span aria-hidden="true" hidden></span>
    <input type="range" min="0" max="${last}" step="1" aria-label="Browse saved worlds">
   </div>
   <button type="button" aria-label="Next milestone">→</button>
  </div>
  <div class="replay-axis"><span>Handover</span><span>Production machines by milestone</span><span>Latest</span></div>
  <div class="replay-stage">
   <div class="replay-photo"></div>
   <section class="replay-story" aria-live="polite" aria-atomic="true"></section>
  </div>
  <div class="replay-rates"></div>
  <div class="trail"><a href="#saves">Browse all saves →</a><a href="#how">How the agent builds →</a><a href="#operations">Current production →</a></div>
 </section>`;
 const input=root.querySelector('input'),jump=root.querySelector('select');
 const [prev,next]=root.querySelectorAll('.replay-controls button');
 const bars=root.querySelectorAll('.replay-chart i');
 const hint=root.querySelector('.replay-chart span');
 input.onpointermove=e=>{
  if(e.pointerType!=='mouse')return;
  const rect=input.getBoundingClientRect();
  const i=Math.max(0,Math.min(last,Math.floor(rows.length*(e.clientX-rect.left)/rect.width)));
  hint.textContent=number(i)+' · '+rows[i].title+' · '+rows[i].machines+' machines';
  hint.hidden=false;
  const w=hint.offsetWidth;
  hint.style.left=Math.max(0,Math.min(rect.width-w,e.clientX-rect.left-w/2))+'px';
 };
 input.onpointerleave=input.onblur=()=>{hint.hidden=true};
 let current;
 function show(index){
  if(index===current||index<0||index>last)return;
  current=index;
  const s=rows[index],prior=rows[index-1];
  const label=number(index)+' / '+rows.length;
  document.title=s.title+' · Factory timeline';
  history.replaceState(null,'','#timeline/'+s.id);
  jump.value=input.value=index;
  input.setAttribute('aria-valuetext',label+' · '+s.title+' · '+s.machines+' production machines');
  prev.disabled=!index;
  next.disabled=index===last;
  bars.forEach((bar,i)=>bar.className=i===index?'now':i<index?'past':'');
  const delta=key=>{
   const v=prior?s[key]-prior[key]:0;
   return v?`<em>${v>0?'+':''}${fmt(v)}</em>`:'';
  };
  const photo=root.querySelector('.replay-photo');
  photo.innerHTML='<div class="carousel"></div>';
  const card={id:s.id,title:s.title,j:s,source:'Saves'};
  carousel(photo.firstChild,card);
  if(card.images.length===1)photo.insertAdjacentHTML('beforeend','<p>'+esc(s.photo)+'</p>');
  root.querySelector('.replay-story').innerHTML=`
   <div class="eyebrow">${label} &nbsp; · &nbsp; ${stamp(s)}</div>
   <h2>${esc(s.title)}</h2>
   <div class="replay-numbers">
    <div><b>${fmt(s.machines)}</b>${delta('machines')}<span>Machines</span></div>
    <div><b>${fmt(s.bins)}</b>${delta('bins')}<span>Containers</span></div>
    <div><b>${clockHours(s)}</b><span>Play time</span></div>
   </div>
   <p>${esc(s.text)}</p>
   <div class="actions"><a class="primary" href="#saves/${s.id}">Save &amp; mod list →</a>${s.job?`<a href="#queue/${s.job}">Work order →</a>`:''}</div>`;
  root.querySelector('.replay-rates').innerHTML=`
   <div><strong>Estimated output per hour</strong><p>Selected items at this checkpoint. Rates include parts used by other machines.</p></div>
   <div class="ledger">${s.output.map(([name,v])=>`<div><b>${fmt(v)}</b>${esc(name)}</div>`).join('')}</div>`;
 }
 input.oninput=jump.onchange=e=>show(Number(e.target.value));
 prev.onclick=()=>show(current-1);
 next.onclick=()=>show(current+1);
 show(Math.max(0,rows.findIndex(s=>s.id===id)));
}
