const $=id=>document.getElementById(id);
const E=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
let legacyDraft=false;
export function modeCaption(m){return `${m.capture_mode==='express'?'Expresso · vídeo e sensores opcionais':'Completo · vídeo, fotos e condições'} · ${m.traversal_mode==='sequence'?'sequência contínua':'individual'}`;}
export function modeRequest(state){
  const capture_mode=$('capture-mode').value,traversal_mode=$('traversal-mode').value;
  const explicitNodes=[...state.selected].every(id=>{const a=state.base.segments.find(s=>s.id===id)?.attributes;return a?.nodeA&&a?.nodeB;});
  // Preserve old drafts. Legacy maps without node IDs still permit full individual missions.
  const module_version=state.edit?.module_version??(capture_mode==='full'&&traversal_mode==='single'&&!explicitNodes?2:3);
  return {module_version,capture_mode,traversal_mode};
}
export function setModes(m){
  $('capture-mode').value=m?.capture_mode||'full';$('traversal-mode').value=m?.traversal_mode||'single';
  const legacy=!!m&&m.module_version!==3;
  legacyDraft=legacy;
  $('capture-mode').disabled=legacy;$('traversal-mode').disabled=legacy;
  $('mode-legacy').hidden=!legacy;syncModes();
}
function syncModes(){
  const express=$('capture-mode').value==='express',sequence=$('traversal-mode').value==='sequence';
  $('sequence-help').hidden=!sequence;
  $('mission-form').querySelector('[type="submit"]').textContent=sequence?'Salvar missão em sequência':'Salvar missões por segmento';
  for(const input of document.querySelectorAll('[data-collection]')){
    const key=input.dataset.collection,lock=express&&(input.dataset.group==='media'||key==='wetness');
    if(key==='video'&&!legacyDraft){input.checked=true;input.disabled=true;delete input.dataset.beforeExpress;continue;}
    if(lock){if(input.dataset.beforeExpress===undefined)input.dataset.beforeExpress=String(input.checked);input.checked=key==='video';input.disabled=true;}
    else if(input.dataset.beforeExpress!==undefined){input.checked=input.dataset.beforeExpress==='true';delete input.dataset.beforeExpress;input.disabled=false;}
  }
  document.querySelectorAll('[data-move-step]').forEach(b=>b.hidden=!sequence);
}
export function initModes({state,captureContexts,renderContexts}){
  const box=document.createElement('fieldset');box.innerHTML=`<legend>Modo da missão</legend><div class="form-grid"><label class="field">Captura<select id="capture-mode"><option value="full">Completo — vídeo, fotos e condições</option><option value="express">Expresso — vídeo e sensores opcionais</option></select></label><label class="field">Percurso<select id="traversal-mode"><option value="single">Individual — uma missão por segmento</option><option value="sequence">Sequência — um vídeo para segmentos conectados</option></select></label></div><p id="sequence-help" class="muted" hidden>A ordem abaixo define o percurso. Ajuste também A → B / B → A. O fim de cada etapa deve coincidir com o início da seguinte nos nós do Mapa. As passagens serão marcadas durante a filmagem.</p><p id="mode-legacy" class="muted" hidden>Este rascunho mantém seu formato original. Use Novo rascunho para escolher outro modo.</p>`;
  $('mission-form').querySelector('fieldset').before(box);
  document.addEventListener('collection-rendered',event=>setModes(event.detail));
  for(const id of ['capture-mode','traversal-mode'])$(id).onchange=()=>{state.dirty=true;captureContexts();renderContexts();syncModes();if($('traversal-mode').value==='sequence')$('contexts').parentElement.open=true;};
  $('contexts').addEventListener('click',event=>{
    const b=event.target.closest('[data-move-step]');if(!b)return;
    captureContexts();const ids=[...state.selected],i=ids.indexOf(b.dataset.id),j=i+Number(b.dataset.moveStep);
    if(i<0||j<0||j>=ids.length)return;[ids[i],ids[j]]=[ids[j],ids[i]];state.selected=new Set(ids);state.dirty=true;renderContexts();
  });
  document.addEventListener('click',async event=>{
    const b=event.target.closest('[data-play-window]');if(!b)return;
    const video=[...document.querySelectorAll('[data-evidence-video]')].find(v=>v.dataset.evidenceVideo===b.dataset.playWindow);if(!video)return;
    const start=Number(b.dataset.start)/1000,end=Number(b.dataset.end)/1000;
    if(video.windowStop)video.removeEventListener('timeupdate',video.windowStop);
    if(video.windowFrame!==undefined)video.cancelVideoFrameCallback?.(video.windowFrame);
    const stop=()=>{video.pause();video.removeEventListener('timeupdate',video.windowStop);if(video.windowFrame!==undefined)video.cancelVideoFrameCallback?.(video.windowFrame);video.currentTime=Math.max(start,end-.05);};
    video.windowStop=()=>{if(video.currentTime>=end)stop();};
    const frame=(_,meta)=>{if(meta.mediaTime>=end){stop();return;}video.windowFrame=video.requestVideoFrameCallback(frame);};
    if(video.requestVideoFrameCallback)video.windowFrame=video.requestVideoFrameCallback(frame);
    video.addEventListener('timeupdate',video.windowStop);video.currentTime=start;
    try{await video.play();}catch{b.textContent='Use o controle de reprodução do vídeo';}
  });
  setModes();
}
export function stepButtons(s,i,n){const hidden=$('traversal-mode')?.value!=='sequence'?'hidden':'';return `<div class="actions"><button type="button" ${hidden} data-move-step="-1" data-id="${E(s.id)}" ${i===0?'disabled':''}>↑ Antecipar etapa</button><button type="button" ${hidden} data-move-step="1" data-id="${E(s.id)}" ${i===n-1?'disabled':''}>↓ Adiar etapa</button></div>`;}
export function guideLinks(m){return m.segments.map((s,i)=>`<a class="button" href="/mission-guide/${E(m.id)}/detail?step=${i}" target="_blank" rel="noopener">${m.segments.length>1?`${i+1}. `:''}Mapa do segmento ${E(s.number)} ↗</a>`).join('');}
export function windowHTML(e,mediaId){
  const w=e.evidence.video_intervals?.find(w=>w.media_id===mediaId);if(!w)return '';
  const fmt=ms=>(ms/1000).toLocaleString('pt-BR',{maximumFractionDigits:3});
  return `<p class="callout">${E(modeCaption(e.evidence))}<br>Etapa ${e.step_index+1}: ${fmt(w.start_ms)} s a ${fmt(w.end_ms)} s do vídeo original. A análise usa apenas este intervalo.</p><button type="button" data-play-window="${E(mediaId)}" data-start="${w.start_ms}" data-end="${w.end_ms}">Reproduzir este segmento</button>`;
}
