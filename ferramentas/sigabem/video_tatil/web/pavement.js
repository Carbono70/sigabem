const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
let generation=0;
export function renderPavement(data,callbacks){
 const generationId=++generation;
 let host=document.getElementById('automatic-pavement');if(!host){host=document.createElement('section');host.id='automatic-pavement';document.getElementById('source').after(host);}
 const {api,onUpdate,onFrame}=callbacks,prediction=data.automatic;
 host.innerHTML='<h2>Resumo automático do vídeo</h2><p>Modelo visual neste computador, sem envio de imagens e sem consumo de tokens de API. Examine os recortes: eles devem mostrar o piso em que as placas estão inseridas. Podem incluir materiais laterais, vegetação ou água.</p><button id="identify-pavement">'+(prediction?'Atualizar / recuperar sugestões':'Identificar pavimento no vídeo')+'</button><p id="automatic-status" role="status"></p><div id="automatic-results"></div>';
 const status=host.querySelector('#automatic-status'),button=host.querySelector('#identify-pavement');
 async function refresh(){const latest=await api('/api/floor/'+data.id);if(generationId!==generation)return;onUpdate(latest);renderPavement(latest,callbacks);}
 async function poll(){try{const job=await api('/api/pavement/status');if(generationId!==generation)return;if(!job||job.video_id!==data.id){button.disabled=false;return;}if(job.status==='running'){button.disabled=true;status.textContent=`${job.stage} · ${Math.round(job.progress*100)}%`;setTimeout(poll,1500);}else if(job.status==='error'){button.disabled=false;status.textContent=job.error;}else await refresh();}catch(e){button.disabled=false;status.textContent=e.message;}}
 button.onclick=async()=>{button.disabled=true;try{await api('/api/floor/'+data.id+'/automatic',{});poll();}catch(e){button.disabled=false;status.textContent=e.message;}};
 if(!prediction){document.getElementById('frame-gallery').textContent='Você pode escolher um instante manualmente abaixo ou gerar sugestões na aba Vídeo inteiro.';poll();return;}
 const result=host.querySelector('#automatic-results');
 result.innerHTML=`<p><strong>Síntese dos recortes: ${esc(data.materials[prediction.suggested_material])}</strong> · ${prediction.samples} quadros amostrados · ${prediction.processing_seconds.toFixed(1)} s de processamento.</p><p>Esta síntese ainda não é uma classificação confirmada do segmento. Materiais diferentes podem pertencer às laterais, e não indicar mudança do caminho.</p><details><summary>Método e limites</summary><p>${esc(prediction.engine)} · ${esc(prediction.algorithm)}</p><ul>${prediction.limitations.map(t=>`<li>${esc(t)}</li>`).join('')}</ul></details><h3>Quadros para conferência</h3><p>Escolha um instante para abrir sua ficha. Os recortes esquerdo e direito pertencem ao mesmo quadro; não são avaliações separadas.</p><div class="pavement-cards">${[...new Set(prediction.crops.map(c=>c.seconds))].map(seconds=>{
 const crops=prediction.crops.filter(c=>c.seconds===seconds);
 const previous=[...data.review.observations].reverse().find(r=>r.seconds===seconds);
 return `<article><h4>${seconds.toFixed(2)} s</h4><div class="crop-pair">${crops.map(c=>`<figure data-crop="${esc(c.id)}"><img src="/floor-crop/${data.id}/${c.crop}" alt="Recorte ${c.side==='left'?'esquerdo':'direito'} do quadro em ${seconds} segundos" loading="lazy"><figcaption>${c.side==='left'?'Esquerda':'Direita'}: ${esc(data.materials[c.suggested_material])}</figcaption></figure>`).join('')}</div><p>${previous?'Avaliação salva para este quadro.':'Ainda sem avaliação salva.'}</p><button data-frame="${seconds}">Avaliar este quadro</button></article>`;
 }).join('')}</div>`;
 const gallery=document.getElementById('frame-gallery');gallery.replaceChildren();const heading=result.querySelector('h3');while(heading?.nextSibling)gallery.append(heading.nextSibling);if(heading)gallery.prepend(heading);
 for(const b of gallery.querySelectorAll('[data-frame]'))b.onclick=()=>onFrame(Number(b.dataset.frame)).catch(e=>{status.textContent=e.message;});
}
