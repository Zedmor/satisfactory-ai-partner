'use strict';
const repo='https://github.com/Zedmor/satisfactory-ai-partner';
const code=path=>repo+'/blob/main/'+path;
const summary=()=>D.elevator.filter(r=>r.delivered>=r.goal).length;
const clockHours=s=>Math.floor(s.play/3600)+'h '+Math.floor(s.play%3600/60)+'m';
const stamp=s=>new Date(s.at*1000).toLocaleString('en-US',{dateStyle:'medium',timeStyle:'short'});
const field=(src,caption)=>`<figure>${image(src,caption)}<figcaption>${esc(caption)}</figcaption></figure>`;
function launchStatus(inset=false){
 const proof=D.launch;
 if(phase5){
  const work=D.jobs.filter(j=>j.id.startsWith('p5-'));
  const completed=work.filter(j=>j.state==='done').length;
  const next=open.find(j=>j.id.startsWith('p5-')&&j.deps.every(k=>job(k)?.state==='done'));
  const ready=summary()===4, sent=ready&&job('p5-elevator')?.state==='done';
  return `<section class="${inset?'':'wrap '}launch-status campaign">
   <div><div class="eyebrow">Space Elevator &nbsp; / &nbsp; ${time(D.at)}</div>
    <h2>Phase 5 ${sent?'complete':ready?'ready for launch':'in progress'}</h2>
    <p>${next?`Next work order · <a href="#queue/${next.id}">${esc(next.title.replace('Phase 5 · ',''))} →</a>`:sent?'Final shipment verified.':'Tracking the final four orders.'}</p></div>
   <div class="phase-jobs"><a href="#queue/phase5">${completed} of ${work.length} work orders complete →</a>
    ${bar(completed,work.length)}
    <div class="trail"><a href="#saves/${proof.after}">Phase 4 launch ↗</a><a href="#news/milestones">Milestones →</a></div></div>
   </section>`;
 }
 if(!proof&&summary()!==4)return '';
 return `<section class="${inset?'':'wrap '}launch-status"><div>
  <div class="eyebrow">Space Elevator &nbsp; / &nbsp; ${proof?'Verified in two saves':'All four orders filled'}</div>
  <h2>${proof?'Phase 4 complete':'Ready for launch'}</h2>
  <p>${proof?'The elevator accepted 1,350 parts. The next saved world shows Phase 5 as the new target.':'The elevator has all 1,350 parts. Launch confirmation is pending.'}</p></div>
  ${proof?`<div class="trail"><a href="#saves/${proof.before}">Before launch ↓</a><a href="#saves/${proof.after}">After launch ↓</a></div>`:''}
 </section>`;
}
function hero(){
 return `<section class="hero" style="--hero:url(${D.media.oil['Oil-field']})"><div class="wrap">
 <div class="eyebrow">Satisfactory &nbsp; / &nbsp; An experiment in autonomous play</div>
 <h1>The AI Foreman</h1>
 <p>A player handed over a working Satisfactory factory. ${phase5?'After launching Phase 4, the AI foreman is planning the final shipment. Follow the research, new rail links and factories behind each order.':D.launch?'The AI agent helped take it through Phase 4, from the first survey to the Space Elevator launch. Explore the buildings, freight routes and saves behind the result.':'To finish Phase 4, the AI agent has to design buildings, route materials and keep the power on. Follow the work from the first survey to the Space Elevator.'}</p>
 <div class="actions">${checkpoints.length?'<a class="primary" href="#timeline">Explore the timeline →</a>':''}<button class="watch-tour" aria-haspopup="dialog">▶ &nbsp; Watch the tour</button><a href="#how">How it’s done</a><a href="#how/run">Run it yourself</a></div>
 <a class="pin" href="map.html?plan=o2">+ &nbsp; O2 &nbsp; / &nbsp; North oil field ↗</a></div></section>`;
}
document.addEventListener('click',e=>{
 if(!e.target.closest('.watch-tour'))return;
 const tour=document.createElement('dialog');
 tour.className='film';
 tour.setAttribute('aria-label','Inside Hamburg');
 tour.innerHTML=`<h2>Inside Hamburg</h2><button aria-label="Close video">×</button>
  <iframe title="Inside Hamburg | A Satisfactory Factory Tour from Blueprints to Phase 4"
   src="https://www.youtube-nocookie.com/embed/MoJNi036hgg?autoplay=1&amp;playsinline=1"
   referrerpolicy="strict-origin-when-cross-origin" allow="autoplay; encrypted-media; picture-in-picture; fullscreen" allowfullscreen></iframe>
  <a href="https://www.youtube.com/watch?v=MoJNi036hgg" target="_blank" rel="noopener">Watch on YouTube ↗</a>`;
 tour.querySelector('button').onclick=()=>tour.close();
 tour.onclick=event=>{if(event.target===tour)tour.close()};
 tour.onclose=()=>tour.remove();
 document.querySelector('.hero').append(tour);
 tour.showModal();
});
function intro(){
 const a=checkpoints.at(-1),b=checkpoints[0];
 return `<section class="wrap transition"><div><div class="eyebrow">The handover</div>
 <h2>${a&&b?`From ${a.machines} to ${b.machines} production machines`:'Inside the experiment'}</h2>
 <p>${a&&b?`The first save had ${a.bins} containers. The latest archived world has ${b.bins}. `:''}The original factory kept running while the player and agent added a warehouse, a rail link and new production halls. The elevator has accepted ${summary()} of ${D.elevator.length} full orders.</p>
 <div class="trail">${a?`<a href="#saves/${a.id}">Open the first save →</a>`:''}<a href="map.html?view=base">Explore in 3D ↗</a><a href="#stock">Tour the warehouse →</a></div></div>
 <figure class="compare"><div><img src="${preview(D.media.history.before)}" alt="Original plant before expansion"><img src="${preview(D.media.history.after)}" alt="The same district with Hamburg and new production halls"><i></i>
 <span>Dec 13</span><span>Dec 8</span><input type="range" min="0" max="100" value="72" aria-label="Reveal the December 13 factory over the December 8 factory"></div><figcaption>In game · same camera, two worlds <button class="expand" type="button">Enlarge comparison ↗</button></figcaption></figure></section>`;
}
document.addEventListener('input',e=>{
 if(e.target.matches('.compare input'))e.target.parentElement.style.setProperty('--pos',e.target.value+'%');
});
document.addEventListener('click',e=>{
 if(!e.target.closest('.compare .expand'))return;
 const original=e.target.closest('.compare').querySelector('div');
 const overlay=document.createElement('dialog');
 overlay.className='comparison';
 overlay.setAttribute('aria-label','Handover comparison');
 const view=original.cloneNode(true);
 view.querySelectorAll('img').forEach((img,i)=>img.src=i?D.media.history.after:D.media.history.before);
 overlay.innerHTML='<figure class="compare"></figure><button aria-label="Close comparison">×</button>';
 overlay.querySelector('figure').append(view);
 const control=view.querySelector('input');
 control.value=original.querySelector('input').value;
 overlay.querySelector('button').onclick=()=>overlay.close();
 overlay.onclick=ev=>{if(ev.target===overlay)overlay.close()};
 overlay.onclose=()=>{
  original.querySelector('input').value=control.value;
  original.style.setProperty('--pos',control.value+'%');
  overlay.remove();
 };
 document.body.append(overlay);
 overlay.showModal();
 control.focus({preventScroll:true});
});
function checkpointLink(j,at=j.at,matching){
 const linked=checkpoints.find(s=>s.job===j.id&&(matching?s.id===matching:at===j.at&&Math.abs(at-s.at)<=900));
 if(linked)return `<a class="save-link" href="#saves/${linked.id}">Saved world · ${esc(linked.title)} ↓</a>`;
 const save=checkpoints.filter(s=>s.at>=at && s.at-at<=86400).at(-1);
 if(!save)return '';
 const delta=Math.ceil((save.at-at)/60);
 return `<a class="save-link" href="#saves/${save.id}">Next saved world · ${delta>=60?Math.floor(delta/60)+'h ':''}${delta%60}m later ↓</a>`;
}
function story(r){
 const j=r.j,a=j.area,save=r.source==='Saves',post=r.source==='Discord';
 const url=save?'#saves/'+j.id:'#queue/'+j.id+(post?'/'+Math.round(r.at*1000):r.source==='Milestone'?'/'+r.id:'');
 return `<article><div class="carousel"></div><section><small><span class="${post?'violet':save?'gold':'mint'}">${post?'Discord · Foreman':save?'Saved world':r.source==='Milestone'?'Phase 5 · Milestone':'✓ Completed'}</span> &nbsp; ${time(r.at)}</small>
 <h3><a href="${url}">${esc(r.title)}</a></h3>${r.text?'<p>'+esc(r.text.split('\n\n')[0])+'</p>':''}
 <div class="meta"><button class="cad-open" aria-haspopup="dialog">CAD drawing ↗</button>${locations(r).map(place).join('')}${save?`<a class="save-link" href="${url}">Download save · ${(j.size/1048576).toFixed(1)} MiB ↓</a>`:checkpointLink(j,r.at,r.checkpoint)}</div></section></article>`;
}
function archive(){
 const rows=checkpoints.slice().reverse();
 $('#content').innerHTML=`<div class="wrap heading archive"><div class="eyebrow">Saved worlds &nbsp; / &nbsp; ${rows.length} milestones</div>
 <h1>Play through the build</h1>
 <p>Start with the player’s original world, then follow the expansion in game time. Open a photo and swipe or use the arrow keys to explore that milestone. Each gallery starts with an in-game view. The caption dates the world used for the photograph. Field photos and drawings can show later work at the same site.</p>
 <p>We photographed a separate copy of the December 8 world without the old Smart! mod. Save times below use your time zone. A single save can include several jobs.</p>
 <details class="box" open><summary>How to load a save</summary><p>Close Satisfactory and back up your saves. Copy the downloaded .sav into your account folder under <code>%LOCALAPPDATA%&#92;FactoryGame&#92;Saved&#92;SaveGames</code>. Match the listed mods with Satisfactory Mod Manager. In the game choose Load and look for the Factory session with the checkpoint name.</p>
 <p>These are identity-scrubbed copies. The game may warn about a modified save or spawn a new Pioneer. We checked the files with the save parser. We haven’t play-tested each copy. Mods and agent software are separate downloads.</p></details>
 <div class="trail">${rows.length?'<a href="#timeline">Explore the timeline →</a>':''}<a href="#saves/${rows[0]?.id}">First world ↓</a><a href="#saves/${rows.at(-1)?.id}">Latest checkpoint ↓</a><a href="#how/run">Run the tools →</a></div>
 ${rows.map((s,i)=>`<section class="checkpoint" id="chapter-${s.id}"><div>${s.panels?.length?'<div class="carousel"></div>':field(s.cover,`${s.title} · ${s.photo}`)}
 <div class="actions"><a class="primary" download href="saves/${s.id}-${s.sha.slice(0,12)}.sav">Download .sav ↓ &nbsp; ${(s.size/1048576).toFixed(1)} MiB</a></div></div>
 <div class="checkpoint-body"><div class="checkpoint-intro"><div class="eyebrow">${String(i+1).padStart(2,'0')} &nbsp; / &nbsp; ${stamp(s)}</div>
 <h2>${esc(s.title)}</h2><p>${esc(s.text)}</p></div>
 <div class="meta">${s.machines} production machines · ${s.bins} containers · ${clockHours(s)} played · Build ${s.build}</div>
 <section class="throughput"><div>Estimated output <span>items per hour</span></div>
 <div class="ledger">${s.output.map(([name,v])=>`<div><b>${fmt(v)}</b> ${esc(name)}</div>`).join('')}</div>
 <details><summary>How we estimate output</summary><p>For each item we add up the machines’ recipe rates at their saved clock speeds, adjusted for how much time each machine spent producing in its most recent measurement. The hourly projection includes items used inside the factory. It can differ from actual deliveries.</p></details></section>
 <p class="mods">Mods recorded in this save &nbsp; ${s.mods.map(esc).join(' · ')}</p>
 <details><summary>Verify SHA-256</summary><code>${s.sha}</code></details>
 <div class="trail"><a href="#timeline/${s.id}">See on timeline →</a>${s.job?`<a href="#queue/${s.job}">Related work order →</a>`:''}${i?`<a href="#saves/${rows[i-1].id}">Previous milestone ↑</a>`:''}${i+1<rows.length?`<a href="#saves/${rows[i+1].id}">Next milestone ↓</a>`:'<a href="#operations">Current production →</a>'}</div></div></section>`).join('')}</div>`;
 for(const s of rows){
  const el=$('#chapter-'+s.id+' .carousel');
  if(el)carousel(el,{id:s.id,title:s.title,j:s,source:'Saves'});
 }
}
function how(){
 const chapters=[
 ['management','What should we build next?', 'The AI works backward from the elevator. A rocket needs cooling systems directly and through its turbo motor. A single empty motor dock can stall both lines. The foreman compares unfilled orders with stock, recipes, measured output and the amount already in transit. It then ranks jobs by dependencies, available power and which delivery they unblock.',
 'In this run the frame line had already shipped the required lots. The agent turned it down to 10% and raised cooling from 50% to 55%. Both lines draw on the same nitrogen supply. The first check was whether a batch of 50 cooling systems reached the rocket hall without exhausting the reserve.',
 D.media.n3['Cooling-bay'],'Cooling hall · supplied by the nitrogen well','#operations','Follow a production chain','tools/pilot/foreman.py'],
 ['pipeline','How a target becomes a building','The planner converts a rate per minute into recipes, machine counts, belts, water, power and a bill of materials. It places machines on a grid, draws the plant in CAD and checks clearance, port locations and blueprint size. The designer splits large halls into stamps the unlocked Blueprint Designer can handle.',
 'A survey compares the design with terrain and existing construction. A plan shows the proposed equipment. Switch to the saved world to see what was actually placed. The builder still has to join the belts, pipes and power between stamps.',
 D.media.history.products,'Hamburg · completed warehouse and rail access','map.html?plan=l1','Compare the plan with the world','docs/11-industrial-planning-pipeline.md'],
 ['pilot','How the AI controls the Pioneer','The agent gives the local pilot one mission. For a walk, Python uses A* to find a route across the heightmap. A Lua script on the game thread tests the ground and nearby obstacles, sends a short movement input and reads back the actual position. The next step starts from where the Pioneer landed. Driving uses the bearing to the next road waypoint.',
 'A language model does the planning. Local code handles individual steps without a model call for each frame. A small neural network was tested for matching phrases to landmarks. It does not steer the character. Blocked paths, interrupted movement and uncertain results can stop a mission.',
 D.media.l2['South-viaduct'],'L2 · terrain and rail crossing','map.html?view=southrail','Inspect the terrain','tools/pilot/CONTROL.md'],
 ['build','Why a large build can happen quickly','Some jobs use the Pioneer to walk and collect supplies. Other jobs use the mod to act directly in the running world. An approved blueprint can place a whole section together. The worker checks the blueprint, pose and material quote, then looks for the new structure and the inventory deduction.',
 'The mod can also transfer stock between specified inventories. The agent checks what left the source and what reached the receiver. Those transfers explain some of the speed. A transfer receipt alone cannot prove a belt or a freight route works.',
 D.media.l1['Warehouse'],'Hamburg · central stock and transfer floor','#stock','Tour the supply hub','tools/pilot/QUEUE.md'],
 ['verify','How the foreman knows it worked','The placement receipt answers whether the structure exists. Commissioning asks whether it works under load. The aluminum trial required at least 29 sheets and 59 casings per minute against design rates of 30 and 60. A rate check needs three minutes of successive readings. A pause, telemetry gap or dip resets the test.',
 'The worker can run eligible jobs and check production unattended. The player chose the goal, supplied the original world, participated in early building and authorizes sensitive changes. The operator can pause the queue. A human or agent still investigates field failures. This site publishes snapshots after major builds and milestones.',
 D.media.l2['Arrival-at-P1'],'Aluminum Works · receiving platform','#queue/p1-live','Inspect the commissioning order','tools/pilot/p1-commission.py']
 ];
 $('#content').innerHTML=`<div class="wrap heading guide"><div class="eyebrow">Inside the experiment</div><h1>How it’s done</h1>
 <p>Can an AI run a factory while the player is away? We gave a Codex agent an existing Satisfactory world, tools to act in it and a measurable finish line. The foreman has completed ${done.length} recorded orders. ${summary()} of ${D.elevator.length} elevator targets are filled.</p>
 <div class="trail chapter-nav">${['Planning','Design','Pioneer control','Construction','Verification','Run it yourself'].map((v,i)=>`<a href="#how/${chapters[i]?.[0]||'run'}">${i+1} &nbsp; ${v}</a>`).join('')}</div>
 ${chapters.map(([id,title,body,caseText,img,caption,href,label,path],i)=>`<section class="chapter" id="chapter-${id}"><div><div class="eyebrow">0${i+1} &nbsp; / &nbsp; ${['Manufacturing strategy','Project pipeline','Character control','Construction','Commissioning'][i]}</div>
 <h2>${title}</h2><p>${body}</p><p>${caseText}</p><div class="trail"><a href="${href}">${label} →</a><a href="${code(path)}">Read the source ↗</a></div></div>${field(img,caption)}</section>`).join('')}
 <section class="trial box"><div class="eyebrow">Field test &nbsp; / &nbsp; December 13 · 105 readings</div>
 <h2>Did the cooling change reach the elevator?</h2>
 <p>The motor and rocket lines need 4.2 cooling systems per minute together at full load. The cooling hall can sustain 3.0. With gas already in storage, the foreman briefly targeted 3.3. After allowing for 119 metres of conveyor travel, it counted 18 arrivals in 335 game seconds, or 3.22 per minute.</p>
 <div class="trial-stats"><div><small>Two blenders</small><b>73.9 → 37.6 MW</b></div><div><small>Rockets delivered</small><b>118 → 132</b></div><div><small>Pasta delivered</small><b>39 → 45</b></div></div>
 <p>The power figures compare the settings before and after the change. The delivery counters span a subsequent 24 minutes and 46 seconds of play. Both orders advanced during the trial. Cooling still falls short of continuous full demand, so the foreman has to ration shipments.</p>
 <div class="trail"><a href="#queue/n3-cooling">Read the shift report →</a><a href="${code('tools/pilot/nitrogen_shift.py')}">Inspect the reserve checks ↗</a></div></section>
 <section class="box run" id="chapter-run"><div class="eyebrow">06 &nbsp; / &nbsp; Reproduce it</div><h2>Run it yourself</h2><p>Start with the 3D viewer and a copy of a save. You can inspect the world and run the design tools offline. Live character control requires a separate game mod and its bridge. The setup guide lists the prerequisites for each part.</p>
 <div class="actions"><a class="primary" href="${repo}">View on GitHub ↗</a><a href="${code('docs/run-it-yourself.md')}">Setup guide ↗</a><a href="#saves">Get a save ↓</a></div></section></div>`;
}
function warehouseTour(assigned,low){
 const hm=D.stores.find(s=>s.Location==='HM-1'),pics=D.media.l1;
 const bank=key=>assigned.filter(b=>b.Bay.startsWith(key)).sort((a,b)=>a.Bay.localeCompare(b.Bay));
 const cells=key=>bank(key).map(b=>`<button data-bay="${esc(b.Material)}"><small>${b.Bay}</small><strong>${esc(b.Material)}</strong><span class="${low.includes(b)?'gold':'mint'}">${fmt(b['In bay'])} / ${fmt(b.Target)}</span>${bar(b['In bay'],b.Target)}</button>`).join('');
 return `<section class="wrap warehouse"><div class="tour"><div class="carousel"></div><div>
 <div class="eyebrow">HM-1 &nbsp; / &nbsp; Hamburg Hauptbahnhof</div><h2>From freight to the build site</h2>
 <p>Hamburg is the construction warehouse. Incoming supplies are sorted into assigned bays. The foreman checks the reserve before issuing a kit, then checks the receiving end. Production buffers elsewhere can still be committed to a different job.</p>
 <p>Read the first digit for the floor, the letter for the aisle and the last two digits for the bay. The boards in the photographs show earlier shifts. The shelves below use the latest published counts.</p>
 ${hm?`<div class="pair"><b>${hm.Bins} monitored bins · ${hm.Empty} empty · ${hm.Full} full</b><b>${hm.Used}% used</b></div>${bar(hm.Used,100)}`:''}
 <div class="trail"><a href="map.html?view=warehouse">Enter in 3D ↗</a><a href="#news/l1">Build history →</a><a href="#saves/products">Warehouse save ↓</a></div></div></div>
 <h2>Pick a bay</h2><p>Select a material to filter the inventory. Open its row to locate storage in the saved world.</p>
 ${['1','2'].map(f=>`<div class="floor"><div class="eyebrow">Floor 0${f} &nbsp; / &nbsp; ${f==='1'?'Building supplies':'Advanced parts'}</div><div class="shelves">${cells(f+'A')}${cells(f+'B')}</div></div>`).join('')}
 <h2>Material inventory</h2></section>`;
}
function showWarehouse(){
 const photos=[['Hamburg-facade','Warehouse exterior'],['Warehouse','Hamburg transfer floor'],['First-floor','Floor 1 · construction stock'],['Second-floor','Floor 2 · components'],['Freight-board','Aluminum and freight status'],['Hamburg-station','Hamburg rail platform'],['ga-L1','Floor 1 · design drawing'],['ga-L2','Floor 2 · design drawing']];
 carousel($('.tour .carousel'),{title:'Warehouse tour',images:photos.map(([name,caption],i)=>({src:D.media.l1[name]||D.media.l2[name],shot:i<6,alt:caption,caption}))});
}
