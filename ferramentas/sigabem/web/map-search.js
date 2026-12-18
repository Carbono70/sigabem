(function(root){
  const norm=s=>String(s??'').normalize('NFD').replace(/[\u0300-\u036f]/g,'').toLowerCase().trim().replace(/\s+/g,' ');
  function search(records,query,isPoi){
    const q=norm(query);if(!q)return [];
    const live=records.filter(e=>!e.deleted),byId=new Map(live.map(e=>[e.id,e]));
    function building(e){let id=e.layer_id,seen=new Set();while(id&&!seen.has(id)){if(id==='edificacoes')return true;seen.add(id);id=byId.get(id)?.data.parent}return false}
    const buildings=live.filter(e=>e.kind==='feature'&&building(e)),labels=new Map(),linked=new Set();
    for(const l of live.filter(e=>e.kind==='label'&&building(e))){const d=l.data;const b=buildings.find(e=>[e.id,e.data.source_feature_id].filter(Boolean).includes(d.feature_id)||(d.source_building_id&&d.source_building_id===e.data.building_id));if(b){labels.set(b.id,[...(labels.get(b.id)||[]),d.text]);linked.add(l.id)}}
    const number=q.match(/^(?:(r|rua|segmento)\s*)?#?\s*(\d+)$/),results=[];
    for(const e of live){const d=e.data,route=d.type==='route',poi=e.kind==='feature'&&isPoi(e),b=building(e)&&((e.kind==='feature'&&['Polygon','MultiPolygon'].includes(d.geometry?.type))||(e.kind==='label'&&!linked.has(e.id)));
      if(!d.geometry||(!route&&!poi&&!b))continue;
      const names=[d.name,d.display_name,d.full_name,d.short_name,d.nome,d.text,d.number,d.code,...(Array.isArray(d.aliases)?d.aliases:[]),...(labels.get(e.id)||[])].filter(v=>typeof v==='string'||typeof v==='number').map(String);
      let score=0;
      if(route&&number){if(Number(d.number)!==Number(number[2]))continue;const road=d.number_namespace==='road';if(['r','rua'].includes(number[1])&&!road||number[1]==='segmento'&&road)continue;score=100;}
      else{if(number&&number[1])continue;const normalized=names.map(norm),joined=normalized.join(' ');if(!q.split(' ').every(t=>t.length===1?joined.split(/[^a-z0-9]+/).includes(t):joined.includes(t)))continue;score=normalized.includes(q)?90:normalized.some(n=>n.startsWith(q))?60:30;}
      const title=route?(d.number_namespace==='road'?'Rua R':'Segmento ')+d.number:d.display_name||d.short_name||d.name||d.full_name||d.text||labels.get(e.id)?.[0]||'Sem nome';
      results.push({id:e.id,title,category:route?'Segmento':poi?'Ponto de interesse':'Edificação',detail:[d.full_name,...(labels.get(e.id)||[])].filter(n=>n&&n!==title).join(' · '),score});
    }
    return results.sort((a,b)=>b.score-a.score||a.title.localeCompare(b.title,'pt-BR',{numeric:true}));
  }
  root.MapSearch={search};if(typeof module!=='undefined')module.exports=root.MapSearch;
})(typeof window==='undefined'?globalThis:window);
