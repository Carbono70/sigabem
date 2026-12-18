/* Drawing preview only: never writes field measurements or geometry. */
(function(root){
  const fmt=n=>n.toLocaleString('pt-BR',{minimumFractionDigits:2,maximumFractionDigits:2});
  function describe(mode,points,geometry,project){
    if(points.length<2)return 'Mova o cursor para medir o desenho.';
    const p=points.map(project),distance=(a,b)=>Math.hypot(b[0]-a[0],b[1]-a[1]);
    const edge=distance(p.at(-2),p.at(-1)),m=n=>fmt(n)+' m';
    if(['route','singleRoute'].includes(mode))return 'Comprimento: '+m(edge);
    const parts=[];
    if(['rect','square'].includes(mode)){
      const r=geometry.coordinates[0].map(project);
      parts.push(mode==='square'?'Lado: '+m(distance(r[0],r[1])):'Dimensões: '+m(distance(r[0],r[1]))+' × '+m(distance(r[1],r[2])));
    }else if(mode==='circle'){
      const radius=distance(p[0],p[1]);parts.push('Raio: '+m(radius),'Diâmetro: '+m(2*radius));
    }else if(mode==='hex')parts.push('Lado: '+m(distance(p[0],p[1])));
    else parts.push('Lado atual: '+m(edge));
    if(geometry.type==='Polygon'){
      const r=geometry.coordinates[0].map(project),o=r[0];let perimeter=0,twiceArea=0;
      for(let i=1;i<r.length;i++){const a=r[i-1],b=r[i];perimeter+=distance(a,b);twiceArea+=(a[0]-o[0])*(b[1]-o[1])-(b[0]-o[0])*(a[1]-o[1])}
      parts.push('Perímetro: '+m(perimeter),(mode==='cutout'?'Área do recorte: ':'Área: ')+fmt(Math.abs(twiceArea)/2)+' m²');
    }
    return parts.join(' · ');
  }
  root.DraftMeasurements={describe};if(typeof module!=='undefined')module.exports=root.DraftMeasurements;
})(typeof window==='undefined'?globalThis:window);
