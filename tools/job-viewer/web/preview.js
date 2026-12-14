// Native dialog traps focus, handles Escape and restores the launching element.
(() => {
  const dlg=document.createElement('dialog');
  dlg.className='preview';
  dlg.setAttribute('aria-label','Image preview');
  dlg.innerHTML='<div class="toolbar"><span class="caption" aria-live="polite"></span><button class="zoom">Zoom in</button><button class="close" aria-label="Close preview">×</button></div><div class="stage"><img alt=""></div><div class="actions"><button class="prev" aria-label="Previous image">‹</button><span class="counter"></span><button class="next" aria-label="Next image">›</button></div>';
  document.body.append(dlg);
  const get=s=>dlg.querySelector(s), image=get('img'),stage=get('.stage');
  const candidates=()=>[...document.querySelectorAll('a[href]:not([download])')].filter(a=>a.origin===location.origin&&
    /\.(png|jpe?g|webp|gif|svg)$/i.test(a.pathname)&&!new URL(a.href).searchParams.has('download'));
  let urls=[],index=0,from=null;
  function zoom(on){
    stage.classList.toggle('large',on);
    get('.zoom').textContent=on?'Fit image':'Zoom in';
  }
  function select(n){
    index=(n+urls.length)%urls.length;zoom(false);
    image.src=urls[index];
    image.alt=decodeURIComponent(new URL(image.src).pathname.split('/').at(-1));
    get('.counter').textContent=(index+1)+' / '+urls.length;
    get('.caption').textContent=image.alt;
    get('.prev').disabled=get('.next').disabled=urls.length<2;
  }
  document.addEventListener('click',e=>{
    const a=e.target.closest('a');
    if(!a||e.button!==0||e.metaKey||e.ctrlKey||e.shiftKey||e.altKey)return;
    const links=candidates();
    if(!links.includes(a))return;
    e.preventDefault();
    urls=[...new Set(links.map(x=>x.href))];select(urls.indexOf(a.href));
    dlg.showModal();get('.close').focus();
  });
  get('.close').onclick=()=>dlg.close();
  get('.next').onclick=()=>select(index+1);
  get('.prev').onclick=()=>select(index-1);
  get('.zoom').onclick=image.onclick=()=>zoom(!stage.classList.contains('large'));
  dlg.addEventListener('click',e=>{if(e.target===dlg||e.target===stage)dlg.close()});
  dlg.addEventListener('keydown',e=>{
    if(stage.classList.contains('large'))return;
    if(e.key==='ArrowLeft')select(index-1);
    if(e.key==='ArrowRight')select(index+1);
  });
  stage.addEventListener('touchstart',e=>{from=e.touches.length===1?e.touches[0]:null},{passive:true});
  stage.addEventListener('touchend',e=>{
    if(!from||stage.classList.contains('large'))return;
    const to=e.changedTouches[0],dx=to.clientX-from.clientX;
    if(Math.abs(dx)>60&&Math.abs(dx)>Math.abs(to.clientY-from.clientY)*1.5)select(index-Math.sign(dx));
    from=null;
  });
  dlg.addEventListener('close',()=>{image.removeAttribute('src');from=null});
})();
