/* Background rendering profiles. Stored WGS84 feature coordinates are untouched. */
(function(root,factory){const api=factory();if(typeof module==='object'&&module.exports)module.exports=api;else root.RasterReference=api})(typeof globalThis==='object'?globalThis:this,function(){
  'use strict';
  function config(data){
    const profile=data.cartografo_reference;
    if(data.georeferencing_mode==='cartografo'&&profile?.type==='xyz'){
      if(profile.projection!=='EPSG:3857'||!profile.tiles||profile.minZoom!==18||profile.maxZoom!==21)throw new Error('Referência do Cartógrafo incompleta. Selecione o modo anterior.');
      return {type:'xyz',projection:profile.projection,minZoom:profile.minZoom,maxZoom:profile.maxZoom,tileSize:256,extent:profile.bbox_epsg4326,
        url:coord=>{const hash=coord&&profile.tiles[coord.join('/')];return hash?'/media/'+encodeURIComponent(hash):undefined}};
    }
    return {type:'image',projection:data.raster_projection||'EPSG:4326',extent:data.extent,url:'/media/'+encodeURIComponent(data.media_hash)};
  }
  function layer(ol,data,options,viewProjection){
    const c=config(data);
    if(c.type==='image')return new ol.layer.Image({...options,source:new ol.source.ImageStatic({url:c.url,imageExtent:c.extent,projection:c.projection})});
    const extent=ol.proj.transformExtent(c.extent,'EPSG:4326',viewProjection);
    return new ol.layer.Tile({...options,extent,source:new ol.source.XYZ({projection:c.projection,tileGrid:ol.tilegrid.createXYZ({minZoom:c.minZoom,maxZoom:c.maxZoom,tileSize:c.tileSize}),
      tileUrlFunction:c.url,wrapX:false,transition:0,reprojectionErrorThreshold:.1,interpolate:true})});
  }
  function terrainLegend(data){
    if(data?.purpose!=='terrain_reference')return '';
    const m=data.terrain_metadata||{},escape=value=>String(value??'Não informado').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
    const number=v=>Number.isFinite(v)?v.toLocaleString('pt-BR',{maximumFractionDigits:1}):'Não informado';
    return `<div class="terrain-legend"><p><strong>Altitude da fonte · metros</strong></p><div aria-label="Escala de altitude: baixa a alta" style="height:12px;background:linear-gradient(to right,#277b8e,#68b89a,#c8d58b,#dec27e,#b37a58)"></div><p>${number(m.minimum_m)} m → ${number(m.maximum_m)} m · sombreado ilustrativo</p><p class="mini">${escape(m.source)}<br>Levantamento: ${escape(m.survey_year)} · grade ≈ ${number(m.grid_spacing_approx_m)} m<br>Datum vertical: ${escape(m.vertical_datum)}<br>Precisão vertical: ${Number.isFinite(m.vertical_accuracy_m)?number(m.vertical_accuracy_m)+' m':'não informada'}</p><p class="property-hint">Referência visual interpolada. Vazios são transparentes. Não altera aclives, acessibilidade ou rotas.</p><p><a href="/media/${encodeURIComponent(data.terrain_grid_media_hash)}" download="relevo-mdt-grade.json">Baixar grade de altitudes</a></p></div>`;
  }
  return {config,layer,terrainLegend};
});
