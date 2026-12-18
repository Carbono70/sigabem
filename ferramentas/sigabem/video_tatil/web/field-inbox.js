const E=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));

export function createFieldInbox(root,{token,onReceived=async()=>{},onVideo,onOpen}={}){
  let files=[],pending=[],busy=false;
  root.classList.add('field-inbox');
  root.innerHTML=`<div class="inbox-heading"><div><h2>Arquivos de campo</h2><p>Leia os retornos diretamente da pasta padrão. Os originais permanecem preservados.</p></div><button type="button" data-refresh>Atualizar pasta</button></div><p class="inbox-directory"></p><div class="inbox-list"></div><div class="inbox-actions"><button type="button" data-prepare>Conferir selecionados</button><label class="inbox-file">Escolher ZIPs de outra pasta<input type="file" accept=".zip" multiple></label></div><p class="inbox-status" role="status"></p><div class="inbox-preview"></div>`;
  const q=s=>root.querySelector(s),status=text=>q('.inbox-status').textContent=text;
  async function request(path,data){
    const binary=data instanceof Blob;
    const response=await fetch(path,{method:data===undefined?'GET':'POST',headers:{'X-Local-Token':token(),...(data!==undefined&&!binary?{'Content-Type':'application/json'}:{})},body:data===undefined?undefined:binary?data:JSON.stringify(data)});
    const result=await response.json();if(!response.ok)throw Error(result.error||'Não foi possível ler o arquivo.');return result;
  }
  function controls(){for(const e of root.querySelectorAll('button,input'))e.disabled=busy;}
  async function run(fn){if(busy)return;busy=true;controls();try{await fn();}catch(e){status(e.message);}finally{busy=false;controls();}}
  function renderFiles(){
    q('.inbox-list').innerHTML=files.length?files.map((f,i)=>`<div class="inbox-row">${f.kind==='results'?`<input type="checkbox" data-file="${i}" aria-label="Selecionar ${E(f.name)}" ${!f.error&&!f.received&&!f.possible_copy?'checked':''}>`:''}<div><strong>${f.segments?'Segmento '+E(f.segments.join(', ')):E(f.name)}</strong><small>${E(f.name)} · ${(f.bytes/1e6).toFixed(1)} MB</small><small>${E(f.error||(f.received?'Execução já recebida; reimportações são conferidas.':f.possible_copy?'Possível cópia de outra linha; confira antes de importar.':f.kind==='results'?'Retorno do Assistente de Campo':'Vídeo avulso'))}</small></div>${f.received&&f.execution_ids?.length===1?`<button type="button" data-open="${E(f.execution_ids[0])}">Abrir coleta</button>`:f.kind==='video'?`<button type="button" data-video="${i}">Usar vídeo</button>`:''}</div>`).join(''):'<p>Nenhum ZIP de resultados ou vídeo encontrado nesta pasta.</p>';
  }
  function renderPending(){
    q('.inbox-preview').innerHTML=pending.length?`<h3>Conferência dos retornos</h3>${pending.map(p=>`<div class="inbox-result"><strong>${E(p.name)}</strong><p>${E(p.status)}</p>${p.preview?p.preview.executions.map(e=>`<p>Segmento ${E(e.segment_number)} · ${e.media_count} mídias${e.duplicate?' · já recebido':''}${e.warnings.length?'<br>'+e.warnings.map(E).join('<br>'):''}${p.done?`<br><button type="button" data-open="${E(e.id)}">Abrir coleta e analisar vídeo</button>`:''}</p>`).join(''):''}</div>`).join('')}${pending.some(p=>p.preview&&!p.done)?'<button type="button" data-receive>Receber os arquivos válidos</button>':''}`:'';
    controls();
  }
  async function refresh(){
    const data=await request('/api/field-inbox');files=data.files;
    q('.inbox-directory').textContent=data.directory;renderFiles();controls();
    if(!data.exists)status('Crie a pasta indicada e coloque nela os ZIPs retornados pelo Assistente de Campo.');
    else status(`${files.length} arquivo(s) na pasta. Confira os selecionados para receber as coletas.`);
  }
  async function prepare(items){
    pending=items.map(item=>({name:item.name,status:'Aguardando conferência',item}));renderPending();
    for(const p of pending){
      status('Conferindo '+p.name+'…');p.status='Conferindo integridade, missão e mídias…';renderPending();
      try{p.preview=await request(p.item instanceof Blob?'/api/missions/returns/upload':'/api/field-inbox/preview',p.item instanceof Blob?p.item:{name:p.item.name,revision:p.item.revision});p.status=`Pronto: ${p.preview.new} nova(s), ${p.preview.duplicates} já recebida(s).`;}
      catch(e){p.status=e.message;}
      renderPending();
    }
    status('Conferência concluída. Receba os arquivos válidos para abrir fotos e vídeos.');
  }
  root.addEventListener('click',event=>{
    const b=event.target.closest('button');if(!b)return;
    if(b.hasAttribute('data-open')){if(onOpen)onOpen(b.dataset.open);else location.href='/missions?execution='+encodeURIComponent(b.dataset.open);return;}
    run(async()=>{
      if(b.hasAttribute('data-refresh'))await refresh();
      if(b.hasAttribute('data-prepare')){
        const selected=[...root.querySelectorAll('[data-file]:checked')].map(e=>files[Number(e.dataset.file)]);
        if(!selected.length)throw Error('Selecione pelo menos um retorno da pasta.');await prepare(selected);
      }
      if(b.hasAttribute('data-video')){
        const f=files[Number(b.dataset.video)];
        if(!onVideo){location.href='/analysis?local='+encodeURIComponent(f.name);return;}
        status('Lendo '+f.name+'…');await onVideo(await request('/api/field-inbox/video',{name:f.name,revision:f.revision}));status('Vídeo selecionado. Confirme o segmento e a dimensão antes de analisar.');
      }
      if(b.hasAttribute('data-receive')){
        for(const p of pending.filter(p=>p.preview&&!p.done)){
          status('Recebendo '+p.name+'…');
          try{const r=await request('/api/missions/returns/receive',{upload_id:p.preview.upload_id});p.done=true;p.status=`Recebido: ${r.new} nova(s), ${r.duplicates} repetida(s).`;}
          catch(e){p.status=e.message;}renderPending();
        }
        await onReceived();await refresh();status('Arquivos válidos recebidos. Abra uma coleta abaixo para analisar seu vídeo.');
      }
    });
  });
  q('input[type=file]').addEventListener('change',event=>{const items=[...event.target.files];event.target.value='';if(items.length)run(()=>prepare(items));});
  return {refresh:()=>run(refresh),previewFiles:items=>run(()=>prepare(items)),selectVideo:name=>run(async()=>{
    const f=files.find(f=>f.name===name&&f.kind==='video');if(!f)throw Error('Vídeo não encontrado na pasta padrão.');
    await onVideo(await request('/api/field-inbox/video',{name:f.name,revision:f.revision}));
  })};
}
