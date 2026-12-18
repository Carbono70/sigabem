/* Tactile-only geometric proposals. These points do not certify installed paving. */
(function(root){
  const categories={l:'Junção em L',t:'Junção em T',angulo:'Junção em ângulo',cruz:'Junção em +',fim:'Início/fim'};
  const arrangements=['Não informado','1','1x3','L','2x2','2x3','A','T','3x3','+','Outro'];
  const isLayer=l=>l?.data.purpose==='tactile_alert';
  const isPoint=d=>d?.symbol==='tactile_alert';
  const layerId=k=>'rotas-tatil-alerta-'+k;
  const dist=(a,b)=>Math.hypot(a[0]-b[0],a[1]-b[1]);
  const angle=(a,b)=>Math.acos(Math.max(-1,Math.min(1,a[0]*b[0]+a[1]*b[1])))*180/Math.PI;
  function classify(directions){
    const n=directions.length;
    if(n===1)return 'fim';
    if(n===2){const a=angle(...directions);return a>150?null:Math.abs(a-90)<=15?'l':'angulo';}
    if(n===3){
      for(let i=0;i<3;i++)for(let j=i+1;j<3;j++)if(angle(directions[i],directions[j])>=165){const k=3-i-j;if(Math.abs(angle(directions[i],directions[k])-90)<=15)return 't';}
      return 'angulo';
    }
    if(n===4){for(let j=1;j<4;j++)if(angle(directions[0],directions[j])>=165){const rest=[1,2,3].filter(k=>k!==j);if(angle(directions[rest[0]],directions[rest[1]])>=165&&Math.abs(angle(directions[0],directions[rest[0]])-90)<=15)return 'cruz';}return 'angulo';}
    return n>0?'angulo':null;
  }
  function defaults(category,coordinate,automatic=false){return {type:'point',symbol:'tactile_alert',name:categories[category],alert_kind:category,estado:'Não avaliado',arranjo:'Não informado',review_status:automatic?'Proposto pela geometria':'Não revisado',geometry:{type:'Point',coordinates:coordinate},style:{color:'#FFD400',width:2}};}
  function infer(records,metric,geographic,tolerance=.1){
    const lines=records.filter(e=>!e.deleted&&e.kind==='feature'&&e.data.type==='route'&&e.data.piso_tatil&&e.data.geometry?.type==='LineString').map(e=>{
      const p=e.data.geometry.coordinates.map(metric),s=[0];for(let i=1;i<p.length;i++)s.push(s.at(-1)+dist(p[i-1],p[i]));return {e,p,s,length:s.at(-1)};
    }).filter(l=>l.length>1e-6);
    const candidates=[];
    function add(p){if(!candidates.some(q=>dist(p,q)<=tolerance))candidates.push([...p]);}
    for(const l of lines){add(l.p[0]);add(l.p.at(-1));for(let i=1;i<l.p.length-1;i++){const a=l.p[i-1].map((v,k)=>v-l.p[i][k]),b=l.p[i+1].map((v,k)=>v-l.p[i][k]),la=Math.hypot(...a),lb=Math.hypot(...b);if(la>1e-6&&lb>1e-6&&angle(a.map(v=>v/la),b.map(v=>v/lb))<=150)add(l.p[i]);}}
    const cross=(a,b)=>a[0]*b[1]-a[1]*b[0],sub=(a,b)=>a.map((v,k)=>v-b[k]);
    // Detect interior crossings as proposals, without joining or splitting routes.
    for(let i=0;i<lines.length;i++)for(let j=i+1;j<lines.length;j++){
      const a=lines[i].p,b=lines[j].p;
      for(let x=1;x<a.length;x++)for(let y=1;y<b.length;y++){
        const u=sub(a[x],a[x-1]),v=sub(b[y],b[y-1]),den=cross(u,v);if(Math.abs(den)<1e-10)continue;
        const w=sub(b[y-1],a[x-1]),t=cross(w,v)/den,z=cross(w,u)/den;if(t>=0&&t<=1&&z>=0&&z<=1)add(a[x-1].map((k,n)=>k+t*u[n]));
      }
    }
    function nearest(l,p){let best={distance:Infinity};for(let i=1;i<l.p.length;i++){const a=l.p[i-1],b=l.p[i],v=sub(b,a),len=dist(a,b);if(len<1e-9)continue;const t=Math.max(0,Math.min(1,((p[0]-a[0])*v[0]+(p[1]-a[1])*v[1])/(len*len))),q=a.map((n,k)=>n+t*v[k]),d=dist(p,q);if(d<best.distance)best={distance:d,at:l.s[i-1]+t*len,point:q};}return best;}
    function at(l,s){for(let i=1;i<l.p.length;i++)if(s<=l.s[i]){const t=(s-l.s[i-1])/(l.s[i]-l.s[i-1]||1);return l.p[i-1].map((v,k)=>v+t*(l.p[i][k]-v));}return l.p.at(-1);}
    const result=[];
    for(const p of candidates){
      const directions=[],sources=[],interiors=[];
      for(const l of lines){const near=nearest(l,p);if(near.distance>tolerance)continue;sources.push({id:l.e.id,rev:l.e.rev,number:l.e.data.number});if(near.at>tolerance&&near.at<l.length-tolerance)interiors.push(l.e.id);
        for(const sign of [-1,1]){const available=sign<0?near.at:l.length-near.at;if(available<=tolerance)continue;const q=at(l,near.at+sign*Math.min(.3,available)),v=sub(q,near.point),len=Math.hypot(...v);if(len<1e-8)continue;const d=v.map(n=>n/len);if(!directions.some(old=>angle(old,d)<3))directions.push(d);}
      }
      const kind=classify(directions);if(!kind)continue;
      result.push({kind,coordinate:geographic(p),sources,branches:directions.length,angles:directions.flatMap((d,i)=>directions.slice(i+1).map(q=>angle(d,q))),interior_crossing:interiors.length>=2});
    }
    return result;
  }
  root.TactileAlerts={categories,arrangements,isLayer,isPoint,layerId,classify,defaults,infer};
  if(typeof module!=='undefined')module.exports=root.TactileAlerts;
})(typeof window==='undefined'?globalThis:window);
