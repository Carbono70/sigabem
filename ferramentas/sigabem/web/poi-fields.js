(function(root){
 const categories={entrada_saida:'Entrada / acesso / saída',rampa_travessia:'Rebaixamento de calçada',vaga_pcd:'Vaga PCD',inicio_fim_rampa:'Início / fim de rampa de circulação',inicio_fim_escada:'Início / fim de escada',paisagem:'Paisagem / monumento'};
 const isPoint=e=>e?.kind==='feature'&&e.data?.type==='point'&&e.data.geometry?.type==='Point'&&e.data.symbol!=='tactile_alert';
 const display=d=>d.display_name??d.short_name??d.name??'';
 const full=d=>d.full_name??d.name??display(d);
 const selected=d=>[...new Set([...(Array.isArray(d.categories)?d.categories:[]),...(d.symbol==='ramp_trapezoid'?['rampa_travessia']:d.symbol==='parking_pcd'?['vaga_pcd']:[])])];
 function defaults(d){if(d.type==='point'&&d.symbol!=='tactile_alert'){/* Unknown is retained until explicitly classified. */}return d}
 function apply(d,name,value){
  if(name.startsWith('poi_category:')){
   const key=name.slice(13);if(!Object.hasOwn(categories,key))throw Error('Categoria inválida.');
   const list=new Set(selected(d));value?list.add(key):list.delete(key);
   if(value&&key==='rampa_travessia')list.delete('vaga_pcd');
   if(value&&key==='vaga_pcd')list.delete('rampa_travessia');
   d.categories=[...list];
   if(list.has('rampa_travessia'))d.symbol='ramp_trapezoid';
   else if(list.has('vaga_pcd'))d.symbol='parking_pcd';
   else if(['ramp_trapezoid','parking_pcd'].includes(d.symbol))delete d.symbol;
  }else if(['poi_active','poi_destination','poi_reference'].includes(name)){
   if(value==='')delete d[name];else d[name]=value==='true';
  }else if(['wheelchair_accessible','tactile_paving','display_name','full_name','description'].includes(name))d[name]=value;
  else return false;
  return true;
 }
 function html(d,{field,esc,checkbox,paletteOptions}){
  const pick=(title,name,value,options)=>`<label class="field"><span>${title}</span><select name="${name}">${paletteOptions(options,value)}</select></label>`;
  const access=v=>v===true?'yes':v===false?'no':v||'unknown';
  const binary=v=>typeof v==='boolean'?String(v):'';
  return `<div class="property-section"><h4>Ponto de interesse</h4><p>Vínculo de navegação: ${esc(d.navigation_node_id||'não definido')}</p><button type="button" id="link-poi-node">Vincular acesso ao grafo…</button>${field('Nome exibível (no mapa)','display_name',display(d))}${field('Nome completo (ao passar o mouse)','full_name',full(d))}<label class="field"><span>Descrição (ao selecionar)</span><textarea name="description" rows="4">${esc(d.description??d.notes??'')}</textarea></label><h4>Categorias</h4>${Object.entries(categories).map(([key,label])=>checkbox('poi_category:'+key,label,selected(d).includes(key))).join('')}${selected(d).filter(k=>!Object.hasOwn(categories,k)).length?`<p class="property-hint">Categorias anteriores preservadas: ${esc(selected(d).filter(k=>!Object.hasOwn(categories,k)).join(', '))}</p>`:''}${pick('Acesso cadeira de rodas','wheelchair_accessible',access(d.wheelchair_accessible??d.acessivel),[['unknown','Não informado'],['yes','Sim'],['no','Não']])}${pick('Acesso piso tátil','tactile_paving',access(d.tactile_paving??d.piso_tatil),[['unknown','Não informado'],['yes','Sim'],['no','Não']])}${pick('Status','poi_active',binary(d.poi_active),[['','Não informado'],['true','Ativo / aberto'],['false','Inativo / fechado']])}${pick('Destino / origem','poi_destination',binary(d.poi_destination),[['','Não informado'],['true','Sim'],['false','Não']])}${pick('Ponto de referência','poi_reference',binary(d.poi_reference),[['','Não informado'],['true','Sim'],['false','Não']])}<p class="property-hint">Destino/origem e referência são independentes: um ponto pode ser ambos. Status, destino e referência são binários; “Não informado” preserva a ausência de classificação nos pontos antigos. O status fechado não apaga nem oculta o ponto. As categorias de rebaixamento de calçada e vaga PCD usam seus ícones próprios.</p></div>`;
 }
 function color(d){
  if(d.poi_active===false)return '#888888';
  if(d.poi_destination===true)return '#111111';
  if(d.poi_reference===true||selected(d).includes('paisagem'))return '#168b75';
  return d.style?.color||(d.symbol==='ramp_trapezoid'?'#FFD400':d.symbol==='parking_pcd'?'#1765a8':'#111111');
 }
 const help=`<h3>Pontos de interesse</h3><p>Incluem entradas/acessos/saídas, rebaixamentos de calçada, vagas PCD, início/fim de rampas de circulação, início/fim de escadas e paisagens/monumentos. A categoria descreve o que o ponto é. Destino/origem e ponto de referência descrevem sua função e são atributos Sim/Não independentes: uma estátua ou árvore especial pode ser referência e também local de encontro. O status informa sua disponibilidade. Acessibilidade para cadeira de rodas e piso tátil são registradas separadamente. Todos têm os mesmos campos. Rebaixamentos de calçada usam trapézios, vagas PCD usam o símbolo de acessibilidade e os demais pontos usam losangos.</p><p><b>Rebaixamento de calçada:</b> dá acesso à rua, com ou sem faixa de pedestre. <b>Rampa de circulação:</b> as demais rampas. O vínculo com uma faixa não é requisito para classificar uma rampa como de travessia. A categoria do ponto não reclassifica automaticamente os segmentos.</p><h3>Cores dos pontos (ordem de prioridade)</h3><ol><li>Inativo / fechado: cinza, inclusive paisagens, destinos e ícones especiais.</li><li>Destino/origem não marcado como inativo: preto, mesmo quando também for paisagem ou referência.</li><li>Referência ou paisagem não marcada como inativa, sem ser destino/origem: verde.</li><li>Demais pontos: cor escolhida em Aparência.</li></ol><p>Uma entrada fechada continua sendo entrada e pode manter Destino/origem = Sim, mas aparece cinza. Fechar o ponto não apaga seus atributos, fotos ou geometria. Esse cadastro sinaliza a indisponibilidade; não modifica os segmentos nem calcula ou bloqueia trajetórias automaticamente. Status não informado não bloqueia a cor de destino, referência ou paisagem. Isso não preenche o status nem confirma que o local esteja aberto. Se destino não estiver informado, a regra de referência/paisagem pode usar verde, sem preencher esse atributo. Campos antigos sem classificação continuam como “Não informado”, sem inferir valores a partir da cor. As cores de Ajustes prevalecem temporariamente. O nome exibível aparece no mapa; o nome completo ao passar o mouse; a descrição ao selecionar. A lista em Mais opções → Pontos de interesse inclui também vagas PCD e trapézios, sem duplicar registros ou mudar sua camada.</p>`;
 root.PoiFields={categories,isPoint,display,full,selected,defaults,apply,html,color,help};if(typeof module!=='undefined')module.exports=root.PoiFields;
})(typeof window==='undefined'?globalThis:window);
