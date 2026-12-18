/* Read-only presentation of existing photo associations. No persistence calls. */
(function(root,factory){const api=factory();if(typeof module==='object'&&module.exports)module.exports=api;else root.PoiPhotos=api})(typeof globalThis==='object'?globalThis:this,function(){
  'use strict';
  function groups(records,visible=()=>true){
    const result=new Map();
    for(const photo of records.values()){
      if(photo.deleted||photo.kind!=='photo'||photo.layer_id!=='poi-fotos'||!visible(photo))continue;
      const point=records.get(photo.data.feature_id);
      if(!point||point.deleted||point.kind!=='feature'||point.data.type!=='point'||point.data.geometry?.type!=='Point'||point.data.visible===false)continue;
      if(!result.has(point.id))result.set(point.id,{point,photos:[]});
      result.get(point.id).photos.push(photo);
    }
    for(const group of result.values())group.photos.sort((a,b)=>String(a.data.captured_at||'').localeCompare(String(b.data.captured_at||''))||a.id.localeCompare(b.id));
    return result;
  }
  const countLabel=n=>String(Math.max(0,Math.trunc(Number(n)||0)));
  function icon(n,angles=[]){return `<svg viewBox="6 -32 34 27" width="34" height="27" aria-hidden="true">${angles.filter(Number.isFinite).map(a=>`<g transform="translate(18.5 -16) rotate(${a*180/Math.PI})"><path class="poi-camera-direction" d="M0 -12 V-25 M-4 -20 L0 -25 L4 -20"/></g>`).join('')}<path class="poi-camera-leader" d="M7 -7 L11 -11"/><rect class="poi-camera-body" x="9" y="-23" width="19" height="14" rx="3"/><path class="poi-camera-top" d="M13 -23 L16 -27 H22 L25 -23 Z"/><circle class="poi-camera-lens" cx="18.5" cy="-16" r="4"/><circle class="poi-camera-badge" cx="29" cy="-23" r="7.5"/><text class="poi-camera-count" x="29" y="-20.3" text-anchor="middle">${countLabel(n)}</text></svg>`}
  // Canvas counterpart of the SVG, so the same markers are included in map PDFs.
  function drawIcon(ctx,x,y,n,black=false,alpha=1,angles=[]){
    const edge=black?'#111':'#5c204c',ink=black?'#111':'#8b2f72';
    ctx.save();ctx.translate(x,y);ctx.globalAlpha*=alpha;ctx.strokeStyle=edge;ctx.lineWidth=1.4;ctx.lineCap='round';
    for(const angle of angles.filter(Number.isFinite)){ctx.save();ctx.translate(18.5,-16);ctx.rotate(angle);ctx.beginPath();ctx.moveTo(0,-12);ctx.lineTo(0,-25);ctx.moveTo(-4,-20);ctx.lineTo(0,-25);ctx.lineTo(4,-20);ctx.stroke();ctx.restore()}
    ctx.beginPath();ctx.moveTo(7,-7);ctx.lineTo(11,-11);ctx.stroke();
    ctx.fillStyle='#fffdf7';ctx.lineWidth=1.7;ctx.beginPath();ctx.roundRect(9,-23,19,14,3);ctx.fill();ctx.stroke();
    ctx.fillStyle=ink;ctx.lineWidth=1;ctx.beginPath();ctx.moveTo(13,-23);ctx.lineTo(16,-27);ctx.lineTo(22,-27);ctx.lineTo(25,-23);ctx.closePath();ctx.fill();ctx.stroke();
    ctx.strokeStyle='#fffdf7';ctx.lineWidth=.9;ctx.beginPath();ctx.arc(18.5,-16,4,0,Math.PI*2);ctx.fill();ctx.stroke();
    ctx.fillStyle=black?'#111':'#d33b78';ctx.lineWidth=1.4;ctx.beginPath();ctx.arc(29,-23,7.5,0,Math.PI*2);ctx.fill();ctx.stroke();
    ctx.fillStyle='#fff';ctx.font='850 8px "Segoe UI",sans-serif';ctx.textAlign='center';ctx.fillText(countLabel(n),29,-20.3);ctx.restore();
  }
  function create(api){
    const overlays=new Map();let current=new Map(),grouped=new Set();
    const title=g=>g.point.data.name||g.point.data.short_name||g.point.data.source_id||'Ponto de interesse';
    const angles=g=>[...new Set(g.photos.map(p=>api.screenAngle?api.screenAngle(p.data):typeof p.data.direction_deg==='number'?p.data.direction_deg*Math.PI/180:null).filter(a=>typeof a==='number'&&Number.isFinite(a)))];
    function disconnect(entry){if(entry.feature)entry.feature.un('change',entry.follow);entry.feature=null}
    function prepare(){current=groups(api.records(),api.visible);grouped=new Set([...current.values()].flatMap(g=>g.photos.map(p=>p.id)))}
    function update(source){
      for(const [id,entry]of overlays)if(!current.has(id)){disconnect(entry);api.map.removeOverlay(entry.overlay);overlays.delete(id)}
      for(const [id,group]of current){
        let entry=overlays.get(id);
        if(!entry){
          const button=document.createElement('button');button.type='button';button.className='poi-photo-button';button.dataset.poiId=id;
          button.addEventListener('pointerdown',e=>e.stopPropagation());
          button.addEventListener('keydown',e=>{if(e.key==='Enter'||e.key===' ')e.stopPropagation()});
          button.onclick=e=>{e.stopPropagation();open(id).catch(api.error)};
          const overlay=new api.ol.Overlay({element:button,positioning:'top-left',offset:[6,-32],stopEvent:true,insertFirst:false});
          entry={button,overlay,feature:null,signature:null};overlays.set(id,entry);api.map.addOverlay(overlay);
        }
        const name=title(group),directions=angles(group),signature=name+'\n'+group.photos.length+'\n'+directions.join(',');
        if(entry.signature!==signature){entry.button.innerHTML=icon(group.photos.length,directions);const bearings=group.photos.filter(p=>typeof p.data.direction_deg==='number').map(p=>p.data.direction_deg+'°').join(', ');entry.button.setAttribute('aria-label',`Abrir ${group.photos.length} fotos associadas a ${name}. Azimutes: ${bearings||'não informados'}`);entry.button.title=`${name} · ${group.photos.length} fotos · Azimutes: ${bearings||'não informados'}`;entry.signature=signature}
        entry.button.style.opacity=api.opacity('poi-fotos');entry.button.classList.toggle('selected',api.selection().some(id=>id===group.point.id||group.photos.some(p=>p.id===id)));
        disconnect(entry);entry.feature=source.getFeatureById(id);
        entry.follow=()=>entry.overlay.setPosition(entry.feature?entry.feature.getGeometry().getCoordinates():api.metric(group.point.data.geometry.coordinates));
        entry.follow();if(entry.feature)entry.feature.on('change',entry.follow);
      }
    }
    function paint(ctx,black){for(const [id,group]of current){const entry=overlays.get(id),p=api.map.getPixelFromCoordinate(entry?.overlay.getPosition()||api.metric(group.point.data.geometry.coordinates));if(p)drawIcon(ctx,p[0],p[1],group.photos.length,black,api.opacity('poi-fotos'),angles(group))}}
    async function open(id,photoId){
      if(!api.canOpen())return;
      const group=groups(api.records()).get(id);if(!group)return;
      let index=Math.max(0,group.photos.findIndex(p=>p.id===photoId));const esc=api.escape;
      const media=p=>'/api/gallery/safe-image/'+encodeURIComponent(p.data.media_hash);
      const thumb=p=>'/api/gallery/safe-image/'+encodeURIComponent(p.data.media_hash);
      const result=api.modal('Fotos associadas ao ponto',`<section class="poi-gallery" aria-label="Galeria de fotos"><h3>${esc(title(group))}</h3><div class="poi-gallery-frame"><img id="poi-gallery-image" alt=""><p id="poi-gallery-error" class="hidden" role="status">Não foi possível carregar esta foto. Os dados permanecem preservados.</p></div><div class="poi-gallery-nav"><button type="button" id="poi-photo-prev" aria-label="Foto anterior">← Anterior</button><span id="poi-photo-counter" role="status" aria-live="polite"></span><button type="button" id="poi-photo-next" aria-label="Próxima foto">Próxima →</button></div><div class="poi-gallery-thumbs" aria-label="Fotos deste ponto">${group.photos.map((p,i)=>`<button type="button" data-gallery-index="${i}" aria-label="Ver foto ${i+1} de ${group.photos.length}"><img src="${thumb(p)}" alt="" loading="lazy" decoding="async"><span>${i+1}</span></button>`).join('')}</div><p id="poi-photo-caption"></p><dl class="poi-photo-details"><div><dt>Capturada em</dt><dd id="poi-photo-date"></dd></div><div><dt>Direção</dt><dd id="poi-photo-direction"></dd></div></dl><a id="poi-photo-original" target="_blank" rel="noopener">Abrir cópia com borramento ↗</a></section>`,[['cancel','Fechar'],['point','Selecionar ponto'],['edit','Editar dados da foto','primary']]);
      const get=id=>document.getElementById(id),image=get('poi-gallery-image');
      function show(){
        const p=group.photos[index],d=p.data;get('poi-photo-counter').textContent=`${index+1} de ${group.photos.length}`;
        get('poi-photo-prev').disabled=index===0;get('poi-photo-next').disabled=index===group.photos.length-1;
        get('poi-gallery-error').classList.add('hidden');image.hidden=false;image.alt=`${title(group)} — foto ${index+1} de ${group.photos.length}`;image.src=media(p);
        get('poi-photo-caption').textContent=d.caption||d.comment||'';
        const captured=new Date(d.captured_at);get('poi-photo-date').textContent=d.captured_at?(Number.isNaN(captured.getTime())?d.captured_at:captured.toLocaleString('pt-BR')):'Não informada';
        get('poi-photo-direction').textContent=d.direction_deg==null?'Não informada':`${d.direction_deg}°`;
        get('poi-photo-original').href=media(p);
        document.querySelectorAll('[data-gallery-index]').forEach(b=>{const active=Number(b.dataset.galleryIndex)===index;b.setAttribute('aria-pressed',String(active));b.classList.toggle('active',active)});
      }
      image.onerror=()=>{image.hidden=true;get('poi-gallery-error').classList.remove('hidden')};
      get('poi-photo-prev').onclick=()=>{if(index>0){index--;show()}};get('poi-photo-next').onclick=()=>{if(index<group.photos.length-1){index++;show()}};
      document.querySelectorAll('[data-gallery-index]').forEach(b=>{b.onclick=()=>{index=Number(b.dataset.galleryIndex);show()}});
      const key=e=>{if(e.key==='ArrowLeft'||e.key==='ArrowRight'){e.preventDefault();e.stopPropagation();index=Math.max(0,Math.min(group.photos.length-1,index+(e.key==='ArrowRight'?1:-1)));show()}};
      get('modal').addEventListener('keydown',key);show();
      let action;try{action=await result}finally{get('modal').removeEventListener('keydown',key);image.onerror=null}
      if(action.action==='edit'||action.action==='point')await api.select(action.action==='point'?id:group.photos[index].id);
    }
    return {prepare,update,paint,open,isGrouped:id=>grouped.has(id)};
  }
  return {groups,icon,drawIcon,create};
});
