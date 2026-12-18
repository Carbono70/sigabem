/* Visibility plans for complete layer branches; no geometry or persistence logic. */
(function(root,factory){const api=factory();if(typeof module==='object'&&module.exports)module.exports=api;else root.LayerGroups=api})(typeof globalThis==='object'?globalThis:this,function(){
  'use strict';
  function state(parentId,records){
    const layers=records.filter(e=>e.kind==='layer'&&!e.deleted),byId=new Map(layers.map(e=>[e.id,e]));
    const descendants=[],seen=new Set([parentId]),queue=[parentId];
    for(let i=0;i<queue.length;i++)for(const layer of layers)if(layer.data.parent===queue[i]&&!seen.has(layer.id)){seen.add(layer.id);queue.push(layer.id);descendants.push(layer)}
    const ancestors=[],visited=new Set();let parent=byId.get(parentId);
    while(parent&&!visited.has(parent.id)){visited.add(parent.id);ancestors.push(parent);parent=byId.get(parent.data.parent)}
    const enabled=ancestors.every(e=>e.data.visible!==false),count=descendants.filter(e=>e.data.visible!==false).length;
    const all=enabled&&count===descendants.length;
    return {descendants,ancestors,show:!all,pressed:!enabled||count===0?'false':all?'true':'mixed'};
  }
  function plan(parentId,records){
    const s=state(parentId,records);
    if(!s.descendants.length)return {show:true,updates:[]};
    const targets=s.show?[...s.descendants,...s.ancestors]:s.descendants;
    return {show:s.show,updates:targets.filter(e=>e.data.visible!==s.show).map(entity=>({entity,visible:s.show}))};
  }
  function revealPlan(layerId,records){
    const layers=records.filter(e=>e.kind==='layer'&&!e.deleted),path=state(layerId,layers).ancestors,pathIds=new Set(path.map(l=>l.id)),updates=new Map();
    for(const layer of path)if(layer.data.visible===false){
      // Keep other branches effectively hidden when opening a hidden ancestor.
      for(const sibling of layers)if(sibling.data.parent===layer.id&&!pathIds.has(sibling.id)&&sibling.data.visible!==false)updates.set(sibling.id,{entity:sibling,visible:false});
      updates.set(layer.id,{entity:layer,visible:true});
    }
    return {updates:[...updates.values()]};
  }
  return {state,plan,revealPlan};
});
