/* Pure geospatial editing functions; calculations in SIRGAS 2000 / UTM 23S. */
(function(root){
  const projection='+proj=utm +zone=23 +south +ellps=GRS80 +units=m +no_defs +type=crs';
  proj4.defs('EPSG:31983',projection);
  const metric=p=>proj4('EPSG:4326','EPSG:31983',p), geographic=p=>proj4('EPSG:31983','EPSG:4326',p);
  const distance=(a,b)=>Math.hypot(a[0]-b[0],a[1]-b[1]);
  const lerp=(a,b,t)=>a.map((v,i)=>v+(b[i]-v)*t);
  function length(coords){let p=coords.map(metric);return p.slice(1).reduce((s,b,i)=>s+distance(p[i],b),0)}
  function nearest(coords,position){let line=coords.map(metric),point=metric(position),best=null,total=length(coords),before=0;for(let i=0;i<line.length-1;i++){let a=line[i],b=line[i+1],len=distance(a,b),t=len?Math.max(0,Math.min(1,((point[0]-a[0])*(b[0]-a[0])+(point[1]-a[1])*(b[1]-a[1]))/(len*len))):0;let q=lerp(a,b,t),dist=distance(q,point);if(!best||dist<best.distance)best={index:i,t,coordinate:geographic(q),distance:dist,fraction:total?(before+t*len)/total:0};before+=len}return best}
  function curve(a,c,b,n=64){const first=[...a],last=[...b];[a,c,b]=[a,c,b].map(metric);const points=Array.from({length:n+1},(_,i)=>{let t=i/n;return geographic([0,1].map(j=>(1-t)**2*a[j]+2*(1-t)*t*c[j]+t*t*b[j]))});points[0]=first;points[n]=last;return points}
  function curveSplit(a,c,b,t){[a,c,b]=[a,c,b].map(metric);let ac=lerp(a,c,t),cb=lerp(c,b,t),mid=lerp(ac,cb,t);return {point:geographic(mid),left:geographic(ac),right:geographic(cb)}}
  function regular(center,radius,sides=64,angle=0){let c=metric(center);let ring=Array.from({length:sides},(_,i)=>geographic([c[0]+radius*Math.cos(angle+2*Math.PI*i/sides),c[1]+radius*Math.sin(angle+2*Math.PI*i/sides)]));ring.push([...ring[0]]);return {type:'Polygon',coordinates:[ring]}}
  function rectangle(a,b){[a,b]=[a,b].map(metric);let ring=[[a[0],a[1]],[b[0],a[1]],[b[0],b[1]],[a[0],b[1]],[a[0],a[1]]].map(geographic);return {type:'Polygon',coordinates:[ring]}}
  function square(a,b){const start=metric(a),end=metric(b),size=Math.max(Math.abs(end[0]-start[0]),Math.abs(end[1]-start[1]));return rectangle(a,geographic([start[0]+(end[0]<start[0]?-size:size),start[1]+(end[1]<start[1]?-size:size)]))}
  function midpoint(coords){let total=length(coords),p=coords.map(metric),at=0;for(let i=1;i<p.length;i++){let n=distance(p[i-1],p[i]);if(at+n>=total/2)return geographic(lerp(p[i-1],p[i],n?(total/2-at)/n:0));at+=n}return coords[0]}
  function translateGeometry(g,dx,dy){let r=JSON.parse(JSON.stringify(g));function walk(c){if(typeof c[0]==='number'){let p=metric(c);let q=geographic([p[0]+dx,p[1]+dy]);return [...q,...c.slice(2)]}return c.map(walk)}if(r.coordinates)r.coordinates=walk(r.coordinates);else r.geometries=r.geometries.map(x=>translateGeometry(x,dx,dy));return r}
  root.Geo={projection,metric,geographic,distance,lerp,length,nearest,curve,curveSplit,regular,rectangle,square,midpoint,translateGeometry};
})(typeof window==='undefined'?globalThis:window);
