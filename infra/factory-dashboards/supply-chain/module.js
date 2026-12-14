// Read-only Grafana panel. React escapes every site, product and recipe label.
define(["react","@grafana/data"],function(React,data){
"use strict";
const h=React.createElement, {useState}=React;
const sum=(a,f)=>a.reduce((n,x)=>n+f(x),0);
const fmt=x=>x==null?'—':Number(x).toLocaleString("en-US",{maximumFractionDigits:2});
const pct=x=>x==null?'—':Math.round(100*x)+'%';
const stages=['Extraction','Generation','Oil & fuel','Metals','Construction','Aluminum','Mechanical','Wiring','Electronics','Radio','Project parts','Space Elevator'];
const ratio=l=>l.capacity?l.actual/l.capacity:null;
const id=l=>l.site+'/'+l.item;
const band=l=>l.stage==="Other"&&!l.capacity?"Extraction":l.stage;
const waits=l=>l.recent>=3 && l.waits/l.recent>=.5;
const issue=l=>l.blocked.Tripped?'Tripped':l.blocked['No power']?'No power':l.blocked['No recipe']?'No recipe':
 l.blocked['Batch ready']?'Batch ready · 200 RCU':l.blocked.Input?('Needs '+Object.keys(l.missing).join(' + ')):l.blocked.Full?'Output full':l.blocked.Standby?'Standby':
 l.blocked.Reserve?'Reserve':l.blocked.Idle?'Idle':l.active?'Running':'Check';
const tone=l=>l.blocked.Tripped||l.blocked["No power"]?"red":l.blocked.Input||l.blocked["No recipe"]?"gold":
 l.blocked.Full||l.blocked["Batch ready"]?"blue":l.active?"green":"dim";
const score=l=>l.blocked.Tripped?10:l.blocked['No power']?9:l.blocked.Input&&waits(l)?8:l.blocked.Input?6:
 l.blocked['No recipe']?5:l.blocked.Standby?4:l.blocked.Full?3:l.blocked.Idle?2:0;
const lost=l=>(l.blocked.Input||0)+(l.blocked["No power"]||0)+(l.blocked.Tripped||0);
const sorted=rows=>rows.slice().sort((a,b)=>score(b)-score(a)||lost(b)-lost(a)||(ratio(a)||0)-(ratio(b)||0));
const rateLabel=l=>fmt(l.actual)+' / '+fmt(l.capacity)+(l.unit==='/min'?' per min':' '+l.unit);
const css=`
.fc {--ink:#eff4fa;--soft:#abb9cb;--line:#303d4c;--card:#18212d;--green:#56d6b1;--blue:#7eb9ff;--gold:#ffca73;--red:#ff9086;--dim:#9eadbe;
background:#101720;color:var(--ink);font-size:13px;line-height:1.35;font-variant-numeric:tabular-nums;overflow:auto;scrollbar-color:#445366 #141d29;
border:1px solid var(--line);border-radius:9px; padding:16px 18px;container-type:inline-size;}
.fc * {box-sizing:border-box}
.fc button,.fc input,.fc select,.fc a {font:inherit;color:inherit;border-radius:5px;background:transparent;border:1px solid transparent;cursor:pointer;text-align:left;padding:0}
.fc button:hover,.fc a:hover,.fc button:focus-visible,.fc a:focus-visible {background:#253447;border-color:#6c92b9;color:#fff}
.fc button:focus-visible,.fc a:focus-visible,.fc input:focus-visible{outline:2px solid #85dffc}
.fc .soft{color:var(--soft)} .fc .fcrow{display:flex;gap:10px;align-items:center;flex-wrap:wrap}
.fc .right{margin-left:auto}.fc .space{justify-content:space-between}.fc .green{color:var(--green)}.fc .red{color:var(--red)}.fc .gold{color:var(--gold)}.fc .blue{color:var(--blue)}.fc .dim{color:var(--dim)}
.fc .headline{font-size:22px;font-weight:620;letter-spacing:-.4px}
.fc .cap{font-size:11px;text-transform:uppercase;letter-spacing:1.3px;font-weight:650}
.fc select{height:33px;min-width:120px;max-width:165px;appearance:auto}
.fc .pill,.fc select,.fc input,.fc a{padding:6px 10px;border-color:var(--line);background:#131c28}
.fc .selected,.fc button.selected:hover{background:#254059;border-color:#5989ad;color:#cee9ff}
.fc a{color:#9bd5ff}.fc input{width:210px;cursor:text}.fc input::placeholder{color:#93a4b8}
.fc .grid,.fc .track {display:grid;gap:10px;grid-template-columns:repeat(3,minmax(0,1fr))}
.fc .track{grid-template-columns:repeat(4,minmax(0,1fr));margin:12px 0}
.fc .tile,.fc .target,.fc .card{background:var(--card);border:1px solid var(--line);border-radius:8px;padding:13px 14px;overflow-wrap:anywhere}
.fc .tile{display:flex;flex-direction:column;gap:8px;min-height:130px}
.fc .target{padding:10px 12px;display:flex;flex-direction:column;gap:6px}
.fc .num{font-size:17px;font-weight:620}.fc .name{font-size:15px;font-weight:600}
.fc .meter{height:6px;background:#303c4c;display:flex;overflow:hidden;border-radius:4px;width:100%}
.fc .meter>span{height:100%;background:currentColor}
.fc .meter>span+span{border-left:1px solid #172332}
.fc .bar{display:flex;gap:6px;flex-wrap:wrap;align-items:center;margin:12px 0}
.fc .line{display:grid;grid-template-columns:52px minmax(148px,1.4fr) 58px 1.1fr .7fr 1.1fr;gap:10px;padding:9px 10px;align-items:center;width:100%;border-bottom:1px solid #2b3644}
.fc .line .meter{margin:3px 0 0}.fc .line:hover{background:#213042}
.fc .flowcols{display:grid;grid-template-columns:1fr 1.04fr 1fr;gap:16px;margin:15px 0;align-items:start}
.fc .flowcols .path{padding:10px;gap:6px;margin:8px 0}
.fc .flowcols .card{border-color:#527c9d}.fc .flowcols .plot{height:65px;margin:10px 0}
.fc .columns{display:grid;grid-template-columns:minmax(0,1fr) minmax(260px,32%);gap:14px;align-items:start}
.fc .side{position:sticky;top:0;display:grid;gap:10px;background:#1a2635}
.fc .path{padding:7px 8px;display:grid;gap:2px;width:100%;border:1px solid var(--line);background:#131d2a;margin:5px 0}
.fc .dot{display:inline-block;width:7px;height:7px;border-radius:2px;background:currentColor;margin-right:5px}
.fc .fine{font-size:12px}.fc .sub{padding-top:8px;margin-top:6px;border-top:1px solid var(--line)}
.fc .plot{display:block;width:100%;height:38px;background:#111a25;border-radius:4px}
@container(max-width:1020px){.fc .grid{grid-template-columns:repeat(2,minmax(0,1fr))}.fc .track{grid-template-columns:repeat(2,minmax(0,1fr))}.fc .flowcols,.fc .columns{grid-template-columns:1fr}.fc .flowcols>.card{grid-row:1}.fc .side{position:static;grid-fcrow:1}}
@container(max-width:630px){.fc .grid,.fc .track{grid-template-columns:1fr}.fc .line{grid-template-columns:46px minmax(0,1fr) 55px}.fc .line.head{display:none}.fc .line .rate{grid-column:1/3}.fc .line .condition{grid-column:1/-1}.fc .side{padding:8px}.fc .headline{font-size:18px}.fc .right{margin-left:0}}
`;
const el=(cls,...args)=>h("div",{className:cls},...args);
const txt=(cls,val)=>h("span",{className:cls},val);
const dot=(c,label)=>h("span",{className:"fine",key:label},txt("dot "+c),label);
const button=(key,cls,onClick,...args)=>h("button",{type:'button',key,className:cls,onClick},...args);
function meter(value,c="green"){
 return el('meter',h("span",{className:c,style:{width:Math.min(100,Math.max(0,(value||0)*100))+'%'}}));
}
function mix(rows){
 const counts=rows.reduce((out,l)=>{
  out.green+=l.active;
  for(const [state,n] of Object.entries(l.blocked)){
   const cat=['No power','Tripped'].includes(state)?'red':['Full','Batch ready'].includes(state)?'blue':['Input','No recipe'].includes(state)?'gold':'dim';
   out[cat]+=n;
  }
  return out;
 },{green:0,gold:0,red:0,blue:0,dim:0});
 return el("meter",...Object.entries(counts).filter(([k,v])=>v).map(([k,v])=>h("span",{key:k,className:k,style:{flex:v}})));
}
function plot(l){
 const a=l.trend||[];
 if(a.length<2)return txt('soft','Collecting history…');
 const top=Math.max(.01,l.capacity,...a);
 return h('svg',{viewBox:'0 0 240 40',preserveAspectRatio:'none',className:'plot','aria-label':'Output in the last 30 minutes'},
 h('polyline',{stroke:'#69dcbc',strokeWidth:2,fill:'none',points:a.map((v,i)=>[i*240/(a.length-1),38-36*v/top].join(',')).join(' ')}));
}
function Board({snapshot:s}){
 const ref=React.useRef(null);
 const [mode,modeSet]=useState('Map'),[stage,stageSet]=useState(''),[chosen,choose]=useState(''),[term,search]=useState(''),[site,filter]=useState('');
 React.useEffect(()=>{if(ref.current)ref.current.closest('.fc').scrollTop=0},[mode,stage,chosen]);
 const lines=s.lines;
 const now=sum(lines,l=>l.active),total=sum(lines,l=>l.units);
 const groups=[...new Set([...stages,...lines.map(band)])].map(k=>[k,lines.filter(l=>band(l)===k)]).filter(g=>g[1].length);
 const goalUnits=lines.filter(l=>l.stage==='Space Elevator');
 const problems=lines.filter(l=>score(l)>=5);
 const active=lines.find(l=>id(l)===chosen);
 const switchTo=(m,k='',l=null)=>{modeSet(m);stageSet(k);choose(l?id(l):'');search('');filter('')};
 const focus=l=>switchTo('Lines',band(l),l);
 const list=sorted((mode==='Constraints'?problems:lines).filter(l=>(!stage||band(l)===stage)&&(!site||l.site===site)&&
    [l.item,l.site,band(l),...Object.keys(l.inputs)].join(' ').toLowerCase().includes(term.trim().toLowerCase())));
 function phase(t){
  const matches=goalUnits.filter(l=>l.item===t.item);
  const l=matches[0];
  const inner=[txt('soft',t.item),el('fcrow space',el('',txt('num',fmt(t.delivered)),txt('soft',' / '+fmt(t.goal))),
   l?txt(tone(l),fmt(sum(matches,r=>r.actual))+' /min'):txt('dim','No line')),meter(t.delivered/t.goal,l?'blue':'dim')];
  return l?button(t.item,'target',()=>focus(l),...inner):h('div',{className:'target',key:t.item},...inner);
 }
 function tile([k,rows],i){
  const order=sorted(rows).sort((a,b)=>score(b)-score(a)||lost(b)-lost(a)||(b.units-b.active)-(a.units-a.active));
  const worst=order[0];
  const a=sum(rows,l=>l.active),n=sum(rows,l=>l.units);
  const rated=rows.filter(l=>l.capacity&& !l.blocked.Reserve);
  const eff=rated.length?sum(rated,ratio)/rated.length:null;
  const alert=score(worst)>=5;
  const feature=alert?worst:rows.find(l=>['Aluminum Casing','Radio Control Unit','Assembly Director System','Automated Wiring','Computer','Fuel power'].includes(l.item))||order[0];
  const c=alert?tone(feature):eff>=.9?'green':'blue';
  return button(k,'tile',()=>switchTo('Lines',k,feature),
    el('fcrow space',el('fcrow',txt('cap soft',String(i+1).padStart(2,'0')),txt('name',k)),txt('num '+c,pct(eff))),
    mix(rows),el('fcrow space fine soft',txt('',a+' / '+n+' active'),txt('',rows.length+' lines  ›')),
    el('fcrow space',txt('',feature.site+' · '+feature.item),txt('soft',rateLabel(feature))),
    txt('fine '+tone(feature),issue(feature)+(waits(feature)&&feature.blocked.Input?' · persistent':'')));
 }
 function flow(l){
  const card=(x,via)=>{
   const volume=via&&x.item!==via?fmt(x.secondary[via])+' /min '+via:rateLabel(x);
   return button(id(x)+(via||''),'path',()=>switchTo('Flow','',x),
    el('fcrow space',txt('fine blue',x.site+' · '+band(x)),txt('fine soft',x.active+'/'+x.units+' active')),
    txt('name',x.item),el('fcrow space',txt('',volume),txt(tone(x),pct(ratio(x)))),
    meter(ratio(x),tone(x)),txt('fine '+tone(x),issue(x)));
  };
  const demands=lines.filter(x=>Object.hasOwn(x.inputs,l.item));
  return el('',
   el('fcrow space',txt('name','Recipe flow'),button('full','pill',()=>focus(l),'View line details  ›')),
   el('flowcols',
    el('',txt('cap soft','01  /  Supply  →'),
     ...Object.entries(l.inputs).sort(([a],[b])=>(l.missing[b]||0)-(l.missing[a]||0)).map(([input,qty])=>{
      const sources=lines.filter(x=>x.item===input||Object.hasOwn(x.secondary,input));
      return h('div',{key:input,className:'sub'},el('fcrow space',txt(l.missing[input]?'gold':'',input),txt('fine soft',qty[1]==null?'Fuel':'Needs '+fmt(qty[1])+' /min at capacity')),
      ...sources.map(x=>card(x,input)),!sources.length&&el('soft','No producer reported'));
     }),!Object.keys(l.inputs).length&&el('card soft','No recipe inputs reported')),
    el('card',txt('cap blue','02  /  Selected line'),el('headline',l.item),el('fcrow space',txt('',l.site),txt(tone(l),issue(l))),
     el('sub fcrow space',txt('num',rateLabel(l)),txt('num',pct(ratio(l)))),plot(l),
     el('fcrow space fine soft','30m average  '+fmt(l.mean),txt('',l.active+' / '+l.units+' active')),
     l.code&&el('sub',fmt(l.storage)+' in storage across the factory'),
     ...Object.entries(l.secondary).map(([item,value])=>el('fine soft',item+'   +'+fmt(value)+' /min')),
     el('sub fcrow',l.code&&h('a',{href:'/d/partner-locator/item-locator?var-item='+encodeURIComponent(l.code)},'Locate item ↗'),
      l.site!=='Legacy'&&h('a',{href:'/d/partner-sites/project-performance?var-line='+encodeURIComponent(l.site)},'Site report ↗'))),
    el('',txt('cap soft','03  /  →  Consumers'),
     ...demands.map(x=>card(x)),demands.length===0&&el('card soft',l.stage==='Space Elevator'?'Space Elevator':l.unit==='MW'?'Power grid':'No consuming recipe reported'))));
 }
 function detail(l){
  const consumers=lines.filter(x=>Object.hasOwn(x.inputs,l.item));
  const sourceRows=item=>lines.filter(x=>x.item===item||Object.hasOwn(x.secondary,item));
  const nav=(x,label,caption,c)=>button(label,'path',()=>focus(x),txt(c||'',label),txt('fine soft',caption));
  return el('side card',
   el('fcrow space',txt('cap blue',l.site+' · '+band(l)),button('close','pill',()=>choose(''),'Close ×')),
   button('showflow','pill selected',()=>switchTo('Flow','',l),'Trace supply → consumers'),
   el('',txt('headline',l.item),el('fcrow space',txt(tone(l),issue(l)),txt('soft',l.active+' of '+l.units+' active'))),
   el('',el('fcrow space',txt('name',rateLabel(l)),txt('num',pct(ratio(l)))),
    plot(l),el('fcrow space fine soft',txt('',"30m mean  "+fmt(l.mean)),txt('',(l.observations||0)+' samples'))),
   el('fine soft',Object.entries(l.blocked).map(([k,v])=>v+' '+k.toLowerCase()).join(' · ')||'All units producing',
      l.code?'  ·  '+fmt(l.storage)+' in factory storage':''),
   Object.keys(l.inputs).length>0&&el('sub',txt('cap soft','Inputs   →   '+l.item),
    ...Object.entries(l.inputs).map(([item,[used,demand]])=>{
      const rows=sourceRows(item),gross=sum(rows,x=>x.item===item?x.actual:x.secondary[item]);
      const missing=l.missing[item];
      return h('div',{key:item,className:'sub'},el('fcrow space',txt(missing?'gold':'',item),txt('fine soft',used===null?'Fuel':fmt(used)+' / '+fmt(demand)+' per min')),
        missing&&el('fine gold',missing+' waiting   ·   '+fmt(gross)+' /min factory output'),
        ...rows.map(x=>nav(x,x.site+' · '+x.item,fmt(x.item===item?x.actual:x.secondary[item])+' /min'+(x.item!==item?' by-product':'')+'   ·   '+issue(x),tone(x))),
        !rows.length&&el('fine soft','No producer reported'));
    })),
   Object.keys(l.secondary).length>0&&el('sub',txt('cap soft','By-products'),...Object.entries(l.secondary).map(([k,v])=>el('fcrow space',txt('',k),txt('',fmt(v)+' /min')))),
   el('sub',txt('cap soft',l.item+'   →   Consumers'),
    ...consumers.map(x=>nav(x,x.site+' · '+x.item,issue(x)+(x.inputs[l.item][0]==null?'':'   ·   uses '+fmt(x.inputs[l.item][0])+' /min'),tone(x))),
    consumers.length===0&&el('fine soft',l.stage==='Space Elevator'?'Space Elevator':l.unit==='MW'?'Power grid':'No consuming recipe reported')),
   el('fcrow',l.code&&h('a',{href:'/d/partner-locator/item-locator?var-item='+encodeURIComponent(l.code)},'Locate item ↗'),
    l.site!=='Legacy'&&h('a',{href:'/d/partner-sites/project-performance?var-line='+encodeURIComponent(l.site)},'Site report ↗')));
 }
 function line(l){
  return button(id(l),'line '+(chosen===id(l)?'selected':''),()=>choose(id(l)),
   txt('blue',l.site),txt('',l.item),txt('soft',l.active+' / '+l.units),
   el('rate',rateLabel(l),meter(ratio(l),tone(l))),
   txt('soft',fmt(l.mean)),txt('condition '+tone(l),issue(l)+(waits(l)&&l.blocked.Input?' · persistent':'')));
 }
 function select(label,values,value,set){
  return h('select',{'aria-label':label,value,onChange:e=>{set(e.target.value);choose('')}},
   h('option',{value:''},label),...values.map(v=>h('option',{key:v,value:v},v)));
 }
 return h(React.Fragment,null,
  h('div',{className:'fcrow space',ref},el('fcrow',txt('headline','Production flow'),txt('soft',now+' / '+total+' active  ·  '+lines.length+' lines')),
   el('fcrow',txt(s.paused?'gold':'green',s.paused?'Paused':'Live'),txt('soft',new Date(s.at*1000).toLocaleTimeString()))),
  el('track',...s.elevator.map(phase)),
  el('bar',...['Map','Constraints','Lines'].map(k=>button(k,'pill '+(mode===k?'selected':''),()=>switchTo(k),k==='Constraints'?k+'  '+problems.length:k==='Lines'?'All lines':k)),
   button('flow','pill '+(mode==='Flow'?'selected':''),()=>switchTo('Flow','',active||lines.find(x=>x.site==='R2'&&x.item==='Computer')||lines[0]),'Flow'),
   mode==='Map'&&el('fcrow right',dot('green','Active'),dot('gold','Input / recipe'),dot('red','Power'),dot('blue','Full / ready'),dot('dim','Idle / reserve')),
   mode!=='Map'&&mode!=='Flow'&&select('All stages',groups.map(g=>g[0]),stage,stageSet),
   mode!=='Map'&&mode!=='Flow'&&select('All sites',[...new Set(lines.map(l=>l.site))].sort(),site,filter),
   h('input',{type:'search','aria-label':'Search outputs or inputs',placeholder:'Find product or input…',value:term,
      onChange:e=>{if(mode==='Map'||mode==='Flow')switchTo('Lines');search(e.target.value);choose('')}})),
  mode==='Flow'&&active?flow(active):mode==='Map'?el('grid',...groups.map(tile)):
   el(active?'columns':'',el('',
    el('fcrow space',txt('name',(stage||'All stages')+'  ·  '+list.length+' lines'),button('reset','pill',()=>switchTo('Map'),'← Map')),
    el('line head fine soft',...['Site','Output','Active','Rate / capacity','30m avg','Current state'].map(k=>txt('',k))),
    ...list.map(line),!list.length&&el('card','No lines match these filters.')),
    active&&detail(active)),
  el('sub soft fine',mode==='Flow'?'Select any supplier or consumer to follow its recipe. Rates show the whole line. Shared suppliers may serve several recipes.':mode==='Map'?'Select a stage to trace its inputs and consumers. Percentages average line utilization, excluding reserve burners and units without a recipe. Bars count units by current state.':
  'Select a line to trace recipe dependencies. Rates are per factory minute, generation in MW. Persistent means waiting for inputs in at least half of the last 5 minutes of samples (minimum 3).',
  el('','Recipes show potential supply paths. Storage includes all containers. A full buffer can mean demand is already met.')));
}
function Panel(props){
 const [now,set]=useState(()=>Date.now()/1000);
 React.useEffect(()=>{const t=setInterval(()=>set(Date.now()/1000),10000);return ()=>clearInterval(t)},[]);
 let snapshot;
 try{snapshot=JSON.parse(props.data.series[0]?.fields.find(f=>f.name==='snapshot')?.values[0])}catch{}
 return h('div',{className:'fc',style:{height:props.height,width:props.width}},h('style',null,css),
   snapshot?.lines?.length&&now-snapshot.at<=100?h(Board,{snapshot}):el('card',props.data.state==='Loading'?'Reading factory…':'No current factory sample. Check game telemetry and the stock collector.'));
}
return {plugin:new data.PanelPlugin(Panel)};
});
