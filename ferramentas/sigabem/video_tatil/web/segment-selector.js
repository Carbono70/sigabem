// Local SVG navigation and rectangle selection; no map service or network dependency.
const escape=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const clamp=(n,a,b)=>Math.max(a,Math.min(b,n));

// Includes lines crossing the rectangle even when both vertices are outside it.
export function intersectsRectangle(points,r){
  for(let i=1;i<points.length;i++){
    const a=points[i-1],b=points[i],dx=b[0]-a[0],dy=b[1]-a[1];let low=0,high=1,hit=true;
    for(const [p,q] of [[-dx,a[0]-r.left],[dx,r.right-a[0]],[-dy,a[1]-r.top],[dy,r.bottom-a[1]]]){
      if(p===0){if(q<0){hit=false;break;}}
      else{const t=q/p;if(p<0)low=Math.max(low,t);else high=Math.min(high,t);if(low>high){hit=false;break;}}
    }
    if(hit)return true;
  }
  return false;
}

export function createSegmentSelector(svg,{selection,onToggle,onArea}){
  const $=id=>document.getElementById(id);
  let base=null,routes=[],polygons=[],view={x:0,y:0,scale:1},fitScale=1,width=800,height=480,mode='move',gesture=null,frame=0;
  const screen=p=>[(p[0]-view.x)*view.scale+width/2,(p[1]-view.y)*view.scale+height/2];
  const world=p=>[(p[0]-width/2)/view.scale+view.x,(p[1]-height/2)/view.scale+view.y];
  function point(event){const matrix=svg.getScreenCTM();if(!matrix)return [0,0];const p=new DOMPoint(event.clientX,event.clientY).matrixTransform(matrix.inverse());return [clamp(p.x,0,width),clamp(p.y,0,height)];}
  function path(points){return points.map((p,i)=>{const q=screen(p);return `${i?'L':'M'}${q[0].toFixed(2)},${q[1].toFixed(2)}`;}).join(' ');}
  function schedule(){if(!frame)frame=requestAnimationFrame(()=>{frame=0;render();});}
  function render(){
    svg.setAttribute('viewBox',`0 0 ${width} ${height}`);
    svg.dataset.mode=mode;svg.dataset.zoom=(view.scale/fitScale).toFixed(3);
    let html=`<rect width="${width}" height="${height}" fill="#f0f4ed"/>`;
    for(const rings of polygons)html+=`<path class="map-context" fill-rule="evenodd" d="${rings.map(p=>path(p)+'Z').join(' ')}"/>`;
    const chosen=selection();
    for(const s of routes)html+=`<path class="map-route ${chosen.has(s.id)?'selected':''}" data-map-segment="${escape(s.id)}" d="${path(s.points)}"><title>Segmento ${escape(s.number)}${chosen.has(s.id)?' · selecionado':''}</title></path>`;
    // Labels appear once there is room to read them; a small selection keeps A/B visible.
    const labels=routes.filter(s=>chosen.has(s.id)||view.scale/fitScale>=2.5);
    const occupied=[];
    for(const s of labels){
      const p=screen(s.points[chosen.has(s.id)&&chosen.size<=8?0:Math.floor((s.points.length-1)/2)]);
      if(p[0]<5||p[0]>width-35||p[1]<15||p[1]>height-15)continue;
      if(occupied.some(q=>Math.abs(q[0]-p[0])<45&&Math.abs(q[1]-p[1])<17))continue;
      occupied.push(p);html+=`<text class="map-label" x="${p[0]+7}" y="${p[1]-7}">${escape(s.number)}${chosen.has(s.id)&&chosen.size<=8?' A':''}</text>`;
      if(chosen.has(s.id)&&chosen.size<=8){const b=screen(s.points.at(-1));html+=`<text class="map-label" x="${b[0]+7}" y="${b[1]+14}">B</text>`;}
    }
    if(gesture?.kind==='area'){
      const a=gesture.start,b=gesture.current;
      html+=`<rect class="map-selection-box ${mode==='remove'?'removing':''}" x="${Math.min(a[0],b[0])}" y="${Math.min(a[1],b[1])}" width="${Math.abs(a[0]-b[0])}" height="${Math.abs(a[1]-b[1])}"/>`;
    }
    if(!routes.length)html+=`<text x="${width/2}" y="${height/2}" text-anchor="middle" class="map-empty-label">Nenhum segmento com piso tátil nesta base.</text>`;
    svg.innerHTML=html;
    $('map-zoom-level').textContent=`${Math.round(view.scale/fitScale*100)}%`;
    for(const id of ['map-zoom-in','map-zoom-out','map-all'])$(id).disabled=!routes.length;
    $('map-zoom-in').disabled||=view.scale>=fitScale*100;
    $('map-zoom-out').disabled||=view.scale<=fitScale*.5;
    $('map-selected').disabled=!routes.some(s=>chosen.has(s.id));
  }
  function fit(list=routes){
    if(!list.length){render();return;}
    const pts=list.flatMap(s=>s.points);let minX=Infinity,minY=Infinity,maxX=-Infinity,maxY=-Infinity;
    for(const [x,y] of pts){minX=Math.min(minX,x);maxX=Math.max(maxX,x);minY=Math.min(minY,y);maxY=Math.max(maxY,y);}
    view={x:(minX+maxX)/2,y:(minY+maxY)/2,scale:Math.min((width-70)/Math.max(20,maxX-minX),(height-70)/Math.max(20,maxY-minY))};
    if(list===routes)fitScale=view.scale;
    view.scale=clamp(view.scale,fitScale*.5,fitScale*100);render();
  }
  function zoom(factor,p=[width/2,height/2]){
    if(!routes.length||gesture)return;
    const anchor=world(p);view.scale=clamp(view.scale*factor,fitScale*.5,fitScale*100);
    view.x=anchor[0]-(p[0]-width/2)/view.scale;view.y=anchor[1]-(p[1]-height/2)/view.scale;schedule();
  }
  function cancel(){if(!gesture)return;if(gesture.kind==='move')view=gesture.view;const id=gesture.id;gesture=null;if(svg.hasPointerCapture(id))svg.releasePointerCapture(id);schedule();}
  function setMode(value){cancel();mode=value;for(const b of document.querySelectorAll('[data-map-mode]'))b.setAttribute('aria-pressed',String(b.dataset.mapMode===mode));$('map-status').textContent=mode==='move'?'Clique num segmento para selecionar. Arraste para mover o mapa.':mode==='add'?'Arraste um retângulo: os segmentos que tocarem a área serão adicionados à seleção.':'Arraste um retângulo para retirar segmentos da seleção.';schedule();}
  svg.addEventListener('pointerdown',e=>{
    if(e.button!==0||!e.isPrimary||!routes.length)return;e.preventDefault();svg.focus({preventScroll:true});
    const p=point(e);gesture={id:e.pointerId,kind:mode==='move'?'move':'area',start:p,current:p,view:{...view},moved:false};svg.setPointerCapture(e.pointerId);
  });
  svg.addEventListener('pointermove',e=>{
    if(!gesture||gesture.id!==e.pointerId)return;const p=point(e);gesture.current=p;
    const dx=p[0]-gesture.start[0],dy=p[1]-gesture.start[1];if(Math.hypot(dx,dy)>5)gesture.moved=true;
    if(gesture.kind==='move'&&gesture.moved){view.x=gesture.view.x-dx/view.scale;view.y=gesture.view.y-dy/view.scale;}
    schedule();
  });
  svg.addEventListener('pointerup',e=>{
    if(!gesture||gesture.id!==e.pointerId)return;
    const g=gesture,p=point(e);gesture=null;if(svg.hasPointerCapture(e.pointerId))svg.releasePointerCapture(e.pointerId);
    if(g.kind==='area'&&g.moved){
      const a=world(g.start),b=world(p),r={left:Math.min(a[0],b[0]),right:Math.max(a[0],b[0]),top:Math.min(a[1],b[1]),bottom:Math.max(a[1],b[1])};
      const ids=routes.filter(s=>intersectsRectangle(s.points,r)).map(s=>s.id);
      const changed=onArea(ids,mode==='add');
      $('map-status').textContent=changed===false?'Não foi possível alterar a seleção. Confira o aviso acima.':`${changed} segmento(s) ${mode==='add'?'adicionado(s)':'retirado(s)'}. ${ids.length} tocaram a área.`;
    }else if(g.kind==='move'&&!g.moved){
      let closest=null,distance=9;
      for(const s of routes)for(let i=1;i<s.points.length;i++){
        const a=screen(s.points[i-1]),b=screen(s.points[i]),dx=b[0]-a[0],dy=b[1]-a[1],norm=dx*dx+dy*dy;
        const t=norm?clamp(((p[0]-a[0])*dx+(p[1]-a[1])*dy)/norm,0,1):0,d=Math.hypot(p[0]-a[0]-t*dx,p[1]-a[1]-t*dy);
        if(d<distance){distance=d;closest=s;}
      }
      if(closest)onToggle(closest.id,!selection().has(closest.id));
    }
    schedule();
  });
  svg.addEventListener('pointercancel',cancel);svg.addEventListener('lostpointercapture',()=>{if(gesture)cancel();});
  svg.addEventListener('wheel',e=>{e.preventDefault();zoom(Math.exp(-clamp(e.deltaY*(e.deltaMode===1?16:e.deltaMode===2?height:1),-300,300)*.002),point(e));},{passive:false});
  svg.addEventListener('keydown',e=>{
    if(e.key==='Escape'){cancel();setMode('move');return;}
    if(['+','=','-','Home','ArrowLeft','ArrowRight','ArrowUp','ArrowDown'].includes(e.key)){
      e.preventDefault();if(e.key==='Home')fit();else if(['+','=','-'].includes(e.key))zoom(e.key==='-'?1/1.5:1.5);
      else{view.x+=({'ArrowLeft':-60,'ArrowRight':60}[e.key]||0)/view.scale;view.y+=({'ArrowUp':-60,'ArrowDown':60}[e.key]||0)/view.scale;schedule();}
    }
  });
  $('map-zoom-in').onclick=()=>zoom(1.5);$('map-zoom-out').onclick=()=>zoom(1/1.5);
  $('map-all').onclick=()=>{cancel();fit();};$('map-selected').onclick=()=>{cancel();fit(routes.filter(s=>selection().has(s.id)));};
  for(const b of document.querySelectorAll('[data-map-mode]'))b.onclick=()=>setMode(b.dataset.mapMode);
  new ResizeObserver(()=>{
    const w=svg.clientWidth,h=svg.clientHeight;if(w<50||h<50)return;
    cancel();const ratio=Math.min(w/width,h/height);width=w;height=h;view.scale*=ratio;fitScale*=ratio;render();
  }).observe(svg);
  return {
    update(next){
      if(base!==next){
        cancel();base=next;const tactile=(base?.segments||[]).filter(s=>s.attributes.piso_tatil===true);
        const coords=tactile.flatMap(s=>s.geometry.coordinates);const origin=coords[0]||[0,0];const cos=Math.max(.01,Math.cos(origin[1]*Math.PI/180));
        const project=p=>[(p[0]-origin[0])*111320*cos,-(p[1]-origin[1])*111320];
        routes=tactile.map(s=>({...s,points:s.geometry.coordinates.map(project)}));polygons=[];
        for(const f of base?.geojson.features||[]){
          if(f.properties?.type==='route')continue;
          if(f.geometry.type==='Polygon')polygons.push(f.geometry.coordinates.map(r=>r.map(project)));
          if(f.geometry.type==='MultiPolygon')polygons.push(...f.geometry.coordinates.map(p=>p.map(r=>r.map(project))));
        }
        view={x:0,y:0,scale:1};fitScale=1;fit();setMode('move');
      }else render();
    },
    fitSelected(){fit(routes.filter(s=>selection().has(s.id)));},
  };
}
