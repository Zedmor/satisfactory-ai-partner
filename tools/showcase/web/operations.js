'use strict';

function operations(id){
 const lines=D.lines, goals=D.elevator;
 const orders=orderNames;
 const names=phase5?['Pasta','Sculptors','Servers','Drives']:['Directors','Magnets','Rockets','Pasta'];
 const targets=orders.map(item=>goals.find(g=>g.item===item));
 const byItem=item=>lines.filter(l=>l.item===item);
 const remaining=g=>Math.max(0,g.goal-g.delivered);
 const finished=goals.filter(g=>!remaining(g)).length;
 const waiting=lines.filter(l=>l.blocked.Input);
 const metric=n=>Number.isFinite(n)?fmt(n):'—';
 const signed=n=>n>0?'+'+fmt(n):fmt(n);
 const events=new Map();
 for(const s of D.saves||[]){
  if(Number.isFinite(s.at)&&Array.isArray(s.paid))events.set(s.at,s);
 }
 const saves=[...events.values()].sort((a,b)=>a.at-b.at);
 const historical=D.launch&&!phase5;
 const ledger=phase5?[{at:D.launch.at,title:'Phase 5 opened',paid:[0,0,0,0]},...saves.filter(s=>s.phase===5&&s.at>D.launch.at)]:saves;
 const today=historical?saves.find(s=>s.id===D.launch.before):{at:D.at,title:'Factory snapshot',paid:targets.map(g=>g?.delivered)};
 const archiveReadings=historical?saves.filter(s=>s.at<=today.at):[...ledger.filter(s=>s.at!==D.at),today].sort((a,b)=>a.at-b.at);
 const overview=goals.slice().sort((a,b)=>a.delivered/a.goal-b.delivered/b.goal)[0];
 let zoom=!historical&&recent.length>1;
 let goal=targets[orderKeys.indexOf(id)]||overview,mode=saves.length||zoom?'Delivered':'Output',position=null;
 const status=l=>Object.entries(l.blocked).map(([k,n])=>esc(k)+' '+fmt(n)).join(' · ');
 const lineButton=(item,text)=>`<button class="op-link" data-product="${esc(item)}">${esc(text)} →</button>`;
 const clock=t=>new Date(t*1000).toLocaleTimeString('en-US',{hour:'numeric',minute:'2-digit'});
 const date=t=>new Date(t*1000).toLocaleDateString('en-US',{month:'short',day:'numeric'});
 const site=l=>({O2:'oil',G3:'power',G4:'oil'}[l.site]||l.site.toLowerCase());
 const art=(area,key)=>{
  const bank=D.media?.[area]||{};
  const name=key&&bank[key]?key:Object.keys(D.sites.photos?.[area]||{}).find(k=>bank[k]);
  return name?image(bank[name],label(area)+' · '+(D.sites.photos?.[area]?.[name]||name.replaceAll('-',' '))):'';
 };
 const controls=label=>`<div class="op-step"><button aria-label="Previous ${label}">←</button><button aria-label="Next ${label}">→</button></div>`;
 const stages=[...new Set(lines.map(l=>l.stage))].sort();
 $('#content').innerHTML=`<div class="wrap ops">
  <div class="op-head"><div><div class="eyebrow">Factory Dispatch &nbsp; / &nbsp; Phase 0${phase5?5:4}</div><h1>Operations</h1></div>
   <div><small>${D.paused?'Paused':'Snapshot'} · ${time(D.at)}</small><button class="op-link" id="op-browse">Browse ${lines.length} production lines ↓</button></div></div>
  ${launchStatus(true)}
  <div class="op-cover">
   <div id="op-feature" aria-live="polite"></div>
   <section class="op-orders"><div class="op-row"><h2>Space Elevator</h2><small>${finished} / ${goals.length} filled</small></div>
   ${goals.map((g,i)=>`<button data-order="${i}" class="${remaining(g)?'':'success'}"><span class="op-row"><b>${esc(g.item)}</b><span>${remaining(g)?'':'✓ '}${fmt(g.delivered)} / ${fmt(g.goal)}</span></span>${bar(g.delivered,g.goal)}</button>`).join('')}</section>
  </div>
  <section class="op-history op-paper"><div class="op-row"><h2 id="op-chart-title"></h2><div class="op-modes" role="group" aria-label="Trend metric"></div></div>
   <div id="op-window" hidden><div role="group" aria-label="Delivery timespan"><button>${historical?'Final 6 hours':'Last 6 hours'}</button><button>All saves</button></div><span></span></div>
   <div class="op-timeline"><div><div id="op-history-plot"></div><div id="op-legend"></div></div>
    <div class="op-note"><div class="op-row"><small id="op-when"></small>${controls('reading')}</div><div id="op-reading"></div></div>
   </div>
  </section>
  <section class="op-section" id="op-chain"></section>
  <div class="op-systems op-section">
   <section class="op-paper" id="op-power"><div class="op-row"><div class="eyebrow">Electricity · Previous hour</div>${controls('power sample')}</div>
    <h2>Grid reserve</h2><div id="op-power-note"></div><div id="op-power-plot"></div><p id="op-low"></p></section>
   <section class="op-paper" id="op-limits"></section>
  </div>
  <section class="op-section" id="op-directory"><div class="eyebrow">Production directory</div><h2>Inside the lines</h2>
   <div class="tools"><input type="search" placeholder="Find product or site" aria-label="Find a product or site">
   <select aria-label="Production stage"><option value="">All stages</option>${stages.map(s=>`<option>${esc(s)}</option>`).join('')}</select>
   <button id="gaps" aria-pressed="false">Input shortages</button><span id="op-count" role="status"></span></div>
   <div id="lines"></div><button id="op-more">Show more lines ↓</button>
  </section>
 </div>`;

 // Position points by elapsed time. Line telemetry has ordered samples only.
 function plot(root,points,{title,ceiling,axis,describe,read,step=false,gap=Infinity,start,focus=0,percent=false}){
  const [prev,next]=root.closest('.op-paper').querySelectorAll('.op-step button');
  const last=points.length-1;
  prev.disabled=next.disabled=true;
  if(last<0){root.innerHTML='<p>No readings in this window.</p>';return}
  const from=points[0].x,span=points[last].x-from;
  const x=p=>span?(p.x-from)/span:0.5;
  const top=Math.max(ceiling||0,...points.flatMap(p=>p.values))||1;
  const y=v=>180*(1-v/top);
  const seriesOrder=points[0].values.map((_,i)=>i).filter(i=>i!==focus).concat(focus);
  const paths=seriesOrder.map(series=>{
   let d='';
   points.forEach((p,i)=>{
    const X=800*x(p),Y=y(p.values[series]);
    if(!i||p.x-points[i-1].x>gap)d+='M'+X+' '+Y;
    else d+=step?'H'+X+'V'+Y:'L'+X+' '+Y;
   });
   return `<path d="${d}" class="op-series-${series}${series===focus?' op-front':''}" vector-effect="non-scaling-stroke"/>`;
  }).join('');
  const ticks=span?[0,.5,1]:[.5];
  root.innerHTML=`<div class="op-plot${percent?' op-compare':''}" data-focus="${focus}">
   <div class="op-scale"><span>${fmt(top)}${percent?'%':''}</span><span>${fmt(top/2)}${percent?'%':''}</span><span>0</span></div>
   <div class="op-scrub" tabindex="0" role="slider" aria-label="${esc(title)}" aria-valuemin="1" aria-valuemax="${last+1}">
    <svg aria-hidden="true" viewBox="0 0 800 180" preserveAspectRatio="none">${paths}</svg>
    ${step?points.map(p=>`<i style="left:${x(p)*100}%;top:${y(p.values[focus])/1.8}%"></i>`).join(''):''}
    <div class="op-guide">${points[0].values.map(()=>'<i></i>').join('')}</div>
   </div>
   <div class="op-axis">${ticks.map(v=>`<span>${esc(axis(from+span*v))}</span>`).join('')}</div></div>`;
  const slider=root.querySelector('.op-scrub'),guide=root.querySelector('.op-guide');
  let index;
  function move(i){
   i=Math.max(0,Math.min(last,i));
   if(i===index)return;
   index=i;
   const p=points[i];
   prev.disabled=i===0;next.disabled=i===last;
   slider.setAttribute('aria-valuenow',i+1);
   slider.setAttribute('aria-valuetext',describe(p,i));
   guide.style.left=100*x(p)+'%';
   p.values.forEach((v,k)=>guide.children[k].style.top=y(v)/1.8+'%');
   read(p,i);
  }
  function seek(e){
   const rect=slider.getBoundingClientRect(),v=(e.clientX-rect.left)/rect.width;
   move(points.reduce((best,p,i)=>Math.abs(x(p)-v)<Math.abs(x(points[best])-v)?i:best,0));
  }
  slider.onpointerdown=e=>{slider.setPointerCapture(e.pointerId);seek(e)};
  slider.onpointermove=e=>{if(e.pointerType==='mouse'||slider.hasPointerCapture(e.pointerId))seek(e)};
  slider.onkeydown=e=>{
   const keys={ArrowLeft:index-1,ArrowDown:index-1,ArrowRight:index+1,ArrowUp:index+1,Home:0,End:last};
   if(Object.hasOwn(keys,e.key)){e.preventDefault();move(keys[e.key])}
  };
  prev.onclick=()=>move(index-1);
  next.onclick=()=>move(index+1);
  move(start??last);
 }

 function timeline(line){
  const readings=zoom?recent:archiveReadings;
  const col=orders.indexOf(goal.item);
  const compare=col>=0&&targets.every(g=>g?.goal>0)&&readings.every(s=>orders.every((_,i)=>Number.isFinite(s.paid[i])));
  const metrics={
   Delivered:readings.map(s=>({x:s.at,values:compare?targets.map((g,i)=>100*s.paid[i]/g.goal):[s.paid[col]],s})),
   Output:(line?.trend||[]).map((v,i)=>({x:i+1,values:[v]})),
   Machines:saves.map(s=>({x:s.at,values:[s.machines],s})),
   Bins:saves.map(s=>({x:s.at,values:[s.bins],s}))
  };
  for(const [k,v] of Object.entries(metrics))metrics[k]=v.filter(p=>Number.isFinite(p.values[0]));
  const available=Object.keys(metrics).filter(k=>metrics[k].length>1);
  if(!available.includes(mode)){mode=available[0]||Object.keys(metrics).find(k=>metrics[k].length);position=null}
  const buttons=$('.op-modes');
  buttons.hidden=available.length<=1;
  buttons.innerHTML=available.map(k=>`<button aria-pressed="${mode===k}">${k}</button>`).join('');
  buttons.querySelectorAll('button').forEach(b=>b.onclick=()=>{
   mode=b.textContent;position=null;timeline(line);
   buttons.querySelector('[aria-pressed=true]').focus({preventScroll:true});
  });
  const output=mode==='Output',paid=mode==='Delivered',points=metrics[mode]||[];
  const panel=$('#op-window');
  panel.hidden=!paid||recent.length<2;
  const short=paid&&zoom;
  const gap=short?390:Infinity;
  const gaps=points.some((p,i)=>i&&p.x-points[i-1].x>gap);
  panel.querySelector('span').textContent=short?'5-minute readings'+(gaps?' · Gaps mark missing readings':''):historical?'Saved checkpoints through the final delivery':phase5?'Phase 5 launch, saved worlds and the latest snapshot':'Saved checkpoints and the latest snapshot';
  panel.querySelectorAll('button').forEach((b,i)=>{
   b.disabled=i===1&&!saves.length;
   b.setAttribute('aria-pressed',zoom===(i===0));
   b.onclick=()=>{zoom=i===0;position=null;timeline(line)};
  });
  const multiple=paid&&compare;
  const snapshotIndex=points.findIndex(p=>p.s===today);
  if(position===null&&snapshotIndex>=0)position=snapshotIndex;
  const topic=output?goal.item+' · 30 min':paid?'Elevator deliveries':mode+' at saved checkpoints';
  const legend=$('#op-legend');
  legend.innerHTML=multiple?names.map((name,i)=>`<button data-order="${goals.indexOf(targets[i])}" aria-pressed="${i===col}" aria-label="${esc(orders[i])}"><i></i>${name} <b></b></button>`).join(''):'';
  const valueAt=p=>paid?p.s.paid[col]:p.values[0];
  $('#op-chart-title').textContent=mode?topic:'Checkpoint history';
  $('#op-reading').textContent=$('#op-when').textContent='';
  const unit=output?line.unit:paid?' delivered':' '+(mode||'').toLowerCase();
  const stamp=p=>output?'Sample '+p.x+' of '+line.trend.length:time(p.x);
  const days=points.length>1&&points.at(-1).x-points[0].x>86400;
  plot($('#op-history-plot'),points,{
   title:topic,step:!output,gap,start:position,focus:multiple?col:0,percent:multiple,
   ceiling:output?line.capacity:multiple?100:paid?goal.goal:0,
   axis:output?v=>'#'+Math.round(v):days?date:clock,
   describe:p=>stamp(p)+', '+(paid?goal.item+' ':'')+fmt(valueAt(p))+unit,
   read:(p,i)=>{
    position=i;
    const value=valueAt(p),first=points[0],previous=points[i-1];
    if(multiple)legend.querySelectorAll('b').forEach((b,k)=>{
     b.textContent=Math.floor(p.values[k])+'%';
     b.parentElement.setAttribute('aria-label',orders[k]+', '+b.textContent);
    });
    $('#op-when').textContent=stamp(p);
    let note='';
    if(output)note='30 min average '+metric(line.mean)+line.unit+' · Capacity '+metric(line.capacity)+line.unit;
    else{
     const delta=previous?value-valueAt(previous):0;
     if(short){
      const base=points.find(q=>Math.abs(p.x-q.x-3600)<=90);
      const change=base?value-valueAt(base):value-valueAt(first);
      note=i===0?'First reading in this window.':(change?signed(change):'No deliveries')+
       (base?' in the preceding hour.':' since '+clock(first.x)+'.');
     }else{
      note=previous?signed(delta)+' since '+time(previous.x)+'.':'First available checkpoint.';
      if(i>1&&valueAt(previous)!==valueAt(first))note+=' '+signed(value-valueAt(first))+' since '+date(first.x)+'.';
     }
    }
    const title=p.s?.title||(p.s?.id?'Open checkpoint':short?fmt(Math.max(0,goal.goal-value))+' still needed':'');
    $('#op-reading').innerHTML=(paid?`<h3>${esc(goal.item)}</h3>`:'')+`<strong>${fmt(value)}<em>${esc(unit)}</em></strong><p>${esc(note)}</p>`+
     (p.s?.id?`<a href="#saves/${encodeURIComponent(p.s.id)}">${esc(title)} →</a>`:title?`<small>${esc(title)}</small>`:'');
   }
  });
 }

 function selectOrder(g){
  goal=g;if(mode==='Output')position=null;
  document.querySelectorAll('[data-order]').forEach((b,i)=>b.setAttribute('aria-pressed',goals[i]===g));
  const line=byItem(g.item)[0];
  const orderJob=phase5?job('p5-'+orderKeys[orders.indexOf(g.item)]):null;
  const area=line?site(line):orderJob?.area||'factory';
  const key=({'Assembly Director System':'exterior','Magnetic Field Generator':'magnet-line',
   'Thermal Propulsion Rocket':'T2-exterior','Nuclear Pasta':'C8-ring'})[g.item];
  const left=remaining(g),start=ledger.find(s=>s.at<D.at&&Number.isFinite(s.paid[orders.indexOf(g.item)]));
  const gain=start?g.delivered-start.paid[orders.indexOf(g.item)]:0;
  const progress=left?fmt(left)+' still needed.':'Order filled.';
  const movement=start&&gain>=0?`${fmt(gain)} delivered since ${date(start.at)}. `:'';
  $('#op-feature').innerHTML=`${art(area,key)}
   <div class="op-copy"><div class="eyebrow">${esc(label(area))}</div><h2>${esc(g.item)}</h2>
    <p>${movement}${progress}</p>${line?`<div class="op-byline"><b>${fmt(line.actual)}${esc(line.unit)}</b> current output · ${fmt(line.capacity)}${esc(line.unit)} capacity</div>`:''}</div>`;
  timeline(line);
  const inputs=Object.entries(line?.inputs||{});
  const chain=$('#op-chain');
  if(!line&&orderJob){
   chain.hidden=false;
   chain.innerHTML=`<div class="eyebrow">Production planning</div><h2>${esc(g.item)}</h2>
    <p>No production line for this item appeared in the snapshot. The photograph shows the existing supply district.</p>
    <div class="trail"><a href="#queue/${orderJob.id}">Delivery plan →</a>${orderJob.deps.map(k=>`<a href="#queue/${k}">${esc(job(k).title)} →</a>`).join('')}</div>`;
   return;
  }
  if(!inputs.length){chain.hidden=true;return}
  chain.hidden=false;
  const waitingHere=line.blocked.Input;
  const recipe=line.units===1&&line.capacity>0&&inputs.every(([,v])=>v[1]>0)
   ?new Intl.ListFormat('en-US').format(inputs.map(([item,v])=>fmt(v[1]/line.capacity)+' '+item)):'';
  const text=!left?'This order is complete. The figures below show how the line is running now.':
   waitingHere?`${fmt(waitingHere)} of ${fmt(line.units)} units waiting for inputs. The snapshot does not identify the missing ingredient.`:
   line.blocked.Full?'The output buffer is full. Check the route from the line to the Elevator.':
   line.actual>=line.capacity&&line.capacity>0?'The line is at capacity.':
   `The line is producing ${fmt(line.actual)}${line.unit} against a capacity of ${fmt(line.capacity)}${line.unit}.`;
  chain.innerHTML=`<div class="eyebrow">Supply chain &nbsp; / &nbsp; ${esc(line.site)}</div>
   <h2>What feeds ${esc(g.item)}?</h2><p>${esc(text)}${recipe?' Each unit requires '+esc(recipe)+'.':''}</p>
   <div class="op-inputs">${inputs.map(([item,[used,max]])=>{
    const suppliers=byItem(item);
    const made=suppliers.reduce((n,l)=>n+l.actual,0);
    const photo=suppliers.map(l=>art(site(l),item==='Copper Powder'?'C6-powder':null)).find(Boolean)||'';
    const stops=suppliers.filter(l=>l.active<l.units&&status(l)).map(l=>esc(l.site)+' · '+status(l));
    const unit=suppliers[0]?.unit||'/min';
    const sites=suppliers.map(l=>l.site).join(' · ');
    return `<div class="op-part">${photo}<div><small>${esc(sites||'Recipe input')}</small>
     <h3>${esc(item)}</h3><div class="op-use">${metric(used)}${esc(unit)} <em>consumed</em></div>
     <p>${suppliers.length?'Output '+fmt(made)+esc(unit):'No output reading'} · Max use ${metric(max)}${esc(unit)}</p>
     ${stops.length?`<p class="op-stop">${stops.join(' · ')}</p>`:''}
     ${suppliers.length?lineButton(item,'Inspect supply'):''}</div></div>`;
   }).join('')}</div>
   <div class="op-row"><p>Output covers all sites. Stock and other lines can account for differences in use.</p>${lineButton(g.item,'Inspect '+g.item)}</div>`;
 }

 function power(){
  const cap=new Map(D.power?.power_capacity||[]);
  const rows=(D.power?.power_consumed||[]).filter(([t,v])=>Number.isFinite(cap.get(t))&&Number.isFinite(v))
   .map(([x,v])=>({x,values:[v,cap.get(x)],reserve:cap.get(x)-v}));
  const describe=p=>`${time(p.x)}, ${fmt(p.values[0])} MW drawn, ${fmt(p.values[1])} MW capacity, ${fmt(p.reserve)} MW spare`;
  plot($('#op-power-plot'),rows,{title:'Power across grids',axis:clock,gap:75,describe,
   read:p=>{
    $('#op-power-note').innerHTML=`<div class="op-row"><strong>${fmt(p.reserve)} <em>MW spare</em></strong><small>${clock(p.x)}</small></div>
     <div class="op-key"><span class="gold">Draw ${fmt(p.values[0])} MW</span><span class="mint">Capacity ${fmt(p.values[1])} MW</span></div>`;
   }
  });
  if(rows.length){
   const low=rows.reduce((a,b)=>a.reserve<b.reserve?a:b);
   $('#op-low').textContent=`Lowest combined reserve was ${fmt(low.reserve)} MW at ${clock(low.x)}. Individual grids can run short.`;
  }
 }

 function limits(){
  const count=k=>lines.reduce((n,l)=>n+(l.blocked[k]||0),0);
  const trouble=['Tripped','No power','Input','Full'].map(k=>{
   const worst=lines.filter(l=>l.blocked[k]).sort((a,b)=>b.blocked[k]-a.blocked[k])[0];
   if(!worst)return '';
   const reason={Input:'Waiting for inputs',Full:'Output full',Tripped:'Tripped circuit','No power':'No power'}[k];
   return `<div class="op-cause"><div class="op-row"><h3>${reason}</h3><b>${fmt(count(k))} units</b></div>
    ${lineButton(worst.item,worst.site+' · '+worst.item+' ('+worst.blocked[k]+')')}</div>`;
  }).filter(Boolean);
  $('#op-limits').innerHTML=`<div class="eyebrow">Across ${lines.length} lines</div><h2>Where production stops</h2>
   <strong>${fmt(active)} <em>of ${fmt(units)} units active</em></strong>${bar(active,units)}
   <p>${waiting.length?`Input shortages affect ${waiting.length} lines.`:'No lines report an input shortage.'} ${trouble.length?'The largest affected group for each cause is shown below.':''}</p>
   ${trouble.join('')}`;
 }

 const search=$('#op-directory input'),stage=$('#op-directory select'),gaps=$('#gaps');
 let limit=12;
 function detail(l){
  const inputs=Object.entries(l.inputs);
  return `<details class="box"><summary>
   <small>${esc(l.site)} · ${l.active} of ${l.units} active</small><h3>${esc(l.item)}</h3>
   <div class="value">${fmt(l.actual)} <em>/ ${fmt(l.capacity)} ${esc(l.unit)}</em></div>${spark(l.trend||[])}
   <div class="meta">Avg ${metric(l.mean)} ${esc(l.unit)} <span class="gold">${status(l)}</span></div></summary>
   ${inputs.length?'<p>Inputs · consumption / capacity</p>'+inputs.map(([k,v])=>
    `<button class="pair" data-input="${esc(k)}"><span>${esc(k)}</span><b>${metric(v[0])} / ${metric(v[1])}</b></button>`).join(''):'<p>No recorded inputs</p>'}
   <p>On hand · ${metric(l.storage)}</p></details>`;
 }
 function directory(reset=true){
  if(reset)limit=12;
  const term=search.value.toLowerCase().trim();
  const list=lines.filter(l=>(!stage.value||stage.value===l.stage)&&(l.item+' '+l.site).toLowerCase().includes(term)&&
   (!gaps.classList.contains('on')||l.blocked.Input));
  const groups=['Space Elevator',...stages.filter(s=>s!=='Space Elevator')];
  let left=limit;
  const expanded=reset?[]:[...document.querySelectorAll('#lines details')].map(d=>d.open);
  $('#lines').innerHTML=groups.map(k=>{
   const part=list.filter(l=>l.stage===k).slice(0,left);
   left-=part.length;
   return part.length?`<h3 class="op-stage">${esc(k)}</h3><div class="cards">${part.map(detail).join('')}</div>`:'';
  }).join('')||'<p>No matching lines. Try another product, site or stage.</p>';
  if(!reset){
   const cards=document.querySelectorAll('#lines details');
   expanded.forEach((open,i)=>cards[i].open=open);
   cards[expanded.length]?.querySelector('summary').focus();
  }
  $('#op-count').textContent=Math.min(limit,list.length)+' of '+list.length+' lines · 30 min trends';
  $('#op-more').hidden=limit>=list.length;
 }
 function lookup(item){
  search.value=item;stage.value='';
  gaps.classList.remove('on');gaps.setAttribute('aria-pressed','false');
  directory();
  search.focus({preventScroll:true});
  $('#op-directory').scrollIntoView();
 }
 $('.ops').onclick=e=>{
  const button=e.target.closest('button');
  if(!button)return;
  if(button.dataset.order){
   const inLegend=button.closest('#op-legend');
   selectOrder(goals[button.dataset.order]);
   const key=orderKeys[orders.indexOf(goal.item)];
   if(key){
    history.replaceState(null,'','#operations/'+key);
    document.title=goal.item+' · Operations · Satisfactory Factory Dispatch';
   }
   if(inLegend)inLegend.querySelector('[aria-pressed=true]').focus({preventScroll:true});
  }
  if(button.dataset.product||button.dataset.input)lookup(button.dataset.product||button.dataset.input);
 };
 $('#op-browse').onclick=()=>lookup('');
 stage.onchange=search.oninput=()=>directory();
 gaps.onclick=()=>{gaps.setAttribute('aria-pressed',gaps.classList.toggle('on'));directory()};
 $('#op-more').onclick=()=>{limit+=12;directory(false)};
 if(goal)selectOrder(goal);else $('.op-history').hidden=true;
 limits();power();directory();
}
