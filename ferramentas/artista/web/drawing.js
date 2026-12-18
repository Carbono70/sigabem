/* Shared deterministic vector renderer: editor, SVG export and raster export. */
(function(root){
'use strict';
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const n=x=>Math.round(x*1000)/1000;
const ringPath=r=>'M'+r.map(p=>p.map(n).join(',')).join('L')+'Z';
const polygons=f=>f.polygons||(f.rings?.length?[f.rings]:[]);
const path=f=>polygons(f).flat().map(ringPath).join('');
const points=f=>f.type==='tree'?[f.center]:f.type==='line'||f.type==='curve'?f.points:polygons(f).flat(2);
function bounds(f){const p=points(f);if(!p.length)return[0,0,1,1];let x=Math.min(...p.map(p=>p[0])),y=Math.min(...p.map(p=>p[1])),r=f.type==='tree'?f.radius:0;return[x-r,y-r,Math.max(...p.map(p=>p[0]))-x+2*r,Math.max(...p.map(p=>p[1]))-y+2*r]}
function mapPoints(f,fn){if(f.type==='tree')f.center=fn(f.center);else if(f.type==='line'||f.type==='curve')f.points=f.points.map(fn);else if(f.polygons)f.polygons=f.polygons.map(p=>p.map(r=>r.map(fn)));else f.rings=f.rings.map(r=>r.map(fn));}
const linePath=f=>f.type==='curve'&&f.points.length===3?`M${f.points[0]}Q${f.points[1]} ${f.points[2]}`:'M'+f.points.map(p=>p.map(n).join(',')).join('L');
function layerState(project,id){let l=project.layers.find(l=>l.id===id),visible=true,locked=false,opacity=1,seen=new Set();while(l&&!seen.has(l.id)){seen.add(l.id);visible=visible&&l.visible!==false;locked=locked||!!l.locked;opacity*=l.opacity??1;l=project.layers.find(a=>a.id===l.parent)}return{visible,locked,opacity}}
function style(project,f){return{...project.layers.find(l=>l.id===f.layer)?.style,...f.style}}
function hash(s){let n=0;for(const c of s)n=(n*31+c.charCodeAt(0))|0;return Math.abs(n)}
function featureSVG(project,f,index,opts={}){
 const s=style(project,f),a=project.appearance,sw=(s.strokeWidth??1)*(a.lineScale??1),stroke=esc(s.stroke||'#827d70'),fill=esc(s.fill||'#d7d3c4'),id='clip-'+index;
 let body='',d=path(f),shadow=a.shadows&&s.shadow!==false&&((f.layer==='predios'&&f.subtype!=='track')||f.type==='tree');
 if(f.type==='tree'){
  const [x,y]=f.center,r=f.radius||10,k=hash(f.id),petals=11;
  let ring=Array.from({length:66},(_,i)=>{const angle=i*Math.PI*2/66;const rr=r*(.92+.065*Math.sin(angle*petals+k)+.035*Math.sin(angle*5+k));return[x+Math.cos(angle)*rr,y+Math.sin(angle)*rr]});
  d=ringPath(ring);
  if(shadow)body+=`<path d="${d}" transform="translate(3.5 5)" fill="#344c36" opacity=".13"/>`;
  body+=`<path d="${d}" fill="${fill}" stroke="${stroke}" stroke-width="${sw}"/>`;
  if(a.treeDetail){body+=`<clipPath id="${id}"><path d="${d}"/></clipPath><g clip-path="url(#${id})" pointer-events="none"><ellipse cx="${x-r*.23}" cy="${y-r*.26}" rx="${r*.72}" ry="${r*.65}" fill="#f6f4ce" opacity=".19"/><ellipse cx="${x+r*.35}" cy="${y+r*.3}" rx="${r*.66}" ry="${r*.59}" fill="#365c3b" opacity=".1"/><path d="M${x-r*.42},${y+r*.15}q${r*.35},${-r*.25} ${r*.66},${-r*.5}" fill="none" stroke="#f3f0d7" stroke-width=".65" opacity=".4"/></g>`}
 }else if(f.type==='line'||f.type==='curve'){
  const lp=linePath(f);body=`<path d="${lp}" fill="none" stroke="${f.layer==='caminhos'?'#c7bea8':stroke}" stroke-width="${sw+1.3}" stroke-linecap="round" stroke-linejoin="round"/><path d="${lp}" fill="none" stroke="${stroke}" stroke-width="${sw}" stroke-linecap="round" stroke-linejoin="round"/>`;
 }else{
  if(shadow)body+=`<path d="${d}" transform="translate(4 6)" fill="#555849" opacity=".14" fill-rule="evenodd"/>`;
  body+=`<path d="${d}" fill="${fill}" fill-rule="evenodd" stroke="${stroke}" stroke-width="${sw}" stroke-linejoin="round"/>`;
  if(f.roof&&a.roofDetails){
   const [x,y,w,h]=bounds(f);body+=`<clipPath id="${id}"><path d="${d}" clip-rule="evenodd"/></clipPath><g clip-path="url(#${id})" pointer-events="none">`;
   if(w>h*1.5){body+=`<rect x="${x+2}" y="${y+3}" width="${w-4}" height="${h*.38}" fill="#fffdf6" opacity=".62"/><path d="M${x},${y+h*.5}h${w}" fill="none" stroke="#a69e8b" stroke-width=".7"/>`;for(let xx=x+8;xx<x+w;xx+=10)body+=`<path d="M${xx},${y+2}v${h-4}" stroke="#b5ac97" stroke-width=".35" opacity=".55"/>`}
   else{body+=`<path d="M${x+3},${y+3}h${w-6}v${h-6}h${6-w}Z" fill="none" stroke="#bcb39e" stroke-width="1"/><path d="M${x+w*.5},${y}v${h}" stroke="#c5bba8" stroke-width=".8"/>`}
   body+='</g>';
  }
  if(f.subtype==='track'&&a.trackLanes&&f.rings?.length===2&&f.rings[0].length===f.rings[1].length){for(let j=1;j<6;j++){const t=j/6,r=f.rings[0].map((p,i)=>p.map((v,k)=>v*(1-t)+f.rings[1][i][k]*t));body+=`<path d="${ringPath(r)}" fill="none" stroke="#f8eddb" stroke-width=".5" opacity=".68"/>`}}
 }
 return `<g data-id="${esc(f.id)}" class="feature" opacity="${s.opacity??1}"><title>${esc(f.name)}</title>${body}</g>`;
}
function scene(project,opts={}){
 const a=project.appearance,bg=opts.transparent?'':`<rect x="0" y="0" width="${project.width}" height="${project.height}" fill="${esc(a.paper)}"/>`;
 const campus=project.features.find(f=>f.name==='Terreno do campus');
 let out=bg;
 if(!opts.transparent){out+=`<path d="M0,520 L0,0 H1450 L0,520Z" fill="${esc(a.water)}"/><path d="M0,520 L0,1376 L95,942 L121,811 L83,579Z" fill="${esc(a.water)}"/>`}
 if(opts.references){for(const r of project.references.filter(r=>r.visible)){const [x,y,w,h]=r.box;out+=`<image href="${esc(r.url)}" x="${x}" y="${y}" width="${w}" height="${h}" preserveAspectRatio="none" opacity="${r.opacity}"/>`}}
 if(opts.onlyReferences)return out;
 out+=`<g opacity="${opts.vectorOpacity??1}">`;
 for(const l of [...project.layers].filter(l=>!l.group).sort((a,b)=>a.order-b.order)){const state=layerState(project,l.id);if(!state.visible)continue;
  out+=`<g id="layer-${esc(l.id)}" data-layer="${esc(l.id)}" opacity="${state.opacity}">`;
  project.features.forEach((f,i)=>{if(f.layer===l.id)out+=featureSVG(project,f,i,opts)});out+='</g>';
 }return out+'</g>';
}
function svg(project,opts={}){const box=opts.box||[0,0,project.width,project.height];return`<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" width="${opts.width||box[2]}" height="${opts.height||box[3]}" viewBox="${box.join(' ')}"><title>${esc(project.name)}</title><desc>Ilustração vetorial georreferenciada. Proposta para revisão.</desc>${scene(project,opts)}</svg>`}
function toLonLat(project,p){const g=project.georef,s=256*2**g.zoom,x=g.tileLeft*256+p[0]/project.width*g.sourceWidth,y=g.tileTop*256+p[1]/project.height*g.sourceHeight;return[x/s*360-180,Math.atan(Math.sinh(Math.PI*(1-2*y/s)))*180/Math.PI]}
function close(r){return [...r,r[0]]}
function oriented(r,outer){let area=r.reduce((s,p,i)=>{const q=r[(i+1)%r.length];return s+p[0]*q[1]-q[0]*p[1]},0);return close((outer?area<0:area>0)?[...r].reverse():r)}
function geojson(project){return{type:'FeatureCollection',name:project.name,atelie:{schema:1,layers:project.layers,georef:project.georef},features:project.features.map(f=>{let geometry;if(f.type==='tree')geometry={type:'Point',coordinates:toLonLat(project,f.center)};else if(f.type==='line'||f.type==='curve'){let ps=f.points;if(f.type==='curve'){const[a,c,b]=ps;ps=Array.from({length:65},(_,i)=>{const t=i/64;return[0,1].map(k=>(1-t)**2*a[k]+2*t*(1-t)*c[k]+t*t*b[k])})}geometry={type:'LineString',coordinates:ps.map(p=>toLonLat(project,p))}}else{const polys=polygons(f).map(poly=>poly.map((ring,i)=>oriented(ring.map(p=>toLonLat(project,p)),i===0)));geometry=polys.length===1?{type:'Polygon',coordinates:polys[0]}:{type:'MultiPolygon',coordinates:polys}}return{type:'Feature',id:f.id,geometry,properties:{name:f.name,layer:f.layer,status:f.status,source:f.source,style:style(project,f),radius:f.radius,curve:f.type==='curve'?f.points.map(p=>toLonLat(project,p)):undefined}}})}}
function georefManifest(project,box,width,height){const ll=toLonLat(project,[box[0],box[1]+box[3]]),ur=toLonLat(project,[box[0]+box[2],box[1]]),m=20037508.342789244,merc=p=>[p[0]*m/180,Math.log(Math.tan((90+p[1])*Math.PI/360))*m/Math.PI],a=merc(ll),b=merc(ur),dx=(b[0]-a[0])/width,dy=(a[1]-b[1])/height;return{schema:1,name:project.name,projection:'EPSG:3857',bbox:[a[0],a[1],b[0],b[1]],bboxWGS84:[...ll,...ur],width,height,worldFile:[dx,0,0,dy,a[0]+dx/2,b[1]+dy/2],note:'A imagem é EPSG:3857. Não interpretar seus pixels como EPSG:4326. Importação nas aplicações de origem não executada.'}}
const api={esc,n,path,linePath,points,bounds,mapPoints,polygons,layerState,style,featureSVG,scene,svg,toLonLat,geojson,georefManifest};root.Drawing=api;if(typeof module!=='undefined')module.exports=api;
})(typeof globalThis!=='undefined'?globalThis:this);
