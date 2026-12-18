'use strict';
const NavigationTextEditor={
  kinds:{locality:'Localidade',unit:'Unidade',access:'Acesso / porta'},
  reviews:{draft:'Rascunho',in_review:'Em revisão',approved:'Aprovado editorialmente'},
  async open(targetId=null,back=null){
    await refresh();const catalog=await request('/api/navigation-texts');
    let chosen=null;
    const options=Object.fromEntries(catalog.targets.map(t=>[t.id,this.kinds[t.type]+' — '+t.name]));
    if(targetId&&!options[targetId])return toast('Alvo não disponível no catálogo de orientações.',true);
    const pending=modal('Orientações de partida e chegada',
      '<p>Textos da localidade/unidade e textos da porta têm escopos diferentes. Uma orientação do acesso pode atender várias localidades; não substitui a orientação interna de cada uma. Partida não é chegada invertida.</p>'+
      LE.select('text_target','Escopo / alvo',targetId||'',options,'Escolha um alvo')+'<div id="navigation-text-list"></div>',
      [['cancel','Voltar'],['departure','Nova partida'],['arrival','Nova chegada'],['entry','Nova entrada / interno']]);
    const render=()=>{
      const target=catalog.targets.find(t=>t.id===document.querySelector('[name=text_target]').value),area=$('navigation-text-list');
      for(const action of ['departure','arrival','entry'])document.querySelector(`#modal-actions [data-value=${action}]`).disabled=!target;
      if(!target){area.innerHTML='<p>Escolha uma localidade, unidade ou acesso. Nenhum texto será gerado automaticamente.</p>';return;}
      const entries=catalog.entries.filter(e=>e.data.record.target_id===target.id);
      area.innerHTML=`<p><strong>${esc(this.kinds[target.type])}: ${esc(target.name)}</strong><br><small>${esc(target.id)}</small></p>`+
        (target.type==='access'?'<p>Este texto pertence à porta e pode afetar todas as localidades atendidas: '+esc(target.served_locality_ids.map(id=>catalog.targets.find(t=>t.id===id)?.name||id).join(', ')||'nenhuma associação registrada')+'.</p>':'<p>Textos do acesso são mantidos separadamente. Não serão copiados ou herdados automaticamente.</p>')+
        target.issues.map(x=>`<p class="notice warn">${esc(x)}</p>`).join('')+
        entries.map(e=>{const r=e.data.record;return `<div class="list-card"><h4>${esc(catalog.purposes[r.purpose]||r.purpose)} · ${esc(this.reviews[r.review_status])}</h4><p>${esc(r.text.slice(0,250))}${r.text.length>250?'…':''}</p><p class="mini">Texto r${r.revision} · cadastro r${e.rev} · conferência factual: ${esc(r.fact_check_status)}<br>${esc(r.id)}</p>${e.runtime_status.issues.map(x=>`<p>${esc(x)}</p>`).join('')}${catalog.purposes[r.purpose]?`<button type="button" data-navigation-text="${esc(e.id)}">Ler / editar este texto</button>`:'<p>Descrição geral preservada; edite-a no cadastro correspondente.</p>'}</div>`;}).join('')+
        (target.legacy_arrival_description?'<details><summary>Chegada legada preservada</summary><p>'+esc(target.legacy_arrival_description)+'</p><p>Campo original conservado; sua edição continua no atendimento do acesso. Não é copiado para um segundo registro.</p></details>':'');
      area.querySelectorAll('[data-navigation-text]').forEach(b=>b.onclick=()=>{chosen=b.dataset.navigationText;$('modal').close();});
    };
    document.querySelector('[name=text_target]').onchange=render;render();
    const r=await pending;
    if(chosen)return this.edit(catalog,chosen,null,null,back);
    if(['departure','arrival','entry'].includes(r.action)){
      const t=catalog.targets.find(t=>t.id===r.values.text_target);if(t)return this.edit(catalog,null,t,{departure:'exit_guidance',arrival:'arrival_guidance',entry:'entry_guidance'}[r.action],back);
    }
    return back?showLocalityRecord(back):showLocalities();
  },
  async edit(catalog,id,target,purpose,back,pendingValues=null){
    const e=catalog.entries.find(e=>e.id===id),old=e?.data.record;
    target=target||catalog.targets.find(t=>t.id===old.target_id);
    const d=old||{target_id:target.id,target_type:target.type,purpose,support_profile:'visual',text:'',orientation_basis:'not_specified',conditions:[],source_refs:[],review_notes:[],evidence_refs:[]};
    const initial=(key,value)=>pendingValues?.[key]??value;
    const r=await modal((catalog.purposes[d.purpose]||d.purpose)+' — '+target.name,
      `<p><strong>Escopo: ${esc(this.kinds[target.type])}</strong><br>${esc(target.id)}</p><p>Salvar conserva a identidade e a origem do registro, cria nova revisão e volta a rascunho. Mudança de conteúdo exige nova conferência factual. Não aprova caminhada nem gera áudio.</p>`+
      `<label class="field"><span>Texto de orientação</span><textarea name="guidance_text" rows="7" maxlength="12000">${esc(initial('guidance_text',d.text))}</textarea></label>`+
      (d.purpose==='arrival_guidance'?`<label class="field"><span>Aviso de aproximação — antes de percorrer o trecho final (opcional)</span><textarea name="approach_text" rows="4" maxlength="12000">${esc(initial('approach_text',d.approach_guidance?.text||''))}</textarea></label><p class="mini">O aviso antecipa piso, aclive e condições do acesso. A mensagem principal de chegada é emitida depois da confirmação final. Alterar o aviso volta a rascunho e exige nova aprovação antes de gerar o roteiro.</p>`:'')+
      LE.input('orientation_basis','Ponto de observação / sentido (descreva explicitamente)',initial('orientation_basis',d.orientation_basis==='not_specified'?'':d.orientation_basis),1000)+
      LE.select('support_profile','Perfil de apoio',initial('support_profile',d.support_profile),{visual:'Visual',general:'Geral',mobility:'Mobilidade',circulation:'Circulação'})+
      (target.type!=='access'?LE.select('applicable_access_id','Aplicar somente pelo acesso escolhido (opcional)',initial('applicable_access_id',d.applicable_access_id||''),Object.fromEntries(target.access_ids.map(id=>[id,catalog.targets.find(t=>t.id===id)?.name||id])),'Qualquer acesso da localidade — conferir se o texto é geral'):'')+
      '<p class="mini">Exemplos de contexto: de frente para a porta ao entrar; saindo da edificação; ponto externo identificado. Sem contexto conhecido, deixe o campo vazio; continuará pendente.</p>'+
      `<label class="field"><span>Nova evidência / fonte (acrescentada sem apagar as anteriores)</span><textarea name="new_evidence" rows="2">${esc(initial('new_evidence',''))}</textarea></label>`+
      LE.input('actor','Responsável pela edição',initial('actor',''),300)+
      `<label class="check-field"><input type="checkbox" name="recheck_target" ${pendingValues?.recheck_target?'checked':''}>Reconferi o cadastro atual deste alvo (r${target.rev}); atualizar o vínculo de revisão.</label>`+
      `<details><summary>Condições e dependências explícitas</summary><p>Uma condição usa entity_id, entity_revision, field e expected. Preserve a diferença entre verdadeiro, falso e desconhecido. Não deduza condições do texto.</p><label class="field"><span>Condições (lista JSON)</span><textarea name="conditions" rows="5">${esc(initial('conditions',JSON.stringify(d.conditions,null,2)))}</textarea></label><label class="field"><span>Referências de dependência (lista JSON)</span><textarea name="source_refs" rows="4">${esc(initial('source_refs',JSON.stringify(d.source_refs,null,2)))}</textarea></label><label class="field"><span>Notas de revisão (lista JSON)</span><textarea name="review_notes" rows="4">${esc(initial('review_notes',JSON.stringify(d.review_notes,null,2)))}</textarea></label></details>`+
      `<details><summary>Origem, evidências e estados preservados</summary><pre class="json-view">${esc(JSON.stringify({id:old?.id,revision:old?.revision,review_status:old?.review_status,fact_check_status:old?.fact_check_status,evidence_refs:d.evidence_refs,created_at:old?.created_at,source_refs:d.source_refs},null,2))}</pre></details>`,
      [['cancel','Voltar'],['save','Salvar rascunho','primary']]);
    if(r.action!=='save')return this.open(target.id,back);
    try{
      const v=r.values,record={target_id:d.target_id,target_type:d.target_type,purpose:d.purpose,text:v.guidance_text,orientation_basis:v.orientation_basis.trim()||'not_specified',support_profile:v.support_profile,applicable_access_id:target.type==='access'?d.applicable_access_id||null:v.applicable_access_id||null};
      if(d.purpose==='arrival_guidance')record.approach_text=v.approach_text||'';
      for(const key of ['conditions','source_refs','review_notes']){record[key]=JSON.parse(v[key]);if(!Array.isArray(record[key]))throw Error(key+' deve ser uma lista JSON.');}
      const prepared=await request('/api/navigation-texts/prepare',{id,expected_rev:e?.rev||0,expected_record_revision:old?.revision,expected_project_revision:catalog.project_revision,actor:v.actor,record,new_evidence:v.new_evidence,recheck_target:v.recheck_target});
      if(prepared.changes.length)await commit(prepared.changes,'Editar orientação de '+target.name,{expected_project_revision:prepared.project_revision});
      return this.open(target.id,back);
    }catch(error){toast(error.message,true);return this.edit(catalog,id,target,purpose,back,r.values);}
  }
};
