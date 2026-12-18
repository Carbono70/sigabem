/* Explicit topology transactions. Geometry only locates candidates; callers approve intent. */
(function(root){
 const copy=structuredClone,dist=(a,b)=>Geo.distance(Geo.metric(a),Geo.metric(b));
 function split(entity,position,records,newId,nodeId){
  const e=copy(entity),d=e.data,c=d.geometry.coordinates,n=Geo.nearest(c,position),total=Geo.length(c);
  if(n.fraction*total<.05||(1-n.fraction)*total<.05)throw Error('Divisão muito próxima de um extremo.');
  let p=n.coordinate,left=[...c.slice(0,n.index+1),p],right=[p,...c.slice(n.index+1)],lc,rc;
  if(d.curve){const s=Geo.curveSplit(c[0],d.curve.control,c.at(-1),(n.index+n.t)/(c.length-1));p=s.point;lc={...d.curve,control:s.left};rc={...d.curve,control:s.right};left=Geo.curve(c[0],s.left,p);right=Geo.curve(p,s.right,c.at(-1))}
  const fraction=Geo.length(left)/(Geo.length(left)+Geo.length(right)),second=copy(e);second.id=newId;second.rev=0;delete second.created;delete second.updated;delete second.data.number;second.data.number_namespace=d.number_namespace||'route';second.data.parent_segment=e.id;
  (root.Interruptions||(typeof require==='function'?require('./interruptions'):null)).split(d,second.data,entity.data);
  const provenance={source_id:e.id,source_rev:e.rev,fraction,original_measurements:{}};
  for(const k of ['measured_length_m','tactile_block_count'])if(d[k]!=null){provenance.original_measurements[k]=d[k];delete d[k];delete second.data[k]}
  d.split_provenance={...copy(provenance),part:'A'};second.data.split_provenance={...copy(provenance),part:'B'};
  d.geometry.coordinates=left;d.nodeB=nodeId;second.data.geometry.coordinates=right;second.data.nodeA=nodeId;if(lc){d.curve=lc;second.data.curve=rc}
  const approval={status:'approved',scope:'topology_only',evidence:{kind:'editor_split',source_id:e.id,source_rev:e.rev}};
  d.connectivity_approvals={...d.connectivity_approvals,nodeB:copy(approval)};second.data.connectivity_approvals={...second.data.connectivity_approvals,nodeA:copy(approval)};
  const changes=[e,second,{id:nodeId,kind:'node',layer_id:null,rev:0,data:{...copy(records.get(nodeId)?.data||{}),coordinate:copy(p),connection_semantics:copy(records.get(nodeId)?.data.connection_semantics||{topology_role:'graph_connection',physical_reference:'none_declared',instruction_policy:'route_dependent',evidence:'Divisão técnica; não declara sinalização física.'})}}];
  for(const obj of records.values()){
   if(obj.deleted)continue;const data=obj.data;
   if(data.warning_tactile_paving_association?.segment_id===e.id){const update=changes.find(x=>x.id===obj.id)||copy(obj),link=update.data.warning_tactile_paving_association;if(link.scope==='B')link.segment_id=newId;else if(link.scope==='occurrence'){if(data.position_fraction==null)throw Error('Ocorrência de alerta sem posição explícita: informe position_fraction antes de dividir.');link.segment_id=data.position_fraction<=fraction?e.id:newId;update.data.position_fraction=data.position_fraction<=fraction?data.position_fraction/fraction:(data.position_fraction-fraction)/(1-fraction)}changes.push(update)}
   if(data.crosswalk_id===e.id&&data.crosswalk_endpoint==='B'){const update=changes.find(x=>x.id===obj.id)||copy(obj);update.data.crosswalk_id=newId;changes.push(update)}
   const keys=['feature_id',...(obj.kind==='relation'?['from','to']:[])].filter(k=>data[k]===e.id);if(!keys.length)continue;
   let f=data.position_fraction;
   if(f==null&&data.geometry?.type==='Point')f=Geo.nearest(c,data.geometry.coordinates).fraction;
   if(f==null)throw Error('Associação '+obj.id+' sem posição: indique a posição antes de dividir.');
   const update=changes.find(x=>x.id===obj.id)||copy(obj);for(const k of keys)update.data[k]=f<=fraction?e.id:newId;update.data.position_fraction=f<=fraction?f/fraction:(f-fraction)/(1-fraction);changes.push(update);
  }
  return [...new Map(changes.map(x=>[x.id,x])).values()];
 }
 function connectEndpoints(refs,records,coordinate,newId,evidence){
  if(!evidence||refs.length<2)throw Error('Conexão exige aprovação e pelo menos dois extremos.');
  const old=new Set(refs.map(r=>records.get(r.id)?.data[r.key]).filter(Boolean)),node=[...old][0]||newId,plan=new Map();
  const put=e=>plan.set(e.id,e),existing=records.get(node);put(existing?{...copy(existing),data:{...copy(existing.data),coordinate:copy(coordinate)}}:{id:node,kind:'node',layer_id:null,rev:0,data:{coordinate:copy(coordinate),connection_semantics:{topology_role:'graph_connection',physical_reference:'none_declared',instruction_policy:'route_dependent',evidence:String(evidence)}}});
  for(const e of records.values()){
   if(e.deleted)continue;let d=copy(e.data),changed=false;
   if(d.type==='route'&&e.kind==='feature')for(const [key,ix] of [['nodeA',0],['nodeB',d.geometry.coordinates.length-1]])if(old.has(d[key])||refs.some(r=>r.id===e.id&&r.key===key)){d[key]=node;d.geometry.coordinates[ix]=copy(coordinate);changed=true}
   for(const k of ['navigation_node_id','junction_node_id'])if(old.has(d[k])){d[k]=node;if(k==='junction_node_id')d.geometry.coordinates=copy(coordinate);changed=true}
   if(e.kind==='relation')for(const k of ['from','to'])if(old.has(d[k])){d[k]=node;changed=true}
   if(changed){if(d.curve)d.geometry.coordinates=Geo.curve(d.geometry.coordinates[0],d.curve.control,d.geometry.coordinates.at(-1));d.connectivity_review={status:'approved',evidence,scope:'topology_only'};put({...copy(e),data:d})}
  }
  // Retain old IDs for history and external consumers, with explicit canonical aliases.
  for(const id of old)if(id!==node){const e=copy(records.get(id));e.data.canonical_node_id=node;e.data.coordinate=copy(coordinate);put(e)}
  return [...plan.values()];
 }
 function approve(alert,ids,records,uuid,evidence,maxMove=.4){
  if(!evidence)throw Error('Indique a evidência da conexão.');
  const map=new Map([...records].map(([id,e])=>[id,copy(e)])),plan=new Map(),put=e=>{map.set(e.id,e);plan.set(e.id,e)},p=alert.data.geometry.coordinates,refs=[];
  for(const id of ids){const e=map.get(id);if(!e||e.deleted||e.data.type!=='route')throw Error('Segmento indisponível.');const c=e.data.geometry.coordinates,da=dist(c[0],p),db=dist(c.at(-1),p);
   if(Math.min(da,db)<=maxMove)refs.push({id,key:da<db?'nodeA':'nodeB'});
   else {const n=Geo.nearest(c,p);if(n.distance>.1)throw Error('Junção distante do segmento. Revise o traçado.');const child=uuid(),node=uuid();split(e,p,map,child,node).forEach(put);refs.push({id,key:'nodeB'},{id:child,key:'nodeA'})}
  }
  if(refs.length>1)connectEndpoints(refs,map,p,uuid(),evidence).forEach(put);
  const a=copy(alert);a.data.connectivity_review={status:'approved',evidence,scope:'topology_only'};a.data.review_status='Revisado pela coordenação';
  if(refs.length>1)a.data.junction_node_id=map.get(refs[0].id).data[refs[0].key];
  if(refs.length===1){const {id,key}=refs[0],e=copy(map.get(id)),coordinate=e.data.geometry.coordinates[key==='nodeA'?0:e.data.geometry.coordinates.length-1],node=e.data[key]||uuid();if(!e.data[key]){e.data[key]=node;put(e);put({id:node,kind:'node',layer_id:null,rev:0,data:{coordinate:copy(coordinate)}})}a.data.junction_node_id=node;a.data.geometry.coordinates=copy(coordinate)}
  put(a);return [...plan.values()];
 }
 const help='<p>Conexão do grafo, referência física e instrução são dimensões independentes. Divisões técnicas não geram anúncio ou confirmação automática. O roteiro agrupa segmentos contínuos e só orienta quando o percurso exige ação, mudança de modo/condição, alerta ou chegada.</p><h3>Conectividade e preparação para orientação</h3><p>Conectar no menu ou aprovar a conectividade de um alerta cria um nó explícito compartilhado. Snap sozinho aproxima o desenho: não confirma conexão física. Na aprovação de um alerta, selecione apenas os segmentos que se encontram no mesmo nível e registre a evidência.</p><p>Dividir mantém o número original em uma parte e cria uma nova parte conectada. Fotos e relações com posição conhecida são preservadas; uma associação sem posição exige esclarecimento. Medidas de campo do segmento inteiro ficam na proveniência da divisão, sem repartir valores por suposição.</p><p>No painel do POI, “Vincular acesso ao grafo” registra a entrada real separadamente da posição visual do símbolo. Se faltar um caminho até a entrada, desenhe e qualifique esse conector; não use proximidade como comprovação. Novos POIs mantêm disponibilidade e funções desconhecidas até serem informadas.</p><p>Aprovação de conexão, origem por IA, conservação, verificação em campo e liberação para orientação são informações independentes. Alertas inferidos não comprovam piso instalado. Tolerância de até 1 micrômetro normaliza apenas referências explícitas; não une caminhos próximos nem cruzamentos de níveis diferentes.</p>';
 root.Topology={split,connectEndpoints,approve,help};if(typeof module!=='undefined')module.exports=root.Topology;
})(typeof window==='undefined'?globalThis:window);
