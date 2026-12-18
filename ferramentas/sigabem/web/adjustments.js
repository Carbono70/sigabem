/* Read-only diagnostics. Sets refer to original IDs; no entity is modified. */
(function(root,factory){const api=factory();if(typeof module==='object'&&module.exports)module.exports=api;else root.Adjustments=api})(typeof globalThis==='object'?globalThis:this,function(){
  const prefix='view-adjustments',labels={disconnected:'Segmentos desconectados',floor:'Segmentos sem piso definido',slope:'Segmentos sem aclive definido',condition:'Segmentos sem estado definido',ai:'Segmentos propostos por IA e ainda não editados'};
  Object.assign(labels,{near:'Terminais próximos sem conexão',ends:'Extremidades livres',crossings:'Cruzamentos sem conexão',networks:'Redes isoladas',duplicates:'Segmentos duplicados ou sobrepostos',direction:'Rampas ou aclives sem direção',buildingLabel:'Edificações sem legenda',poiIdentity:'Pontos sem identificação',poiAccess:'Pontos afastados da rede',pcdOutside:'Vagas PCD fora de estacionamentos',orphanLabel:'Legendas sem objeto associado',polygon:'Polígonos com geometria problemática'});
  const groups={segments:{name:'Segmentos',keys:['disconnected','near','ends','crossings','networks','duplicates','floor','slope','direction','condition','ai']},buildings:{name:'Edificações',keys:['buildingLabel']},poi:{name:'Pontos de interesse',keys:['poiIdentity','poiAccess','pcdOutside']},other:{name:'Outros',keys:['orphanLabel','polygon']}};
  const groupKey=id=>Object.keys(groups).find(k=>id===prefix+'-group-'+k)||null;
  const hints={disconnected:'Nenhuma conexão por extremo ou junção em T, a até 10 cm. Nós compartilhados também contam.',near:'X vermelho em uma ponta sem conexão quando há uma ponta de outro segmento a mais de 10 cm e até 1 m. Proximidade com o interior de uma linha não conta. Atualizado automaticamente após salvar; não altera os dados.',ends:'Pelo menos uma extremidade sem conexão a outro segmento (10 cm). Finais de percurso podem ser intencionais.',crossings:'Interseção de interiores sem extremo de junção; divida os traçados se houver conexão real. Verifique passagens em níveis diferentes.',networks:'Cada conjunto conectado tem uma cor e um número. A maior rede aparece em cinza-azulado como referência. Selecione uma rede para destacar e enquadrar; as demais ficam suaves. A conexão usa extremos a até 10 cm ou nós compartilhados. Pode haver redes independentes legítimas.',duplicates:'Traçados coincidentes (inclusive curvas e sentido inverso), ou trechos quase colineares sobrepostos por mais de 50 cm, a até 10 cm. Verifique duplicações ou percursos paralelos.',direction:'Categoria Rampa ou aclive leve/moderado/alto sem direção A → B ou B → A explicitamente salva. Não inclui trapézios.',buildingLabel:'Polígonos sob Edificações sem legenda não vazia associada por identificador. Uma legenda solta próxima não equivale a uma associação.',poiIdentity:'Ponto de interesse sem nome ou categoria. Símbolos especiais e categorias importadas também são reconhecidos.',poiAccess:'Ponto a mais de 2 m de qualquer segmento. Proximidade é apenas um indício geométrico, não comprova acesso.',pcdOutside:'Vaga PCD fora das áreas da camada de estacionamento. Buracos internos dos polígonos são considerados; a borda conta como dentro.',orphanLabel:'Legenda sem associação explícita ou cujo objeto associado não existe mais. Textos livres podem ser intencionais.',polygon:'Anéis abertos, vértices repetidos, área nula, autointerseções, buracos fora do contorno ou bordas de anéis que se cruzam.'};
  const key=id=>Object.keys(labels).find(k=>id===prefix+'-'+k)||null;
  const virtual=id=>id===prefix||!!key(id)||!!groupKey(id);
  const name=id=>id===prefix?'Ajustes':groups[groupKey(id)]?.name||labels[key(id)];
  function activeKey(entity,enabled,sets){
    if(!entity||entity.deleted||!entity.data.geometry)return null;
    return Object.keys(labels).find(k=>enabled.has(k)&&sets[k]?.has(entity.id))||null;
  }
  const missing=(v,defaults)=>!String(v??'').trim()||defaults.includes(String(v).trim().toLocaleLowerCase('pt-BR'));
  function distance(p,a,b){const dx=b[0]-a[0],dy=b[1]-a[1],den=dx*dx+dy*dy,t=den?Math.max(0,Math.min(1,((p[0]-a[0])*dx+(p[1]-a[1])*dy)/den)):0;return Math.hypot(p[0]-a[0]-t*dx,p[1]-a[1]-t*dy)}
  function touches(a,b,tolerance){
    return [a[0],a.at(-1)].some(p=>b.slice(1).some((q,i)=>distance(p,b[i],q)<=tolerance));
  }
  function build(entities,metric,aiUntouched=[],tolerance=.1){
    const sets=Object.fromEntries(Object.keys(labels).map(k=>[k,new Set()]));
    const routes=entities.filter(e=>!e.deleted&&e.kind==='feature'&&e.data.type==='route'&&e.data.geometry?.type==='LineString');
    const paths=routes.map(e=>e.data.geometry.coordinates.map(metric)),connected=new Set(),ai=new Set(aiUntouched);
    const parents=routes.map((_,i)=>i),ends=routes.map(()=>[false,false]);
    const root=i=>parents[i]===i?i:(parents[i]=root(parents[i]));
    const boxes=paths.map(bounds);
    for(let i=0;i<routes.length;i++)for(let j=i+1;j<routes.length;j++){
      const a=routes[i].data,b=routes[j].data,pa=paths[i],pb=paths[j];
      const shared=[a.nodeA,a.nodeB].some(n=>n&&(n===b.nodeA||n===b.nodeB));
      if(!shared&&!boxesNear(boxes[i],boxes[j],1))continue;
      let joined=false;
      for(let k=0;k<2;k++){
        const node=a[k?'nodeB':'nodeA'],other=b[k?'nodeB':'nodeA'];
        const da=lineDistance(pa[k?pa.length-1:0],pb),db=lineDistance(pb[k?pb.length-1:0],pa);
        if(da<=tolerance||(node&&(node===b.nodeA||node===b.nodeB))){ends[i][k]=true;joined=true}
        if(db<=tolerance||(other&&(other===a.nodeA||other===a.nodeB))){ends[j][k]=true;joined=true}
      }
      if(joined){connected.add(routes[i].id);connected.add(routes[j].id);parents[root(j)]=root(i)}
      if(!boxesNear(boxes[i],boxes[j],tolerance))continue;
      let crossing=false,duplicate=pa.length===pb.length&&(pa.every((p,k)=>norm(p,pb[k])<=tolerance)||pa.every((p,k)=>norm(p,pb[pb.length-1-k])<=tolerance));
      for(let x=1;x<pa.length;x++)for(let y=1;y<pb.length;y++){
        const hit=intersection(pa[x-1],pa[x],pb[y-1],pb[y]);
        if(hit&&![pa[0],pa.at(-1),pb[0],pb.at(-1)].some(p=>norm(p,hit)<=tolerance))crossing=true;
        // Endpoints on a path are junctions in T; internal vertices alone do not connect routes.
        if(overlap(pa[x-1],pa[x],pb[y-1],pb[y],tolerance))duplicate=true;
      }
      if(crossing){sets.crossings.add(routes[i].id);sets.crossings.add(routes[j].id)}
      if(duplicate){sets.duplicates.add(routes[i].id);sets.duplicates.add(routes[j].id)}
    }
    const components=new Map();routes.forEach((e,i)=>{const r=root(i);if(!components.has(r))components.set(r,[]);components.get(r).push(e.id)});
    const networks=[...components.values()].sort((a,b)=>b.length-a.length||[...a].sort()[0].localeCompare([...b].sort()[0]));
    Object.defineProperty(sets,'components',{value:networks.map((ids,index)=>({id:[...ids].sort()[0],ids:[...ids].sort(),index,color:index===0?'#536477':`hsl(${Math.round((index-1)*137.508)%360}, 72%, 38%)`}))});
    for(const ids of networks.slice(1))for(const id of ids)sets.networks.add(id);
    const nearEndpoints=new Map();
    routes.forEach((e,i)=>{if(ends[i].some(x=>!x))sets.ends.add(e.id);for(let k=0;k<2;k++)if(!ends[i][k]&&paths.some((p,j)=>j!==i&&[p[0],p.at(-1)].some(q=>{const gap=norm(paths[i][k?paths[i].length-1:0],q);return gap>tolerance&&gap<=1}))){sets.near.add(e.id);if(!nearEndpoints.has(e.id))nearEndpoints.set(e.id,[]);nearEndpoints.get(e.id).push(k)}});
    Object.defineProperty(sets,'nearEndpoints',{value:nearEndpoints});
    for(const e of routes){const d=e.data;
      if(!connected.has(e.id))sets.disconnected.add(e.id);
      if(missing(d.piso,['não informado','nao informado']))sets.floor.add(e.id);
      if(!d.rampa&&!['nenhum','leve','moderado','alto'].includes(d.slope_grade))sets.slope.add(e.id);
      if(missing(d.estado,['não avaliado','nao avaliado','não informado','nao informado']))sets.condition.add(e.id);
      if(d.status==='proposto por IA'&&ai.has(e.id))sets.ai.add(e.id);
    }
    const live=entities.filter(e=>!e.deleted),byId=new Map(live.map(e=>[e.id,e]));
    const under=(id,ancestor)=>{const seen=new Set();while(id&&!seen.has(id)){if(id===ancestor)return true;seen.add(id);id=byId.get(id)?.data.parent}return false};
    const linked=new Set(live.filter(e=>e.kind==='label'&&String(e.data.text||'').trim()).map(e=>e.data.feature_id));
    const polygons=live.filter(e=>e.kind==='feature'&&['Polygon','MultiPolygon'].includes(e.data.geometry?.type));
    const parking=polygons.filter(e=>byId.get(e.layer_id)?.data.purpose==='parking').flatMap(e=>polygonParts(e.data.geometry,metric));
    for(const e of routes)if((e.data.rampa||['leve','moderado','alto'].includes(e.data.slope_grade))&&!['forward','reverse'].includes(e.data.slope_direction))sets.direction.add(e.id);
    for(const e of polygons){if(under(e.layer_id,'edificacoes')&&!linked.has(e.id))sets.buildingLabel.add(e.id);if(polygonParts(e.data.geometry,metric).some(invalidPolygon))sets.polygon.add(e.id)}
    for(const e of live){const d=e.data;
      if(e.kind==='label'&&d.annotation_kind!=='doubt'&&(!d.feature_id||!byId.has(d.feature_id)||byId.get(d.feature_id).kind!=='feature'))sets.orphanLabel.add(e.id);
      if(e.kind!=='feature'||d.geometry?.type!=='Point')continue;
      const p=metric(d.geometry.coordinates),pcd=d.symbol==='parking_pcd'||d.accessible_parking===true;
      const poi=under(e.layer_id,'poi')||d.object_type==='point_of_interest'||pcd;
      if(poi){const category=d.category||d.amenity||d.symbol||(Array.isArray(d.categories)&&d.categories.some(x=>String(x||'').trim()));if(!String(d.name||'').trim()||!category)sets.poiIdentity.add(e.id);if(!paths.some(path=>lineDistance(p,path)<=2))sets.poiAccess.add(e.id)}
      if(pcd&&!parking.some(poly=>insidePolygon(p,poly)))sets.pcdOutside.add(e.id);
    }
    return sets;
  }
  const norm=(a,b)=>Math.hypot(a[0]-b[0],a[1]-b[1]);
  const bounds=p=>[Math.min(...p.map(c=>c[0])),Math.min(...p.map(c=>c[1])),Math.max(...p.map(c=>c[0])),Math.max(...p.map(c=>c[1]))];
  const boxesNear=(a,b,t)=>a[0]<=b[2]+t&&a[2]>=b[0]-t&&a[1]<=b[3]+t&&a[3]>=b[1]-t;
  const lineDistance=(p,line)=>Math.min(...line.slice(1).map((q,i)=>distance(p,line[i],q)));
  const cross=(a,b)=>a[0]*b[1]-a[1]*b[0];
  const sub=(a,b)=>[a[0]-b[0],a[1]-b[1]];
  function intersection(a,b,c,d){const r=sub(b,a),s=sub(d,c),den=cross(r,s);if(Math.abs(den)<1e-10)return null;const t=cross(sub(c,a),s)/den,u=cross(sub(c,a),r)/den;return t>=-1e-9&&t<=1+1e-9&&u>=-1e-9&&u<=1+1e-9?[a[0]+t*r[0],a[1]+t*r[1]]:null}
  function overlap(a,b,c,d,t,minLength=.5){const len=norm(a,b),other=norm(c,d);if(len<1e-8||other<1e-8)return false;const r=sub(b,a),s=sub(d,c);if(Math.abs(cross(r,s))/(len*other)>.01)return false;if(Math.abs(cross(sub(c,a),r))/len>t||Math.abs(cross(sub(d,a),r))/len>t)return false;const project=p=>((p[0]-a[0])*r[0]+(p[1]-a[1])*r[1])/len,x=project(c),y=project(d);return Math.min(len,Math.max(x,y))-Math.max(0,Math.min(x,y))>minLength}
  const polygonParts=(g,metric)=>(g.type==='Polygon'?[g.coordinates]:g.coordinates).map(poly=>poly.map(ring=>ring.map(metric)));
  function inRing(p,ring){if(lineDistance(p,ring)<1e-7)return true;let inside=false;for(let i=0,j=ring.length-1;i<ring.length;j=i++){const a=ring[i],b=ring[j];if((a[1]>p[1])!==(b[1]>p[1])&&p[0]<(b[0]-a[0])*(p[1]-a[1])/(b[1]-a[1])+a[0])inside=!inside}return inside}
  const insidePolygon=(p,poly)=>!!poly.length&&inRing(p,poly[0])&&!poly.slice(1).some(r=>inRing(p,r)&&lineDistance(p,r)>1e-7);
  function invalidPolygon(poly){
    if(!poly.length)return true;
    for(const ring of poly){if(ring.length<4||norm(ring[0],ring.at(-1))>1e-7)return true;const coords=ring.slice(0,-1);if(new Set(coords.map(p=>p.join(','))).size!==coords.length)return true;const origin=ring[0];let area=0;for(let i=1;i<ring.length;i++)area+=cross(sub(ring[i-1],origin),sub(ring[i],origin));if(Math.abs(area)<1e-6)return true;
      for(let i=1;i<ring.length;i++)for(let j=i+2;j<ring.length;j++){if(i===1&&j===ring.length-1)continue;if(intersection(ring[i-1],ring[i],ring[j-1],ring[j])||overlap(ring[i-1],ring[i],ring[j-1],ring[j],1e-7,1e-7))return true}
    }
    for(let i=1;i<poly.length;i++){if(!inRing(poly[i][0],poly[0]))return true;for(let j=0;j<i;j++){if(j>0&&(inRing(poly[i][0],poly[j])||inRing(poly[j][0],poly[i])))return true;for(let a=1;a<poly[i].length;a++)for(let b=1;b<poly[j].length;b++)if(intersection(poly[i][a-1],poly[i][a],poly[j][b-1],poly[j][b]))return true}}
    return false;
  }
  function crossbar(points,resolution){
    const lengths=points.slice(1).map((p,i)=>Math.hypot(p[0]-points[i][0],p[1]-points[i][1]));let remaining=lengths.reduce((a,b)=>a+b,0)/2;
    for(let i=0;i<lengths.length;i++){const length=lengths[i];if(!length)continue;if(remaining>length){remaining-=length;continue}const a=points[i],b=points[i+1],t=remaining/length,c=[a[0]+(b[0]-a[0])*t,a[1]+(b[1]-a[1])*t],dx=-(b[1]-a[1])/length*7*resolution,dy=(b[0]-a[0])/length*7*resolution;return [[c[0]-dx,c[1]-dy],[c[0]+dx,c[1]+dy]]}return null;
  }
  function terminalCrosses(points,endpoints,resolution){
    if(!Number.isFinite(resolution)||resolution<=0)return [];
    const size=5*resolution;
    return endpoints.flatMap(k=>{const p=k?points.at(-1):points[0];if(!p)return [];const [x,y]=p;return [[[x-size,y-size],[x+size,y+size]],[[x-size,y+size],[x+size,y-size]]]});
  }
  const networkCategories={rua:'Ruas',caminho:'Caminhos',piso_tatil:'Piso tátil',acessivel:'Caminho acessível'};
  function categoryNetworks(entities,metric){
    return Object.fromEntries(Object.keys(networkCategories).map(category=>[category,build(entities.filter(e=>!e.deleted&&e.kind==='feature'&&e.data.type==='route'&&e.data[category]),metric).components]));
  }
  return {prefix,labels,key,virtual,name,build,crossbar,terminalCrosses,activeKey,groups,groupKey,hints,networkCategories,categoryNetworks};
});
