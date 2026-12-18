// All display coordinates remain in the immutable scheme reference frame.
function drawReviewScheme(parent,a,schemes){
  const loc=a.location, ref=loc&&loc.method!=='text'?loc:a.context.scheme;
  const s=ref&&schemes.find(x=>x.data.scheme_id===ref.scheme_id&&x.data.scheme_version===ref.scheme_version&&x.sha256===ref.scheme_sha256)?.data;
  if(!s){node('p','Sem esquema espacial associado. A localização textual permanece disponível.',parent);return;}
  node('p',`${s.scheme_id} / ${s.scheme_version}. ${locationText(a)}. Não confirma posição física nem precisão GPS.`,parent);
  node('p',readableDescription(s.description),parent,{class:'original'});
  const buildings=s.buildings||[];
  node('p',buildings.length?'Prédios com silhueta de origem: '+buildings.map(b=>b.name||b.building_id).join('; ')+'. Vazios internos são preservados.':'Este esquema não contém silhuetas de prédios.',parent);
  const text=node('details',null,parent);node('summary','Segmentos e condições cadastradas',text);
  for(const seg of s.segments||[]){const flag=v=>v===true?'sim':v===false?'não':'não informada';node('p',`Segmento ${seg.number??seg.segment_id}. Rampa: ${flag(seg.ramp)}. Piso tátil: ${flag(seg.tactile_paving)}. Sentido da inclinação: ${seg.slope_direction??'não informado'}.`,text);}
  const controls=node('div',null,parent,{class:'scheme-controls'});
  const entire=node('button','Trajeto',controls,{class:'secondary',type:'button'}),section=node('button','Trecho',controls,{class:'secondary',type:'button'});
  const minus=node('button','Reduzir',controls,{class:'secondary',type:'button'}),plus=node('button','Ampliar',controls,{class:'secondary',type:'button'});
  const description=node('p','Trajeto completo. Grade global preservada.',parent,{'aria-live':'polite'});
  const wrap=node('div',null,parent,{class:'scheme-wrap',tabindex:'0','aria-label':'Esquema com rolagem; descrição equivalente acima'});
  function svg(tag,attrs,parent){const e=document.createElementNS('http://www.w3.org/2000/svg',tag);for(const[k,v]of Object.entries(attrs))e.setAttribute(k,v);parent.append(e);return e;}
  const root=svg('svg',{viewBox:'-30 -30 860 860',role:'img','aria-label':locationText(a)},wrap);let zoom=100;
  minus.onclick=()=>{zoom=Math.max(100,zoom-25);root.style.width=zoom+'%';};plus.onclick=()=>{zoom=Math.min(300,zoom+25);root.style.width=zoom+'%';};
  entire.onclick=()=>{root.setAttribute('viewBox','-30 -30 860 860');description.textContent='Trajeto completo. Grade global preservada.';};
  const ids=new Set((a.context.instructions||[]).map(i=>i.segment_id).filter(Boolean));
  const points=(s.segments||[]).filter(seg=>ids.has(seg.segment_id)).flatMap(seg=>seg.normalized_geometry||[]);
  section.disabled=points.length===0;
  section.onclick=()=>{const xs=points.map(p=>p[0]*800),ys=points.map(p=>p[1]*800);const x=Math.min(...xs)-40,y=Math.min(...ys)-40,w=Math.max(100,Math.max(...xs)-x+40),h=Math.max(100,Math.max(...ys)-y+40);root.setAttribute('viewBox',[x,y,w,h].join(' '));description.textContent='Recorte visual do trecho. As células continuam pertencendo à grade global; a marcação pode estar fora deste recorte.';};
  // Even-odd fill draws genuine holes, independent of ring winding.
  for(const b of buildings){const path=b.normalized_polygons.flatMap(poly=>poly.map(ring=>ring.map((p,i)=>(i?'L':'M')+p[0]*800+','+p[1]*800).join(' ')+' Z')).join(' ');const shape=svg('path',{d:path,class:'building-shape','fill-rule':'evenodd','clip-rule':'evenodd'},root);svg('title',{},shape).textContent=b.name||b.building_id;}
  const cols=s.grid.columns,rows=s.grid.rows;
  for(let i=0;i<=cols;i++)svg('line',{x1:i/cols*800,x2:i/cols*800,y1:0,y2:800,class:'grid-line'},root);
  for(let j=0;j<=rows;j++)svg('line',{y1:j/rows*800,y2:j/rows*800,x1:0,x2:800,class:'grid-line'},root);
  function column(n){let t='';for(n++;n;n=Math.floor((n-1)/26))t=String.fromCharCode(65+(n-1)%26)+t;return t;}
  for(let i=0;i<cols;i++)svg('text',{x:(i+.5)/cols*800,y:-8,'text-anchor':'middle'},root).textContent=column(i);
  for(let j=0;j<rows;j++)svg('text',{x:-8,y:(j+.5)/rows*800,'text-anchor':'end'},root).textContent=j+1;
  for(const [segments,style]of [[s.context_segments||[],'context-line'],[s.segments||[],'scheme-line']])for(const seg of segments){const pts=seg.normalized_geometry;if(pts)svg('polyline',{points:pts.map(p=>p.map(v=>v*800).join(',')).join(' '),class:style},root);}
  if(loc?.method==='cell'){const[x,y,x2,y2]=loc.uncertainty.normalized_bounds;svg('rect',{x:x*800,y:y*800,width:(x2-x)*800,height:(y2-y)*800,class:'cell-area'},root);}
  else if(loc?.position_normalized){svg('circle',{cx:loc.position_normalized[0]*800,cy:loc.position_normalized[1]*800,r:9,class:'approx-point'},root);node('p','Marcação pontual legada preservada como ponto aproximado. Não foi convertida em célula-área.',parent);}
}
