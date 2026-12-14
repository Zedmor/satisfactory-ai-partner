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
  <div class="replay-nav">
  <div class="replay-controls">
   <button type="button" aria-label="Previous milestone">←</button>
   <div class="replay-chart" style="--step:${100/rows.length}%"><div aria-hidden="true">${rows.map(s=>`<i style="height:${100*s.machines/peak}%"></i>`).join('')}</div>
    <span aria-hidden="true" hidden></span>
    <input type="range" min="0" max="${last}" step="1" aria-label="Browse saved worlds">
   </div>
   <button type="button" aria-label="Next milestone">→</button>
  </div>
  <div class="replay-axis"><span>Handover</span><span>Production machines by milestone</span><span>Latest</span></div>
  <div class="filmstrip" role="group" aria-label="Scroll through milestones">
   ${rows.map((s,i)=>`<button type="button" title="${esc(s.title)}" aria-label="${number(i)} · ${esc(s.title)}">
    <img draggable="false" loading="lazy" src="${esc(preview(s.cover))}" alt=""><span>${number(i)}</span></button>`).join('')}
  </div>
  </div>
  <div class="replay-list"></div>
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
 const rail=root.querySelector('.filmstrip'),frames=[...rail.children];
 const travel=()=>rail.scrollWidth-rail.clientWidth;
 const nav=root.querySelector('.replay-nav'),list=root.querySelector('.replay-list');
 const entries=rows.map((s,i)=>{
  const entry=document.createElement('section');
  entry.className='replay-entry';
  entry.id='milestone-'+s.id;
  entry.innerHTML='<div class="replay-stage"><div class="replay-photo"></div><div class="replay-story"></div></div><div class="replay-rates"></div>';
  list.append(entry);
  render(entry,s,i);
  return entry;
 });
 let current;
 function align(){
  if(last)rail.scrollLeft=current*travel()/last;
 }
 function show(index,source='control'){
  if(index<0||index>last||!rail.isConnected)return;
  if(source!=='page'&&(index!==0||source!=='initial')){
   const y=scrollY+entries[index].getBoundingClientRect().top-nav.offsetHeight;
   window.scrollTo({top:y,behavior:'instant'});
  }
  if(index===current)return;
  entries[current]?.removeAttribute('aria-current');
  current=index;
  entries[index].setAttribute('aria-current','step');
  const s=rows[index];
  const label=number(index)+' / '+rows.length;
  document.title=s.title+' · Factory timeline';
  history.replaceState(null,'','#timeline/'+s.id);
  jump.value=input.value=index;
  input.setAttribute('aria-valuetext',label+' · '+s.title+' · '+s.machines+' production machines');
  prev.disabled=!index;
  next.disabled=index===last;
  bars.forEach((bar,i)=>bar.className=i===index?'now':i<index?'past':'');
  frames.forEach((el,i)=>{
   el.setAttribute('aria-pressed',String(i===index));
   el.tabIndex=i===index?0:-1;
  });
  if(source!=='strip')align();
 }
 function render(entry,s,index){
  const prior=rows[index-1],label=number(index)+' / '+rows.length;
  const delta=key=>{
   const v=prior?s[key]-prior[key]:0;
   return v?`<em>${v>0?'+':''}${fmt(v)}</em>`:'';
  };
  const photo=entry.querySelector('.replay-photo');
  photo.innerHTML='<div class="carousel"></div>';
  const card={id:s.id,title:s.title,j:s,source:'Saves'};
  carousel(photo.firstChild,card);
  if(card.images.length===1)photo.insertAdjacentHTML('beforeend','<p>'+esc(s.photo)+'</p>');
  entry.querySelector('.replay-story').innerHTML=`
   <div class="eyebrow">${label} &nbsp; · &nbsp; ${stamp(s)}</div>
   <h2>${esc(s.title)}</h2>
   <div class="replay-numbers">
    <div><b>${fmt(s.machines)}</b>${delta('machines')}<span>Machines</span></div>
    <div><b>${fmt(s.bins)}</b>${delta('bins')}<span>Containers</span></div>
    <div><b>${clockHours(s)}</b><span>Play time</span></div>
   </div>
   <p>${esc(s.text)}</p>
   <div class="actions"><a class="primary" href="#saves/${s.id}">Save &amp; mod list →</a>${s.job?`<a href="#queue/${s.job}">Work order →</a>`:''}</div>`;
  entry.querySelector('.replay-rates').innerHTML=`
   <div><strong>Estimated output per hour</strong><p>Selected items at this checkpoint. Rates include parts used by other machines.</p></div>
   <div class="ledger">${s.output.map(([name,v])=>`<div><b>${fmt(v)}</b>${esc(name)}</div>`).join('')}</div>`;
 }
 input.oninput=jump.onchange=e=>show(Number(e.target.value));
 frames.forEach((el,i)=>el.onclick=()=>show(i));
 rail.onkeydown=e=>{
  if(e.altKey||e.ctrlKey||e.metaKey)return;
  const keys={ArrowLeft:current-1,ArrowRight:current+1,Home:0,End:last};
  if(!Object.hasOwn(keys,e.key))return;
  e.preventDefault();
  show(keys[e.key]);
  frames[current].focus({preventScroll:true});
 };
 rail.onscroll=()=>{
  if(!rail.isConnected||travel()<=0)return;
  const i=Math.round(last*rail.scrollLeft/travel());
  if(i!==current)show(i,'strip');
 };
 // Horizontal gestures scroll the native filmstrip. Ordinary mouse wheels
 // advance the timeline until either end, then let the page scroll.
 function wheel(e){
  if(e.ctrlKey||e.metaKey||e.altKey||!e.deltaY||Math.abs(e.deltaX)>Math.abs(e.deltaY))return;
  if((e.deltaY<0&&rail.scrollLeft<1)||(e.deltaY>0&&rail.scrollLeft>=travel()-1))return;
  e.preventDefault();
  hint.hidden=true;
  const pixels=e.deltaMode?Math.sign(e.deltaY)*travel()/last:e.deltaY;
  rail.scrollLeft+=pixels;
 }
 for(const el of [rail,input])el.addEventListener('wheel',wheel,{passive:false});
 prev.onclick=()=>show(current-1);
 next.onclick=()=>show(current+1);
 function track(){
  if(!rail.isConnected||document.querySelector('dialog[open]'))return;
  const top=nav.getBoundingClientRect().bottom;
  const line=top+Math.max(0,innerHeight-top)*.32;
  const i=entries.findLastIndex(el=>el.getBoundingClientRect().top<=line);
  if(i!==current&&i>=0)show(i,'page');
 }
 const resize=new ResizeObserver(()=>{
  list.style.setProperty('--pinned',nav.offsetHeight+'px');
  align();
 });
 list.style.setProperty('--pinned',nav.offsetHeight+'px');
 show(Math.max(0,rows.findIndex(s=>s.id===id)),'initial');
 resize.observe(nav);
 window.addEventListener('scroll',track,{passive:true});
 return ()=>{resize.disconnect();window.removeEventListener('scroll',track)};
}
