/* Offline compass observations. Persist conversion context; never change geometry. */
(function(root){
  const fields=['compass_azimuth_deg','compass_reference','compass_date'];
  const axial=n=>{const v=((n%180)+180)%180;return v>90?v-180:v;};
  function today(){const d=new Date();return `${d.getFullYear()}-${String(d.getMonth()+1).padStart(2,'0')}-${String(d.getDate()).padStart(2,'0')}`;}
  function date(value){
    if(!/^\d{4}-\d{2}-\d{2}$/.test(value))throw Error('Informe a data da medição.');
    const d=new Date(value+'T00:00:00Z');
    if(!Number.isFinite(d.getTime())||d.toISOString().slice(0,10)!==value)throw Error('Data de medição inválida.');
    if(value<'2025-01-01'||value>'2029-12-31')throw Error('O modelo WMM2025 cobre 2025 a 2029. A leitura não foi gravada; use uma data nesse período.');
    return d;
  }
  function context(data,day=data.compass_date||today(),position=Geo.midpoint(data.geometry.coordinates)){
    const model=Geomagnetism.model(date(day));
    return {declination:model.point([position[1],position[0],0]).decl,date:day,position:[...position],model:'WMM2025',altitude_m:0};
  }
  function pair(value,reference,declination){
    return reference==='magnetic'?{magnetic:axial(value),geographic:axial(value+declination)}:
      {geographic:axial(value),magnetic:axial(value-declination)};
  }
  function apply(data,name,raw){
    if(name==='compass_reference'){
      if(!['magnetic','geographic'].includes(raw))throw Error('Referência da bússola inválida.');
      data.compass_reference=raw;
    }else if(name==='compass_date'){date(raw);data.compass_date=raw;}
    else if(name==='compass_azimuth_deg'){
      if(String(raw).trim()===''){
        for(const k of ['compass_azimuth_deg','measured_azimuth_deg','measured_magnetic_azimuth_deg','magnetic_declination_deg','magnetic_model','compass_location','magnetic_altitude_m'])delete data[k];
        return;
      }
      const n=Number(String(raw).replace(',','.'));if(!Number.isFinite(n))throw Error('Informe uma leitura numérica válida.');
      data.compass_azimuth_deg=axial(n);
    }else throw Error('Campo de bússola desconhecido.');
    if(!Number.isFinite(data.compass_azimuth_deg))return;
    const info=context(data,data.compass_date||today(),name==='compass_azimuth_deg'?undefined:data.compass_location||undefined);
    const ref=data.compass_reference||'magnetic',values=pair(data.compass_azimuth_deg,ref,info.declination);
    Object.assign(data,{compass_reference:ref,compass_date:info.date,compass_location:info.position,
      measured_azimuth_deg:values.geographic,measured_magnetic_azimuth_deg:values.magnetic,
      magnetic_declination_deg:info.declination,magnetic_model:info.model,magnetic_altitude_m:0});
  }
  function html(data,geographic){
    const fmt=n=>Number.isFinite(n)?axial(n).toLocaleString('pt-BR',{minimumFractionDigits:2,maximumFractionDigits:2})+'°':'Não informado';
    const output=(label,value)=>`<label class="field"><span>${label}</span><output>${value}</output></label>`;
    const day=data.compass_date||today(),ref=data.compass_reference||'magnetic';let info=null,error='';
    try{info=context(data,day);}catch(e){error=e.message;}
    const mag=geographic===null||!info?null:axial(geographic-info.declination);
    const value=Number.isFinite(data.compass_azimuth_deg)?axial(data.compass_azimuth_deg):'';
    const dateValue=/^\d{4}-\d{2}-\d{2}$/.test(day)?day:'';
    let result=output('Desenho · orientação geográfica',geographic===null?'Indefinida: extremos coincidentes':fmt(geographic))+
      output('Desenho · orientação magnética estimada',geographic===null?'Indefinida: extremos coincidentes':fmt(mag));
    result+=`<label class="field"><span>Referência da leitura digitada</span><select name="compass_reference"><option value="magnetic" ${ref==='magnetic'?'selected':''}>Magnética (bússola)</option><option value="geographic" ${ref==='geographic'?'selected':''}>Geográfica / norte verdadeiro</option></select></label><label class="field"><span>Data da medição / correção</span><input type="date" name="compass_date" min="2025-01-01" max="2029-12-31" value="${dateValue}"></label><label class="field"><span>Leitura da bússola em campo (°)</span><input type="number" step="any" name="compass_azimuth_deg" value="${value}" placeholder="Não informado"></label>`;
    result+=output('Campo · orientação geográfica',fmt(data.measured_azimuth_deg))+output('Campo · orientação magnética',fmt(data.measured_magnetic_azimuth_deg));
    if(Number.isFinite(data.measured_azimuth_deg)&&!Number.isFinite(data.compass_azimuth_deg))result+='<p class="property-hint">Valor geográfico anterior preservado. Não foi reinterpretado como leitura magnética.</p>';
    if(info){
      const decl=info.declination.toLocaleString('pt-BR',{minimumFractionDigits:2,maximumFractionDigits:2});
      result+=`<p class="property-hint">Declinação no desenho: ${decl}° em ${day.split('-').reverse().join('/')}. WMM2025, posição do segmento, altitude aproximada de 0 m. Geográfico = magnético + declinação.</p>`;
    }else result+=`<p class="property-hint">${error}</p>`;
    if(Number.isFinite(data.magnetic_declination_deg)&&Number.isFinite(data.compass_azimuth_deg))result+=`<p class="property-hint">Correção da medição registrada: ${data.magnetic_declination_deg.toFixed(2)}°; posição e data preservadas mesmo ao mover o desenho.</p>`;
    return result+'<p class="property-hint">Confira se o celular usa norte magnético ou verdadeiro. A correção não elimina interferências locais de metais e ímãs. Norte geográfico é diferente do norte da quadrícula UTM.</p>';
  }
  root.MagneticOrientation={fields,axial,today,context,pair,apply,html};
  if(typeof module!=='undefined')module.exports=root.MagneticOrientation;
})(typeof window==='undefined'?globalThis:window);
