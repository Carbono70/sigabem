/* Uphill direction follows coordinate order, including sampled curves.
   Missing grade means not recorded, never an assertion that terrain is flat. */
(function(root){
  function grade(data){return data.type==='route'&&data.rampa?'rampa':data.slope_grade}
  function enabled(data){return ['leve','moderado','alto','rampa'].includes(grade(data))}
  function arrows(points,grade,direction,resolution){
    if(!['forward','reverse'].includes(direction)||!['leve','moderado','alto','rampa'].includes(grade)||points.length<2||!(resolution>0))return [];
    const parts=[];let total=0;
    for(let i=1;i<points.length;i++){
      const a=points[i-1],b=points[i],length=Math.hypot(b[0]-a[0],b[1]-a[1]);
      if(length>0){parts.push({a,b,length,start:total});total+=length}
    }
    if(!total)return [];
    const count=['alto','rampa'].includes(grade)?3:grade==='moderado'?2:1,sign=direction==='reverse'?-1:1;
    // Scale down on short segments, retaining all symbols without protruding.
    const size=Math.min(10*resolution,total/(count*2+1));
    return Array.from({length:count},(_,i)=>{
      const distance=total*.55+(i-(count-1)/2)*size*1.5;
      const part=parts.find(p=>p.start+p.length>=distance)||parts.at(-1);
      const t=(distance-part.start)/part.length,x=part.a[0]+t*(part.b[0]-part.a[0]),y=part.a[1]+t*(part.b[1]-part.a[1]);
      const ux=(part.b[0]-part.a[0])/part.length*sign,uy=(part.b[1]-part.a[1])/part.length*sign;
      const at=(along,across)=>[x+ux*along-uy*across,y+uy*along+ux*across];
      // Closed right triangle: baseline follows the path; the tall end is uphill.
      return [at(-size*.5,0),at(size*.5,0),at(size*.5,size*.65),at(-size*.5,0)];
    });
  }
  // Choosing an endpoint edits the same value used by the symbols and form.
  function toward(points,click){
    if(points.length<2)return null;
    const a=points[0],b=points.at(-1),da=Math.hypot(click[0]-a[0],click[1]-a[1]),db=Math.hypot(click[0]-b[0],click[1]-b[1]);
    if(Math.hypot(b[0]-a[0],b[1]-a[1])<1e-8||Math.abs(da-db)<1e-8)return null;
    return db<da?'forward':'reverse';
  }
  function initialize(data,previous){
    if(enabled(data)&&!enabled(previous||{})&&!data.slope_direction)data.slope_direction='forward';
  }
  const help='<h3>Sentido da subida</h3><p>Os símbolos de plano inclinado e o campo Direção da subida usam a mesma informação: A → B ou B → A. A lateral alta do triângulo retângulo indica o lado mais alto da rampa. Use Indicar subida no mapa e clique no extremo para o qual se sobe. Alterar o campo atualiza os símbolos; indicar no mapa atualiza o campo. Ao mover ou girar o segmento, a direção acompanha seus extremos, inclusive nas curvas. Uma direção não definida não exibe símbolos. Isso não estabelece mão única de circulação.</p>';
  root.Slopes={enabled,arrows,grade,toward,initialize,help};
  if(typeof module!=='undefined')module.exports=root.Slopes;
})(typeof window==='undefined'?globalThis:window);
