/* Localities live as non-geometric source records; doors and outlines keep their IDs. */
'use strict';
const LocalityRecords = (() => {
  const type = 'locality_record';
  const types = {building:'Edificação',structure:'Estrutura',area:'Área',unit_establishment:'Unidade ou estabelecimento'};
  function rows(all) { return [...all.values()].filter(e=>!e.deleted && e.kind==='source' && e.data.type===type).sort((a,b)=>a.data.name.localeCompare(b.data.name,'pt-BR')); }
  function editable(e) { return e?.kind==='source' && e.data.type===type && e.data.schema_version===1; }
  function updateDescription(e,value) {
    if(!editable(e) || typeof value!=='string' || value.length>6000) throw new Error('Descrição de localidade inválida.');
    return {...structuredClone(e.data),description:value.trim(),description_review:'edited_by_user'};
  }
  return {type,types,rows,editable,updateDescription};
})();

async function showLocalities(selectedId) {
  await refresh();
  const records=LocalityRecords.rows(entities);
  if(!records.length) return toast('Nenhuma localidade cadastrada.');
  const options=records.map(e=>{const parent=entities.get(e.data.building_locality_id || e.data.parent_locality_id);return `<option value="${esc(e.id)}" ${e.id===selectedId?'selected':''}>${esc(e.data.name)}${parent?' · '+esc(parent.data.name):''}${e.data.review_status==='pending'?' — pendente':''}</option>`;}).join('');
  const r=await modal('Localidades do mapa',`<p>${records.length} localidades cadastradas. Unidades, descrições e acessos são independentes dos contornos.</p><label class="field"><span>Localidade</span><select name="locality">${options}</select></label>`,[['cancel','Fechar'],['open','Abrir ficha','primary']]);
  if(r.action==='open') await showLocalityRecord(r.values.locality);
}
async function showLocalityRecord(id) {
  const e=entities.get(id);
  if(!LocalityRecords.editable(e)) return toast('Localidade não disponível.',true);
  const d=e.data,parent=entities.get(d.building_locality_id || d.parent_locality_id);
  const links=byKind('relation').filter(r=>r.data.type==='access_service' && r.data.to===id);
  const children=LocalityRecords.rows(entities).filter(c=>c.data.building_locality_id===id || c.data.parent_locality_id===id);
  const accesses=links.map(r=>entities.get(r.data.from)).filter(Boolean);
  const accessLabels=links.map(r=>{const a=entities.get(r.data.from);return a?`<p>${esc(a.data.name || a.id)}${r.data.review_status==='pending'?' — atendimento pendente de confirmação':''}</p>`:'';}).join('');
  const evidence=(d.evidence?.sources||[]).filter(s=>typeof s.url==='string' && /^https?:\/\//.test(s.url));
  const r=await modal(d.name,`<p><b>${esc(LocalityRecords.types[d.locality_type]||d.locality_type)}</b>${parent?' · '+esc(parent.data.name):''}</p>${d.review_status==='pending'?'<div class="notice warn">Pendente de confirmação. Esta ficha não foi aprovada como destino.</div>':''}<p>${esc(d.floor?'Pavimento: '+d.floor:'Pavimento não informado')}${d.room?' · Sala: '+esc(d.room):''}</p><label class="field"><span>Descrição</span><textarea name="description" rows="5" maxlength="6000">${esc(d.description)}</textarea></label><p class="mini">${d.description_review==='draft_from_sources'?'Descrição proposta com base nas referências; pode ser revisada.':''}</p><h4>Acessos que atendem</h4>${accesses.length?accessLabels:'<p>Atendimento pendente de identificação do ponto.</p>'}${d.access_note?'<p class="mini">'+esc(d.access_note)+'</p>':''}${children.length?'<h4>Localidades associadas</h4><ul>'+children.map(c=>'<li>'+esc(c.data.name)+'</li>').join('')+'</ul>':''}${d.review_notes?'<p class="mini">'+esc(d.review_notes)+'</p>':''}${evidence.length?'<details><summary>Fontes da descrição e do cadastro</summary>'+evidence.map(s=>`<p><a href="${esc(s.url)}" target="_blank" rel="noopener noreferrer">${esc(s.title||s.url)}</a></p>`).join('')+'</details>':''}`, [['cancel','Voltar'],['map','Ver no mapa'],['save','Salvar descrição','primary']]);
  if(r.action==='save') {
    // Use the revision captured when opening the form; never overwrite a concurrent edit.
    await commit([{id:e.id,expected_rev:e.rev,data:LocalityRecords.updateDescription(e,r.values.description)}],'Editar descrição da localidade '+d.name);
    toast('Descrição salva.');
    return showLocalities(id);
  }
  if(r.action==='map') {
    const target=[...(d.representation_ids||[]),...(parent?.data.representation_ids||[]),...accesses.map(a=>a.id)].find(x=>entities.get(x)?.data.geometry);
    if(target) { selection=[target];searchFocus=target;renderMap();selectChanged();const feature=source.getFeatureById(target);if(feature) view.fit(feature.getGeometry().getExtent(),{maxZoom:20,padding:[80,80,80,80],duration:300}); }
    else toast('Localidade sem representação espacial própria; consulte a edificação associada.');
    return;
  }
  return showLocalities(id);
}
if(typeof document!=='undefined') {
  const button=document.createElement('button');button.id='localities-btn';button.textContent='Localidades';button.title='Localidades, unidades associadas e descrições';
  document.getElementById('search-btn').after(button);
  button.onclick=()=>showLocalities().catch(e=>toast(e.message,true));
}
