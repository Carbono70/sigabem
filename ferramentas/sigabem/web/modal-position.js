/* Window position is UI state only; it never changes the map or its layout record. */
'use strict';
const ModalPosition=(()=>{
  const dialog=document.getElementById('modal'),head=dialog.querySelector('.modal-head');
  let drag=null,resize=null;
  const place=(x,y)=>{
    const box=dialog.getBoundingClientRect();
    Object.assign(dialog.style,{position:'fixed',margin:'0',right:'auto',bottom:'auto',
      left:Math.max(0,Math.min(x,window.innerWidth-box.width))+'px',
      top:Math.max(0,Math.min(y,window.innerHeight-box.height))+'px'});
  };
  const clamp=()=>{if(dialog.open&&dialog.style.left){const b=dialog.getBoundingClientRect();place(b.left,b.top);}};
  head.title='Arraste para mover. Com o cabeçalho focado, use as setas. Clique duas vezes para centralizar.';
  head.tabIndex=0;
  head.setAttribute('aria-label','Mover janela');
  head.addEventListener('pointerdown',e=>{
    if(e.button!==0||e.target.closest('button,input,select,textarea,a'))return;
    const b=dialog.getBoundingClientRect();drag={id:e.pointerId,x:e.clientX,y:e.clientY,left:b.left,top:b.top};
    head.setPointerCapture(e.pointerId);head.classList.add('dragging');e.preventDefault();
  });
  head.addEventListener('pointermove',e=>{if(drag?.id===e.pointerId)place(drag.left+e.clientX-drag.x,drag.top+e.clientY-drag.y);});
  const stop=()=>{drag=null;resize=null;head.classList.remove('dragging');};
  head.addEventListener('pointerup',stop);head.addEventListener('pointercancel',stop);head.addEventListener('lostpointercapture',stop);
  dialog.addEventListener('close',stop);
  head.addEventListener('dblclick',e=>{if(!e.target.closest('button')){dialog.style.cssText='';dialog.classList.remove('is-resized');clamp();}});
  head.addEventListener('keydown',e=>{
    if(e.target!==head)return;
    const delta={ArrowLeft:[-1,0],ArrowRight:[1,0],ArrowUp:[0,-1],ArrowDown:[0,1]}[e.key];
    if(!delta)return;
    e.preventDefault();e.stopPropagation();const b=dialog.getBoundingClientRect(),step=e.shiftKey?40:10;place(b.left+delta[0]*step,b.top+delta[1]*step);
  });
  window.addEventListener('resize',clamp);
  new ResizeObserver(clamp).observe(dialog);
  const grip=document.createElement('button');grip.type='button';grip.className='modal-resize';
  grip.setAttribute('aria-label','Redimensionar janela');grip.title='Arraste para redimensionar; use as setas com este controle focado.';grip.textContent='◢';dialog.append(grip);
  const size=(width,height)=>{
    const b=dialog.getBoundingClientRect();
    dialog.classList.add('is-resized');
    dialog.style.width=Math.max(Math.min(360,innerWidth-b.left),Math.min(width,innerWidth-b.left))+'px';
    dialog.style.height=Math.max(Math.min(220,innerHeight-b.top),Math.min(height,innerHeight-b.top))+'px';
    clamp();
  };
  grip.addEventListener('pointerdown',e=>{
    if(e.button!==0)return;const b=dialog.getBoundingClientRect();place(b.left,b.top);
    resize={id:e.pointerId,x:e.clientX,y:e.clientY,width:b.width,height:b.height};
    grip.setPointerCapture(e.pointerId);e.preventDefault();
  });
  grip.addEventListener('pointermove',e=>{if(resize?.id===e.pointerId)size(resize.width+e.clientX-resize.x,resize.height+e.clientY-resize.y);});
  for(const event of ['pointerup','pointercancel','lostpointercapture'])grip.addEventListener(event,()=>{resize=null;});
  grip.addEventListener('keydown',e=>{
    const d={ArrowLeft:[-20,0],ArrowRight:[20,0],ArrowUp:[0,-20],ArrowDown:[0,20]}[e.key];if(!d)return;
    e.preventDefault();e.stopPropagation();const b=dialog.getBoundingClientRect();place(b.left,b.top);size(b.width+d[0],b.height+d[1]);
  });
  const detach=document.createElement('button');detach.type='button';detach.id='modal-detach';detach.textContent='↗ Outra janela';detach.title='Abra a lista em uma janela que pode ser movida para outro monitor';head.insertBefore(detach,head.lastElementChild);
  const contexts={'Localidades do mapa':'localities','Transições de orientação':'transitions'};
  detach.addEventListener('click',()=>{
    const context=contexts[document.getElementById('modal-title').textContent];if(!context)return;
    const url=new URL(location.href);url.searchParams.set('editorWindow',context);
    const child=window.open(url.href,'sigabem-'+context,'popup,width=820,height=900,resizable=yes,scrollbars=yes');
    if(child){child.focus();dialog.close();}else detach.title='Permita a abertura de janelas para este Editor no navegador.';
  });
  return {open(){detach.hidden=!contexts[document.getElementById('modal-title').textContent]||new URLSearchParams(location.search).has('editorWindow');clamp();}};
})();

// Each detached window has its own editor session and normal revision checks.
window.addEventListener('load',()=>{
  const context=new URLSearchParams(location.search).get('editorWindow');
  if(!['localities','transitions'].includes(context))return;
  let attempts=0;
  const ready=()=>{
    if(typeof state==='undefined'||!state?.project||(context==='localities'?typeof showLocalities==='undefined':typeof OrientationTransitions==='undefined')){
      if(++attempts<300)setTimeout(ready,100);return;
    }
    document.title=(context==='localities'?'Localidades':'Transições')+' — Editor de Mapas';
    openDetachedEditorPanel(context);
  };
  const shell=document.createElement('section');shell.id='detached-panel-home';
  const reopen=document.createElement('button');reopen.textContent='Abrir '+(context==='localities'?'Localidades':'Transições');
  reopen.onclick=()=>openDetachedEditorPanel(context);
  shell.append(reopen);document.body.append(shell);
  ready();
});
const detachedContext=new URLSearchParams(location.search).get('editorWindow');
if(['localities','transitions'].includes(detachedContext))document.documentElement.dataset.editorWindow=detachedContext;
window.addEventListener('message',event=>{
  if(event.origin!==location.origin||event.data?.type!=='sigabem-show-map-object'||typeof event.data.id!=='string')return;
  if(typeof LE!=='undefined')LE.map(event.data.id);
});

function openDetachedEditorPanel(context){return context==='localities'?showLocalities():OrientationTransitions.list();}
