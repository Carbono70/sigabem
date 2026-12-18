/* Local accessible-parking markers; semantic attributes survive GeoJSON export. */
(function(root,factory){const api=factory();if(typeof module==='object'&&module.exports)module.exports=api;else root.Parking=api})(typeof globalThis==='object'?globalThis:this,function(){
  const isLayer=layer=>layer?.data.type==='mixed'&&layer.data.purpose==='parking';
  function point(coordinate){return {type:'point',name:'Vaga PCD',symbol:'parking_pcd',amenity:'parking_space',parking_space:'disabled',accessible_parking:true,geometry:{type:'Point',coordinates:[...coordinate]},style:{color:'#1765a8'}}}
  function icon(black=false,color='#1765a8'){
    const ink=/^#[0-9a-f]{6}$/i.test(color)?color:'#1765a8';
    const svg=`<svg xmlns="http://www.w3.org/2000/svg" width="40" height="40" viewBox="0 0 40 40"><rect x="1" y="1" width="38" height="38" rx="7" fill="${black?'#111111':ink}" stroke="white" stroke-width="2"/><circle cx="19" cy="8" r="3" fill="white"/><path d="M18 14v10h10l4 8M18 18h9M13 21a8 8 0 1 0 11 11" fill="none" stroke="white" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/></svg>`;
    return 'data:image/svg+xml;charset=utf-8,'+encodeURIComponent(svg);
  }
  function shapeStyle(layer){return isLayer(layer)?{color:'#777777',fill:'#d9d9d9',width:2}:{color:'#387f87',width:2}}
  return {isLayer,point,icon,shapeStyle};
});
