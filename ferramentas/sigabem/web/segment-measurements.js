/* Derived measurements never modify the geometry or overwrite field observations. */
(function(root){
  const fields=['measured_length_m','measured_azimuth_deg','tactile_block_count'];
  // Axial orientation: reversing endpoints describes the same line. Prefer +90.
  function axial(n){const v=((n%180)+180)%180;return v>90?v-180:v;}
  function apparent(data){
    const c=data.geometry.coordinates,a=c[0],b=c.at(-1),rad=Math.PI/180;
    const lat1=a[1]*rad,lat2=b[1]*rad,dl=(b[0]-a[0])*rad;
    // Local north/east components at mean latitude give a symmetric A/B axis.
    const azimuth=Geo.distance(Geo.metric(a),Geo.metric(b))<1e-6?null:
      axial(Math.atan2(dl*Math.cos((lat1+lat2)/2),lat2-lat1)/rad);
    return {length_m:Geo.length(c),azimuth_deg:azimuth};
  }
  function parse(name,raw){
    if(!fields.includes(name))throw Error('Campo de medição desconhecido.');
    if(String(raw).trim()==='')return null;
    const n=Number(String(raw).replace(',','.'));
    if(!Number.isFinite(n))throw Error('Informe uma medida numérica válida.');
    if(name==='measured_length_m'&&n<=0)throw Error('O comprimento medido deve ser maior que zero.');
    if(name==='tactile_block_count'&&(!Number.isSafeInteger(n)||n<0))throw Error('Informe uma quantidade inteira de blocos, igual ou maior que zero.');
    return name==='measured_azimuth_deg'?axial(n):n;
  }
  function html(data){
    const m=apparent(data),fmt=n=>n.toLocaleString('pt-BR',{minimumFractionDigits:2,maximumFractionDigits:2});
    const input=(label,name,step,min,max)=>`<label class="field"><span>${label}</span><input type="number" name="${name}" step="${step}" ${min===undefined?'':`min="${min}"`} ${max===undefined?'':`max="${max}"`} value="${Number.isFinite(data[name])?(name==='measured_azimuth_deg'?axial(data[name]):data[name]):''}" placeholder="Não informado"></label>`;
    return `<div class="property-section"><h4>Medidas e orientação</h4><label class="field"><span>Comprimento aparente (desenho)</span><output>${fmt(m.length_m)} m</output></label>${input('Comprimento medido em campo (m)','measured_length_m','any',0)}${MagneticOrientation.html(data,m.azimuth_deg)}${data.piso_tatil?input('Quantidade de blocos táteis','tactile_block_count',1,0):'<p class="property-hint">Quantidade de blocos: aplicável apenas a caminho tátil.</p>'}<p class="property-hint">Comprimento calculado ao longo do desenho, em metros. Orientação da linha, sem sentido A/B: 0° norte–sul; +90° leste–oeste. Valores reduzidos entre −90° e +90° (leste–oeste sempre +90°). Exemplo: 130° vira −50°. Nas curvas, usamos a reta entre os extremos. Referência: norte geográfico.</p><p class="property-hint">Os valores de campo são registros independentes: não movem, giram ou redimensionam o segmento. Campo vazio significa não informado.</p></div>`;
  }
  root.SegmentMeasurements={fields,axial,apparent,parse,html};
  if(typeof module!=='undefined')module.exports=root.SegmentMeasurements;
})(typeof window==='undefined'?globalThis:window);
