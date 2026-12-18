(function(root,factory){const api=factory();if(typeof module==='object'&&module.exports)module.exports=api;else root.RampMarkers=api})(typeof globalThis==='object'?globalThis:this,function(){
  const isLayer=layer=>layer?.data.type==='point'&&layer.data.purpose==='ramp_markers';
  const layer=()=>({id:'rotas-rua-rampa-pontos',kind:'layer',layer_id:null,expected_rev:0,data:{name:'Rebaixamento de calçada',parent:'rotas-rua',type:'point',purpose:'ramp_markers',visible:true,locked:false,opacity:1,order:17.4}});
  const point=coordinate=>({type:'point',name:'Rebaixamento de calçada',display_name:'',symbol:'ramp_trapezoid',rampa:true,orientation_deg:0,geometry:{type:'Point',coordinates:[...coordinate]},style:{color:'#FFD400'}});
  function icon(black=false,color='#FFD400'){
    const ink=black?'#111111':/^#[0-9a-f]{6}$/i.test(color)?color:'#FFD400';
    return 'data:image/svg+xml;charset=utf-8,'+encodeURIComponent(`<svg xmlns="http://www.w3.org/2000/svg" width="28" height="22" viewBox="0 0 28 22"><path d="M8 4H20L25 18H3Z" fill="${ink}" stroke="white" stroke-width="4" stroke-linejoin="round"/><path d="M8 4H20L25 18H3Z" fill="${ink}" stroke="${black?'#111111':'#806800'}" stroke-width="1.4" stroke-linejoin="round"/></svg>`);
  }
  function placement(data,endpoint,metric){
    const coords=data.geometry.coordinates,reverse=endpoint==='B',coordinate=coords.at(reverse?-1:0),p=metric(coordinate);
    const q=(reverse?[...coords].reverse():coords).slice(1).map(metric).find(q=>Math.hypot(q[0]-p[0],q[1]-p[1])>.001);
    if(!q)throw Error('A faixa precisa ter comprimento para orientar suas rampas.');
    return {coordinate:[...coordinate],orientation:(Math.atan2(q[0]-p[0],q[1]-p[1])*180/Math.PI+360)%360};
  }
  // Expand the caller's transaction; never mutate entities or save a separate operation.
  function follow(changes,entities,metric,isLocked=()=>false){
    const plan=new Map(changes.map(e=>[e.id,structuredClone(e)]));
    for(const original of entities.values()){
      const d=original.data,parentId=d.crosswalk_id;
      if(original.deleted||d.symbol!=='ramp_trapezoid'||!parentId||!['A','B'].includes(d.crosswalk_endpoint))continue;
      const parentChange=plan.get(parentId);if(!parentChange)continue;
      const previous=entities.get(parentId),parent={...previous,...parentChange};
      const marker=plan.get(original.id)||{...structuredClone(original),expected_rev:original.rev};if(marker.deleted)continue;
      let target=parent,endpoint=d.crosswalk_endpoint;
      // Splits and merges keep the attachment on the matching surviving end.
      const replacements=changes.filter(e=>!e.deleted&&e.data?.type==='route'&&e.data.faixa_pedestre&&(e.data.parent_segment===parentId&&!entities.has(e.id)||e.data.merged_segments?.some(m=>m.id===parentId)));
      if(replacements.length){
        const old=metric(previous.data.geometry.coordinates.at(endpoint==='B'?-1:0));
        const candidates=[...replacements,...(!parent.deleted?[parent]:[])].flatMap(e=>['A','B'].map(end=>({e,end,p:metric(e.data.geometry.coordinates.at(end==='B'?-1:0))}))).sort((a,b)=>Math.hypot(a.p[0]-old[0],a.p[1]-old[1])-Math.hypot(b.p[0]-old[0],b.p[1]-old[1]));
        target=candidates[0].e;endpoint=candidates[0].end;
      }
      if(target.deleted){marker.deleted=true}
      else if(!target.data.faixa_pedestre){delete marker.data.crosswalk_id;delete marker.data.crosswalk_endpoint}
      else{
        const pose=placement(target.data,endpoint,metric);
        marker.data.geometry={type:'Point',coordinates:pose.coordinate};marker.data.orientation_deg=pose.orientation;
        marker.data.crosswalk_id=target.id;marker.data.crosswalk_endpoint=endpoint;
      }
      if(JSON.stringify(marker.data)!==JSON.stringify(original.data)||!!marker.deleted!==!!original.deleted){
        if(isLocked(marker.layer_id))throw Error('A camada das rampas vinculadas está bloqueada. Desbloqueie-a para editar a faixa.');
        plan.set(marker.id,marker);
      }
    }
    return [...plan.values()];
  }
  return {isLayer,layer,point,icon,placement,follow};
});
