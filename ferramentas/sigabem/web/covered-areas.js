/* Covered outdoor footprints are polygons with optional real interior rings. */
(function(root){
  const isLayer=l=>l?.data.purpose==='covered_areas'||l?.id==='edificacoes-pilotis-passagens-cobertas';
  const style=()=>({color:'#858585',width:1.3,dashed:true,fill:'#80808008',hatch:'diagonal'});
  const cross=(a,b,c)=>(b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0]);
  const on=(a,b,p)=>Math.abs(cross(a,b,p))<1e-8&&p[0]>=Math.min(a[0],b[0])-1e-8&&p[0]<=Math.max(a[0],b[0])+1e-8&&p[1]>=Math.min(a[1],b[1])-1e-8&&p[1]<=Math.max(a[1],b[1])+1e-8;
  function intersects(a,b,c,d){return on(a,b,c)||on(a,b,d)||on(c,d,a)||on(c,d,b)||(cross(a,b,c)*cross(a,b,d)<0&&cross(c,d,a)*cross(c,d,b)<0)}
  function inside(p,r){let yes=false;for(let i=0,j=r.length-2;i<r.length-1;j=i++){const a=r[i],b=r[j];if(on(a,b,p))return false;if((a[1]>p[1])!==(b[1]>p[1])&&p[0]<(b[0]-a[0])*(p[1]-a[1])/(b[1]-a[1])+a[0])yes=!yes}return yes}
  function validate(geometry,project){
    if(geometry.type!=='Polygon')throw Error('Selecione uma única forma para criar o recorte.');
    const rings=geometry.coordinates.map(r=>r.map(project));
    for(const r of rings){
      if(r.length<4||Math.hypot(r[0][0]-r.at(-1)[0],r[0][1]-r.at(-1)[1])>1e-6)throw Error('Feche o contorno com pelo menos três vértices.');
      let area=0;const o=r[0];for(let i=0;i<r.length-1;i++){
        const a=r[i],b=r[i+1];area+=(a[0]-o[0])*(b[1]-o[1])-(b[0]-o[0])*(a[1]-o[1]);
        if(Math.hypot(a[0]-b[0],a[1]-b[1])<1e-6)throw Error('O contorno contém vértices repetidos.');
        for(let j=i+2;j<r.length-1;j++)if(!(i===0&&j===r.length-2)&&intersects(a,b,r[j],r[j+1]))throw Error('O contorno não pode cruzar a si mesmo.');
      }
      if(Math.abs(area)<1e-6)throw Error('O contorno precisa delimitar uma área.');
    }
    for(let i=1;i<rings.length;i++){
      if(!inside(rings[i][0],rings[0]))throw Error('O recorte deve ficar totalmente dentro da área coberta.');
      for(let j=0;j<i;j++){
        for(let a=0;a<rings[i].length-1;a++)for(let b=0;b<rings[j].length-1;b++)if(intersects(rings[i][a],rings[i][a+1],rings[j][b],rings[j][b+1]))throw Error('Os contornos não podem se tocar ou cruzar.');
        if(j>0&&(inside(rings[i][0],rings[j])||inside(rings[j][0],rings[i])))throw Error('Os recortes não podem se sobrepor.');
      }
    }
    return true;
  }
  function cut(data,points,project){const d=JSON.parse(JSON.stringify(data));d.geometry.coordinates.push([...points,points[0]]);validate(d.geometry,project);if(d.shape){d.original_shape=d.shape;delete d.shape}d.covered_area=true;d.style={...d.style,...style()};return d}
  let cached;
  function pattern(){if(cached)return cached;const c=document.createElement('canvas');c.width=c.height=12;const x=c.getContext('2d');x.fillStyle='rgba(128,128,128,0.025)';x.fillRect(0,0,12,12);x.strokeStyle='rgba(110,110,110,0.22)';x.lineWidth=1;x.beginPath();x.moveTo(-1,1);x.lineTo(1,-1);x.moveTo(0,12);x.lineTo(12,0);x.moveTo(11,13);x.lineTo(13,11);x.stroke();return cached=x.createPattern(c,'repeat')}
  const help='<h3>Pilotis e áreas cobertas</h3><p>Representa áreas cobertas externas: pilotis, passagens e projeções de cobertura. Use retângulo, quadrado, círculo, hexágono ou polígono livre. Todas aparecem com contorno pontilhado e hachura cinza sutil.</p><p>Área coberta com recorte: desenhe e selecione a forma externa; clique em Recortar área interna e desenhe o limite da parte que deve ficar vazia. Feche voltando ao primeiro vértice ou pressione Enter. É possível adicionar mais recortes. Eles devem ficar dentro da forma, sem se tocar ou se sobrepor. O recorte é preservado ao mover, girar, salvar e exportar. Use Desfazer para reverter o último recorte.</p>';
  root.CoveredAreas={isLayer,style,validate,cut,pattern,help};if(typeof module!=='undefined')module.exports=root.CoveredAreas;
})(typeof window==='undefined'?globalThis:window);
