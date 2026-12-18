/* Camera azimuth: true north and map rotation are handled by projecting a nearby geodesic point. */
(function(root,factory){const api=factory();if(typeof module==='object'&&module.exports)module.exports=api;else root.PhotoBearing=api})(typeof globalThis==='object'?globalThis:this,function(){
  'use strict';
  function valid(v){return typeof v==='number'&&Number.isFinite(v)}
  function destination(ll, bearing, meters=20){
    const rad=Math.PI/180,lat=ll[1]*rad,lon=ll[0]*rad,b=bearing*rad,d=meters/6371008.8;
    const p=Math.asin(Math.sin(lat)*Math.cos(d)+Math.cos(lat)*Math.sin(d)*Math.cos(b));
    return [(lon+Math.atan2(Math.sin(b)*Math.sin(d)*Math.cos(lat),Math.cos(d)-Math.sin(lat)*Math.sin(p)))/rad,p/rad];
  }
  function angle(data,metric,pixel){
    if(!valid(data.direction_deg)||data.geometry?.type!=='Point')return null;
    const ll=data.geometry.coordinates,a=pixel(metric(ll)),b=pixel(metric(destination(ll,data.direction_deg)));
    if(!a||!b)return null;return Math.atan2(b[0]-a[0],a[1]-b[1]);
  }
  function draw(ctx,x,y,bearing,{chosen=false,color='#397b8e',black=false,alpha=1,azimuth=null}={}){
    ctx.save();ctx.translate(x,y);ctx.globalAlpha*=alpha;ctx.lineJoin='round';ctx.lineCap='round';
    if(valid(bearing)){
      ctx.save();ctx.rotate(bearing);
      if(chosen){ctx.beginPath();ctx.moveTo(0,0);ctx.arc(0,0,44,-Math.PI/2-.23,-Math.PI/2+.23);ctx.closePath();ctx.fillStyle=black?'#00000018':'#2b809b25';ctx.fill();ctx.strokeStyle=black?'#111':color;ctx.lineWidth=1;ctx.stroke()}
      ctx.beginPath();ctx.moveTo(0,-4);ctx.lineTo(0,chosen?-35:-19);ctx.strokeStyle='#fff';ctx.lineWidth=5;ctx.stroke();ctx.strokeStyle=black?'#111':color;ctx.lineWidth=2.4;ctx.stroke();
      ctx.beginPath();ctx.moveTo(-4,chosen?-29:-13);ctx.lineTo(0,chosen?-35:-19);ctx.lineTo(4,chosen?-29:-13);ctx.stroke();ctx.restore();
    }
    ctx.fillStyle=chosen?'#ffcf76':'#fffdf7';ctx.strokeStyle=black?'#111':color;ctx.lineWidth=1.6;
    ctx.beginPath();ctx.roundRect(-7,-5,14,10,2);ctx.fill();ctx.stroke();ctx.beginPath();ctx.arc(0,0,2.8,0,Math.PI*2);ctx.stroke();
    if(chosen){ctx.font='bold 12px Segoe UI';ctx.textAlign='center';const label=valid(azimuth)?`${Math.round(azimuth*10)/10}°`:'Azimute não informado';ctx.lineWidth=4;ctx.strokeStyle='#fff';ctx.strokeText(label,0,22);ctx.fillStyle=black?'#111':color;ctx.fillText(label,0,22)}
    ctx.restore();
  }
  return {valid,destination,angle,draw};
});
