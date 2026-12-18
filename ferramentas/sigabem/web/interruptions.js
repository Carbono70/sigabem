/* Inventory of interruptions: warning paving is independent of tactile routes. */
(function(root){
 const parent='rotas-tatil-interrupcoes',stairs='rotas-escada';
 const isLayer=l=>l?.data.purpose==='tactile_interruption';
 const isCurb=d=>d.type==='point'&&(d.symbol==='ramp_trapezoid'||d.categories?.includes('rampa_travessia'));
 const applies=(d,l)=>d.type==='route'||d.type==='interruption'||isLayer(l)||isCurb(d);
 const esc=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
 const select=(name,label,value)=>`<label class="field"><span>${label}</span><select name="${name}">${[['','Não informado'],['true','Sim'],['false','Não']].map(([v,t])=>`<option value="${v}" ${String(value??'')===v?'selected':''}>${t}</option>`).join('')}</select></label>`;
 function defaults(l,coordinate){return {type:'interruption',interruption_kind:l.data.interruption_kind,name:l.data.name,geometry:{type:'Point',coordinates:coordinate},style:{color:'#374955'}}}
 function html(d,records=[]){
  let body='';
  if(d.type==='route'){
   body='<p class="property-hint">A = primeiro vértice; B = último vértice, conforme as letras no mapa. Indo A → B: entrada A e saída B; no retorno: entrada B e saída A. Uma observação não confirma o outro extremo.</p>';
   const c=d.geometry?.coordinates;if(c?.length)body+=`<p class="property-hint">A: ${esc(c[0].join(', '))}<br>B: ${esc(c.at(-1).join(', '))}</p>`;
   for(const end of ['a','b'])body+=select('warning_tactile_paving_'+end,'Alerta tátil no extremo '+end.toUpperCase(),d['warning_tactile_paving_'+end])+`<label class="field"><span>Evidência / observação do extremo ${end.toUpperCase()}</span><textarea name="warning_tactile_paving_${end}_evidence">${esc(d['warning_tactile_paving_'+end+'_evidence'])}</textarea></label>`;
   if(d.warning_tactile_paving!=null)body+=`<p class="property-hint">Registro legado agregado: ${d.warning_tactile_paving?'Sim':'Não'}. Preservado; não documenta A e B separadamente.</p>`;
  }else{
   body=select('warning_tactile_paving','Alerta tátil nesta ocorrência pontual',d.warning_tactile_paving);
   const link=d.warning_tactile_paving_association||{},routes=[...records].filter(e=>!e.deleted&&e.kind==='feature'&&e.data.type==='route');
   body+=`<label class="field"><span>Percurso associado (vínculo físico explícito)</span><select name="warning_tactile_paving_segment_id"><option value="">Não informado</option>${routes.map(e=>`<option value="${esc(e.id)}" ${link.segment_id===e.id?'selected':''}>Segmento ${esc(e.data.number)} · ${esc(e.data.name||e.id)}</option>`).join('')}</select></label><label class="field"><span>Escopo no percurso</span><select name="warning_tactile_paving_scope">${[['occurrence','Somente esta ocorrência'],['A','Extremo A'],['B','Extremo B']].map(([v,t])=>`<option value="${v}" ${(link.scope||'occurrence')===v?'selected':''}>${t}</option>`).join('')}</select></label><p class="property-hint">Não associe por proximidade. O vínculo não confirma alerta em todo o percurso nem no outro extremo.</p>`;
   if(d.crosswalk_id)body+=`<p class="property-hint">Vínculo existente de rebaixamento: ${esc(d.crosswalk_id)} · extremo ${esc(d.crosswalk_endpoint)}. Preservado para avaliação da travessia.</p>`;
  }
  return `<div class="property-section"><h4>Sinalização tátil de alerta</h4>${body}<p class="property-hint">Alerta não significa piso direcional, acessibilidade ou conformidade. Não informado exige avaliação; não significa ausência e não bloqueia automaticamente o percurso.</p></div>`;
 }
 function apply(d,value,name='warning_tactile_paving'){
  if(name==='warning_tactile_paving_segment_id'){if(!value)delete d.warning_tactile_paving_association;else d.warning_tactile_paving_association={segment_id:value,scope:d.warning_tactile_paving_association?.scope||'occurrence'};return}
  if(name==='warning_tactile_paving_scope'){if(d.warning_tactile_paving_association)d.warning_tactile_paving_association.scope=value;else throw Error('Selecione primeiro o percurso associado.');return}
  if(name.endsWith('_evidence')){if(value.trim())d[name]=value;else delete d[name];return}
  if(value==='')delete d[name];else if(value==='true'||value==='false')d[name]=value==='true';else throw Error('Sinalização inválida.');
 }
 function split(a,b,original){
  const snapshot=Object.fromEntries(Object.entries(original).filter(([k])=>k.startsWith('warning_tactile_paving')));
  for(const d of [a,b]){for(const k of Object.keys(d))if(k.startsWith('warning_tactile_paving'))delete d[k];if(Object.keys(snapshot).length)d.warning_tactile_paving_provenance={operation:'split',original:structuredClone(snapshot)}}
  for(const suffix of ['', '_evidence']){const ak='warning_tactile_paving_a'+suffix,bk='warning_tactile_paving_b'+suffix;if(ak in original)a[ak]=structuredClone(original[ak]);if(bk in original)b[bk]=structuredClone(original[bk]);}
 }
 function join(d,a,b,i,j){
  for(const k of Object.keys(d))if(k.startsWith('warning_tactile_paving'))delete d[k];
  const originals=[a,b].map(x=>Object.fromEntries(Object.entries(x).filter(([k])=>k.startsWith('warning_tactile_paving'))));
  if(originals.some(x=>Object.keys(x).length))d.warning_tactile_paving_provenance={operation:'join',originals};
  const outer=i===0?[[b,1-j,'a'],[a,1,'b']]:[[a,0,'a'],[b,1-j,'b']];
  for(const [source,index,end]of outer)for(const suffix of ['', '_evidence']){const key='warning_tactile_paving_'+(index?'b':'a')+suffix;if(key in source)d['warning_tactile_paving_'+end+suffix]=structuredClone(source[key]);}
 }
 const help='<h3>Interrupções e alerta tátil</h3><p>Escadas são os próprios segmentos, sem duplicação. Degraus, obstáculos e rebaixamentos pontuais mantêm seu próprio registro. Nos segmentos, registre alerta por extremo; nas ocorrências pontuais, registre a sinalização da ocorrência. Cada controle tem Sim, Não e Não informado. Isso não cria alertas no desenho, não comprova acessibilidade e não altera o piso direcional.</p>';
 const endpointHelp='<p>Alerta por segmento: A e B são independentes (primeiro e último vértices). No retorno, trocam-se entrada e saída, sem trocar os dados. Nas ocorrências pontuais, use vínculo explícito ao percurso; nunca presuma associação por proximidade. Registros agregados antigos não preenchem extremos.</p>';
 root.Interruptions={parent,stairs,isLayer,applies,defaults,html,apply,split,join,help:help+endpointHelp};if(typeof module!=='undefined')module.exports=root.Interruptions;
})(typeof window==='undefined'?globalThis:window);
