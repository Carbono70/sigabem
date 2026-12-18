/* Route edits in metric coordinates; shared endpoints remain exact and atomic. */
(function(root){
  const copy=x=>JSON.parse(JSON.stringify(x));
  function vertex(data,index,coordinate){
    const d=copy(data),c=d.geometry.coordinates;c[index]=[...coordinate];
    if(d.curve)d.geometry.coordinates=Geo.curve(c[0],d.curve.control,c.at(-1));
    return d;
  }
  function canRotate(data){return data?.type==='route'||['Polygon','MultiPolygon'].includes(data?.geometry?.type)||(data?.symbol==='ramp_trapezoid'&&data.geometry?.type==='Point')}
  function pivot(data){
    const c=data.geometry.coordinates;
    if(data.symbol==='ramp_trapezoid'&&data.geometry.type==='Point')return Geo.metric(c);
    if(data.type==='route')return Geo.lerp(Geo.metric(c[0]),Geo.metric(c.at(-1)),.5);
    if(data.shape?.center)return Geo.metric(data.shape.center);
    const points=(data.geometry.type==='MultiPolygon'?c.flat(2):c.flat()).map(Geo.metric);
    return [0,1].map(i=>(Math.min(...points.map(p=>p[i]))+Math.max(...points.map(p=>p[i])))/2);
  }
  function rotate(data,center,angle){
    const d=copy(data),cos=Math.cos(angle),sin=Math.sin(angle);
    if(d.symbol==='ramp_trapezoid'&&d.geometry.type==='Point'){
      d.orientation_deg=(((d.orientation_deg??d.uphill_bearing_deg??0)-angle*180/Math.PI)%360+360)%360;
      return d;
    }
    const turn=p=>{const q=Geo.metric(p),x=q[0]-center[0],y=q[1]-center[1];return [...Geo.geographic([center[0]+x*cos-y*sin,center[1]+x*sin+y*cos]),...p.slice(2)]};
    const walk=c=>typeof c[0]==='number'?turn(c):c.map(walk);
    d.geometry.coordinates=walk(d.geometry.coordinates);
    if(d.shape){
      if(d.shape.center)d.shape.center=turn(d.shape.center);
      if(d.shape.corners)d.shape.corners=d.shape.corners.map(turn);
      d.shape.rotation=(d.shape.rotation||0)+angle;
    }
    if(d.curve){d.curve.control=turn(d.curve.control);const c=d.geometry.coordinates;d.geometry.coordinates=Geo.curve(c[0],d.curve.control,c.at(-1))}
    return d;
  }
  function plan(entity,data,entities,isLocked=()=>false){
    const all=[...entities.values()].filter(e=>!e.deleted),updates=new Map([[entity.id,data]]),moves=new Map();
    for(const [key,index] of [['nodeA',0],['nodeB',data.geometry.coordinates.length-1]]){
      const id=data[key],coord=data.geometry.coordinates[index];
      if(!id)continue;
      if(moves.has(id)&&JSON.stringify(moves.get(id))!==JSON.stringify(coord))throw Error('O mesmo cruzamento não pode ocupar dois extremos diferentes.');
      moves.set(id,coord);
    }
    for(const [id,coordinate] of moves){
      const n=entities.get(id);if(!n||n.deleted)throw Error('Cruzamento não encontrado.');
      if(JSON.stringify(n.data.coordinate)===JSON.stringify(coordinate))continue;
      updates.set(id,{...copy(n.data),coordinate:[...coordinate]});
      for(const e of all.filter(e=>e.kind==='feature'&&e.data.type==='route'&&(e.data.nodeA===id||e.data.nodeB===id))){
        let d=updates.get(e.id)||copy(e.data);
        if(d.nodeA===id)d=vertex(d,0,coordinate);
        if(d.nodeB===id)d=vertex(d,d.geometry.coordinates.length-1,coordinate);
        updates.set(e.id,d);
      }
    }
    for(const [id,d] of [...updates]){
      const e=entities.get(id);
      if(JSON.stringify(d)===JSON.stringify(e.data)){updates.delete(id);continue}
      if(isLocked(e.layer_id))throw Error('Há um segmento ou cruzamento conectado em camada bloqueada. Desbloqueie a camada antes de editar.');
      if(d.type==='route'&&Geo.length(d.geometry.coordinates)<.05)throw Error('O segmento deve ter pelo menos 5 cm.');
    }
    return updates;
  }
  function snapVertex(entity,index,coordinate,entities,toPixel,tolerance=12,isVisible=()=>true){
    const p=toPixel(coordinate),c=entity.data.geometry.coordinates,node=index===0?entity.data.nodeA:index===c.length-1?entity.data.nodeB:null;
    let best=tolerance,result=null;
    for(const e of entities.values()){
      if(e.id===entity.id||e.deleted||e.kind!=='feature'||e.data.type!=='route'||!isVisible(e))continue;
      // The whole shared junction moves together; never snap it back to its own neighbours.
      if(node&&(e.data.nodeA===node||e.data.nodeB===node))continue;
      const points=e.data.geometry.coordinates;
      for(let i=1;i<points.length;i++){
        const a=Geo.metric(points[i-1]),b=Geo.metric(points[i]),ap=toPixel(a),bp=toPixel(b),dx=bp[0]-ap[0],dy=bp[1]-ap[1],den=dx*dx+dy*dy;
        const t=den?Math.max(0,Math.min(1,((p[0]-ap[0])*dx+(p[1]-ap[1])*dy)/den)):0,q=[ap[0]+t*dx,ap[1]+t*dy],distance=Geo.distance(p,q);
        if(distance<best){best=distance;result={entity:e,coordinate:t===0?[...points[i-1]]:t===1?[...points[i]]:Geo.geographic(Geo.lerp(a,b,t))}}
      }
    }
    return result;
  }
  root.RouteEditing={vertex,pivot,rotate,plan,canRotate,snapVertex};
})(typeof window==='undefined'?globalThis:window);
