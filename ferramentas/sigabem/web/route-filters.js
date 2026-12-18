/* Nested route filters retain one authoritative feature and stable identifiers. */
(function(root,factory){const api=factory();if(typeof module==='object'&&module.exports)module.exports=api;else root.RouteFilters=api})(typeof globalThis==='object'?globalThis:this,function(){
  function matches(data,layer,layers){
    const byId=new Map(layers.map(l=>[l.id,l])),seen=new Set();let l=layer;
    while(l&&l.data.type==='filter'){
      if(seen.has(l.id)||!data[l.data.filter])return false;
      seen.add(l.id);l=byId.get(l.data.parent);
    }
    return true;
  }
  function shown(data,layer,layers,isVisible){
    if(!matches(data,layer,layers)||!isVisible(layer.id))return false;
    const children=layers.filter(l=>!l.deleted&&l.data.type==='filter'&&l.data.parent===layer.id);
    return !children.length||children.some(child=>shown(data,child,layers,isVisible));
  }
  function street(data,surface){
    data.rua_terra=surface==='terra';data.rua_pavimentada=surface==='pavimentada';
    if(surface){data.rua=true;data.style={...data.style,dashed:surface==='terra'}}
    return data;
  }
  function tactileType(data){return data.tatil_alerta?'alerta':data.tatil_interrupcoes?'interrupcoes':'direcional'}
  function tactile(data,type){
    for(const key of ['direcional','alerta','interrupcoes'])data['tatil_'+key]=!!data.piso_tatil&&key===(type||tactileType(data));
    return data;
  }
  function defaults(layer,layers){
    const byId=new Map(layers.map(l=>[l.id,l])),seen=new Set(),d={caminho:true,piso_tatil:false,acessivel:false,rua:false,faixa_pedestre:false,rampa:false,escada:false};
    for(let l=layer;l?.data.type==='filter'&&!seen.has(l.id);l=byId.get(l.data.parent)){seen.add(l.id);d[l.data.filter]=true}
    if(d.rua){d.caminho=false;street(d,d.rua_terra?'terra':'pavimentada')}
    if(d.piso_tatil)tactile(d,tactileType(d));
    return d;
  }
  return {matches,shown,street,tactile,tactileType,defaults};
});
