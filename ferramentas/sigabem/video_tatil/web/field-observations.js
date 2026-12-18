// Presentation of field declarations. Never changes mission values or analysis settings.
const E=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const names={installation:'Instalação',tactile:'Presença de piso tátil',condition:'Conservação',wetness:'Condição de umidade',obstacles:'Obstáculos',obstacle_context:'Contexto do obstáculo',start_alert:'Alerta no início da caminhada',end_alert:'Alerta no final da caminhada',colour:'Cor informada',cleanliness:'Limpeza',joints:'Juntas',interruptions:'Interrupções na continuidade',tile_size_cm:'Dimensão da placa informada em campo',tile_size_source:'Origem da dimensão',directional_width:'Largura direcional',obstacle_distance:'Distância ao obstáculo',lrv_difference:'Diferença de LRV'};
const values={installation:{plates:'Placas',individual_reliefs:'Relevos avulsos'},tactile:{full:'Em todo o segmento',partial:'Em parte do segmento',no:'Ausente'},condition:{good:'Bom',regular:'Regular',bad:'Ruim',blocked:'Intransitável'},wetness:{dry:'Seco',damp:'Úmido',wet:'Molhado',mixed:'Misto'},obstacles:{yes:'Sim',no:'Não'},obstacle_context:{circulation:'Circulação',permanence:'Permanência'},start_alert:{present:'Presente',absent:'Ausente'},end_alert:{present:'Presente',absent:'Ausente'},cleanliness:{clean:'Limpo',partly_dirty:'Parcialmente sujo',very_dirty:'Muito sujo'},joints:{good:'Boas',irregular:'Irregulares',damaged:'Danificadas'},interruptions:{yes:'Sim',no:'Não'},tile_size_source:{mission:'Informada pela missão',measured:'Medida em campo',reported:'Informada por pessoa ou documento'}};
const categories={manhole:'Bueiro',drain:'Ralo',utility_cover:'Caixa ou tampa',missing_tile:'Placa faltante',incorrect_tile:'Placa incorreta',obstruction:'Obstrução',joint:'Junta',damage:'Dano',dirt:'Sujeira',other:'Outra ocorrência'};
export function observationRows(evidence){
  names.directional_colour='Cor dos direcionais';names.alert_colour='Cor dos alertas';names.context_confirmed='Contexto confirmado';values.context_confirmed={yes:'Sim',no:'Não'};
  return [...Object.entries(evidence.answers||{}).map(([key,value])=>[names[key]||key,value==='unknown'?'Não informado':key==='tile_size_cm'?`${value} cm`:values[key]?.[value]||value]),...Object.entries(evidence.measurements||{}).map(([key,v])=>[names[key]||key,`${v.value} ± ${v.uncertainty} ${v.unit} · ${v.method}`])];
}
export function tileSizeNotice(evidence,mission){
  const raw=evidence.answers?.tile_size_cm;if(typeof raw!=='string'||!/^\d+(?:\.\d+)?$/.test(raw))return '';
  const size=Number(raw);if(size<5||size>100)return '';
  const source=values.tile_size_source[evidence.answers.tile_size_source]||'Origem não informada';
  const differs=mission.tile_cm!=null&&size!==mission.tile_cm;
  return `<p class="${differs?'callout':'muted'}">Campo: ${E(raw)} cm · ${E(source)}. Missão: ${mission.tile_cm==null?'dimensão não informada':E(mission.tile_cm)+' cm'}.${differs?' Os valores divergem.':''} Confira a dimensão antes de processar; o valor da missão foi preservado.</p>`;
}
export function occurrencesHTML(execution){
  const occurrences=execution.evidence.occurrences||[];if(!occurrences.length)return '';
  const media=new Map(execution.media.map(m=>[m.id,m]));
  return `<details open><summary>Ocorrências localizadas (${occurrences.length})</summary>${occurrences.map((o,i)=>{
    const clip=media.get(o.media_id),timed=Number.isFinite(o.seconds)&&o.seconds>=0,photoIds=new Set(o.photo_ids||[]);
    if(clip&&clip.kind!=='video')photoIds.add(clip.id);
    const photos=[...photoIds].map(id=>media.get(id)).filter(m=>m&&m.kind!=='video');
    return `<div class="history-entry"><strong>Ocorrência ${i+1}${o.category?' · '+E(categories[o.category]||o.category):''}</strong><p>${E(o.description)}</p>${o.first_block!=null?`<p class="muted">Placas ${E(o.first_block)} a ${E(o.last_block??o.first_block)} · posição declarada em campo</p>`:''}${timed?`<p class="muted">Instante: ${E(o.seconds)} s${clip?.kind==='video'?' no clipe '+E(clip.file.split('/').at(-1)):''}</p>`:''}<div class="actions">${timed&&clip?.kind==='video'?`<button type="button" data-action="seek-occurrence" data-id="${E(clip.id)}" data-seconds="${o.seconds}">Ver no vídeo · ${E(o.seconds)} s</button>`:''}${photos.map((p,n)=>`<a class="button" target="_blank" rel="noopener" href="/mission-media/${encodeURIComponent(execution.id)}/${encodeURIComponent(p.id)}">Foto relacionada ${n+1}</a>`).join('')}</div></div>`;
  }).join('')}</details>`;
}

export async function seekOccurrence(video,seconds){
  if(!video||!Number.isFinite(seconds)||seconds<0)throw Error('Marcação de vídeo inválida.');
  video.scrollIntoView({block:'center',behavior:'smooth'});
  if(video.readyState<1)await new Promise((resolve,reject)=>{
    const done=error=>{clearTimeout(timer);video.removeEventListener('loadedmetadata',ready);video.removeEventListener('error',failed);error?reject(error):resolve();};
    const ready=()=>done(),failed=()=>done(Error('O navegador não conseguiu abrir este vídeo. Baixe o original para conferir o instante indicado.'));
    const timer=setTimeout(failed,8000);video.addEventListener('loadedmetadata',ready,{once:true});video.addEventListener('error',failed,{once:true});video.load();
  });
  if(Number.isFinite(video.duration)&&seconds>video.duration)throw Error('A marcação ultrapassa a duração deste vídeo. Confira a referência da ocorrência.');
  video.pause();video.currentTime=seconds;video.focus({preventScroll:true});
}
