import {renderPavement} from '/pavement.js';
const $=id=>document.getElementById(id);let token='',data=null,points=[],frameTime=null;
const el=(tag,text)=>{const n=document.createElement(tag);if(text!==undefined)n.textContent=text;return n};
async function api(path,body,raw=false){const r=await fetch(path,body===undefined?{}:{method:'POST',headers:{'X-Local-Token':token,'Content-Type':raw?'application/octet-stream':'application/json'},body:raw?body:JSON.stringify(body)});const j=await r.json();if(!r.ok)throw Error(j.error);return j}
async function work(fn){try{$('status').textContent='Processando localmente…';await fn();$('status').textContent='Pronto.'}catch(e){$('status').textContent=e.message}}
function draw(){const svg=$('markers');svg.replaceChildren();svg.setAttribute('viewBox',`0 0 ${$('image').naturalWidth} ${$('image').naturalHeight}`);for(const [i,p]of points.entries()){const c=document.createElementNS('http://www.w3.org/2000/svg','circle');for(const [k,v]of Object.entries({cx:p[0],cy:p[1],r:5,fill:'#ffde00',stroke:'#000'}))c.setAttribute(k,v);svg.append(c);const t=document.createElementNS(c.namespaceURI,'text');t.setAttribute('x',p[0]+8);t.setAttribute('y',p[1]-8);t.setAttribute('fill','#f00');t.setAttribute('font-size','20');t.textContent=i+1;svg.append(t)}$('points').textContent=pointCount()?points.length+' de '+pointCount()+' pontos':'Sem marcações: avaliação do material e das condições.'}
let frameRequest=0, saving=false, activeLink=null;
const drafts=new Map();
const frameKey=t=>`${data.id}:${Number(t)}`;
function capture(){return {material:$('material').value,adjacent_material:$('adjacent').value,wetness:$('wet').value,conditions:[...document.querySelectorAll('#conditions input:checked')].map(x=>x.value),notes:$('notes').value,points:structuredClone(points),mode:modeInput.value,tile:$('tile').value,link:activeLink};}
function remember(){if(frameTime!==null)drafts.set(frameKey(frameTime),capture());}
function modeVisibility(){curveHelp.hidden=modeInput.value!=='turn';$('width-help').hidden=modeInput.value!=='width';$('width-options').hidden=modeInput.value!=='width';$('clear').hidden=modeInput.value==='none';}
function loadAssessment(t){
 const saved=[...data.review.observations].reverse().find(r=>r.seconds===t),draft=drafts.get(frameKey(t));
 const r=draft||saved||{};
 $('material').value=r.material||'unknown';$('adjacent').value=r.adjacent_material||'unknown';$('wet').value=r.wetness||'unknown';$('notes').value=r.notes||'';
 for(const c of document.querySelectorAll('#conditions input'))c.checked=(r.conditions||[]).includes(c.value);
 points=structuredClone(r.points||r.measurement?.points||[]);modeInput.value=r.mode||(r.measurement?(r.measurement.kind==='turn'?'turn':'width'):'none');$('tile').value=r.tile??r.measurement?.tile_cm??'';
 activeLink=r.link|| (r.automatic_review?{prediction_id:r.automatic_review.prediction_id,crop_id:r.automatic_review.crop_id,suggested_material:r.automatic_review.suggested_material}:null);
 modeVisibility();$('frame-state').textContent=draft?'Ficha mantida nesta sessão. Alterações só são gravadas ao salvar.':saved?'Última avaliação salva deste quadro carregada.':'Quadro sem avaliação: campos vazios ou não determinados.';
 frameSuggestions();
}
function frameSuggestions(){
 const host=$('frame-suggestions');host.replaceChildren();
 const crops=(data.automatic?.crops||[]).filter(c=>c.seconds===frameTime);
 if(!crops.length){host.append(el('p','Sem sugestão automática para este instante. Você pode preencher a avaliação visualmente.'));return;}
 host.append(el('h3','Sugestões para este quadro'),el('p','Confira se cada recorte mostra o pavimento que recebe as placas. Usar uma sugestão preenche apenas o material; sua avaliação só é registrada ao salvar a ficha.'));
 for(const c of crops){const row=el('div'),b=el('button',`Usar sugestão ${c.side==='left'?'da esquerda':'da direita'}`);b.dataset.useCrop=c.id;
 row.append(el('p',`${c.side==='left'?'Esquerda':'Direita'}: ${data.materials[c.suggested_material]} · ${c.signal==='weak'?'indícios fracos':c.signal==='moderate'?'indícios moderados':'indeterminado'}. ${c.reason||''}`));
 b.onclick=()=>{if(saving)return;$('material').value=c.suggested_material;activeLink={prediction_id:data.automatic.id,crop_id:c.id,suggested_material:c.suggested_material};$('frame-state').textContent='Sugestão aplicada a este quadro. Confirme ou corrija os campos e salve.';};row.append(b);host.append(row);}
}
async function frame(){
 if(saving)throw Error('Aguarde a gravação da ficha.');
 const t=Number($('seconds').value);if(!Number.isFinite(t)||t<0||t>=data.video.duration_seconds)throw Error('Instante fora do vídeo.');
 remember();const request=++frameRequest,videoId=data.id;frameTime=null;$('save').disabled=true;$('frame-title').textContent='Carregando quadro…';
 const img=new Image();
 try{await new Promise((resolve,reject)=>{img.onload=resolve;img.onerror=()=>reject(Error('Não foi possível carregar o quadro'));img.src=`/floor-frame/${videoId}?seconds=${t}`;});
 if(request!==frameRequest||videoId!==data.id)return;
 $('image').src=img.src;frameTime=t;$('seconds').value=t;$('frame-title').textContent=`Avaliação deste quadro — ${t.toFixed(2)} s`;loadAssessment(t);draw();$('save').disabled=false;
 }catch(e){if(request===frameRequest)$('frame-title').textContent='Quadro indisponível — selecione outro instante';throw e;}
}
function report(){overallReport();$('report').replaceChildren();for(const r of data.review.observations){const a=el('article');a.append(el('h3',`${r.seconds.toFixed(2)} s`),el('p',`Pavimento onde o piso tátil está instalado: ${data.materials[r.material]} · Pavimento vizinho: ${data.materials[r.adjacent_material]}`),el('p','Umidade: '+({unknown:'Não determinada',dry:'Seco',damp:'Úmido',wet:'Molhado'})[r.wetness]),el('p',r.conditions.map(x=>data.conditions[x]).join(' · ')||'Nenhuma condição marcada — não significa ausência de defeitos.'),el('p',r.notes));if(r.automatic_review)a.append(el('p','Sugestão automática preservada: '+data.materials[r.automatic_review.suggested_material]+' · decisão humana: '+({confirmed:'confirmada',corrected:'corrigida',undetermined:'indeterminada'})[r.automatic_review.decision]));if(r.measurement){const m=r.measurement;if(m.kind==='turn'){a.append(el('p',`Curva estimada: ${m.signed_turn_deg}° · ${m.convention}`),el('p',`Sensibilidade: ${m.click_sensitivity_deg.join(' a ')}°. ${m.limitations}`));$('report').append(a);continue;}a.append(el('p',`Largura estimada: ${(m.width_cm/100).toFixed(2)} m; esquerda: ${m.left_margin_cm} cm; direita: ${m.right_margin_cm} cm. Referência: ${m.tile_cm} cm.`),el('p',`Sensibilidade aos cliques: ${m.click_sensitivity_cm.join('–')} cm. ${m.limitations}`))}else a.append(el('p','Largura não medida (opcional; não impede a avaliação).'));$('report').append(a)}}
async function initialize(){attachMissionContext(data);frameTime=null;activeLink=null;$('seconds').value=0;$('workspace').hidden=false;$('source').textContent=(data.display_name||data.video.source_name)+` · ${data.video.duration_seconds.toFixed(1)} s`;$('seconds').max=Math.max(0,data.video.duration_seconds-.01);for(const id of ['material','adjacent','overall-material','overall-adjacent']){$(id).replaceChildren();for(const [k,v]of Object.entries(data.materials)){const o=el('option',v);o.value=k;$(id).append(o)}}$('conditions').replaceChildren();for(const [k,v]of Object.entries(data.conditions)){const l=el('label'),c=el('input');c.type='checkbox';c.value=k;l.append(c,document.createTextNode(v));$('conditions').append(l)}loadOverall();showPanel('overall');report();await frame();suggestions()}
$('upload').onchange=()=>work(async()=>{const f=$('upload').files[0];if(!f)return;const up=await api('/api/upload?name='+encodeURIComponent(f.name),f,true);data=await api('/api/floor/prepare',up);await initialize()});
$('image').onclick=e=>{if(frameTime===null||points.length>=pointCount())return;const r=e.target.getBoundingClientRect();points.push([(e.clientX-r.left)*e.target.naturalWidth/r.width,(e.clientY-r.top)*e.target.naturalHeight/r.height]);draw()};$('clear').onclick=()=>{points=[];draw()};$('frame').onclick=()=>work(frame);for(const [id,step]of [['previous',-5],['next',5]])$(id).onclick=()=>work(async()=>{$('seconds').value=Math.min(data.video.duration_seconds-.01,Math.max(0,Number($('seconds').value)+step));await frame()});
$('save').onclick=()=>work(async()=>{
 if(saving)return;if(frameTime===null)throw Error('Carregue um quadro.');if(points.length!==0&&points.length!==pointCount())throw Error('Complete os pontos do modo escolhido ou limpe para registrar sem medida.');
 const t=frameTime,values=capture(),request={revision:data.review.revision,seconds:t,measure_mode:values.mode,tile_cm:Number(values.tile),points:values.points,material:values.material,adjacent_material:values.adjacent_material,wetness:values.wetness,conditions:values.conditions,notes:values.notes};
 if(activeLink)request.automatic_review={prediction_id:activeLink.prediction_id,crop_id:activeLink.crop_id,decision:values.material==='unknown'?'undetermined':values.material===activeLink.suggested_material?'confirmed':'corrected'};
 saving=true;$('save').disabled=true;$('upload').disabled=true;
 try{data=await api(`/api/floor/${data.id}/review`,request);drafts.set(frameKey(t),values);report();suggestions();$('frame-state').textContent=`Avaliação de ${t.toFixed(2)} s salva. Novas alterações precisam ser salvas novamente.`;}
 finally{saving=false;$('save').disabled=false;$('upload').disabled=false;}
 });$('json').onclick=()=>{const url=URL.createObjectURL(new Blob([JSON.stringify(data,null,2)],{type:'application/json'})),a=el('a');a.href=url;a.download='piso-entorno-'+data.id.slice(0,12)+'.json';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000)};$('print').onclick=()=>window.print();work(async()=>{token=(await api('/api/status')).token;const key=new URLSearchParams(location.search).get('video');if(key){data=await api('/api/floor/'+encodeURIComponent(key));await initialize()}});



const modeLabel=document.createElement('label');modeLabel.textContent='Avaliação deste quadro — medidas opcionais';
const modeInput=document.createElement('select');modeInput.id='measure-mode';
for(const [value,label]of [['none','Somente material e condições · sem medir'],['width','Medir largura (opcional) · 6 pontos'],['turn','Ângulo de curva · 8 pontos']]){const o=document.createElement('option');o.value=value;o.textContent=label;modeInput.append(o);}
modeLabel.append(modeInput);document.getElementById('stage').before(modeLabel);
const curveHelp=document.createElement('p');curveHelp.textContent='Para curva: 1–4 cantos de uma placa quadrada (horário a partir do superior esquerdo); 5→6 linha de chegada na curva; 7→8 linha de saída. As duas setas seguem o sentido da caminhada. Use o mesmo plano e descreva os blocos da curva nas observações.';curveHelp.hidden=true;modeLabel.after(curveHelp);
modeInput.onchange=()=>{points=[];curveHelp.hidden=modeInput.value!=='turn';$('width-help').hidden=modeInput.value!=='width';$('width-options').hidden=modeInput.value!=='width';$('clear').hidden=modeInput.value==='none';draw();};
const pointCount=()=>modeInput.value==='none'?0:modeInput.value==='turn'?8:6;

function suggestions(){renderPavement(data,{api,onUpdate:latest=>{data=latest;report();frameSuggestions();},onFrame:async seconds=>{showPanel('frames');$('seconds').value=seconds;await frame();$('frame-assessment').scrollIntoView({behavior:'smooth',block:'start'});}});}

function showPanel(name){for(const n of ['overall','frames']){$(n+'-panel').hidden=n!==name;$('tab-'+n).setAttribute('aria-pressed',String(n===name));}}
$('tab-overall').onclick=()=>showPanel('overall');$('tab-frames').onclick=()=>showPanel('frames');
function loadOverall(){const r=data.review.overall||{};for(const [id,key] of [['material','material'],['adjacent','adjacent_material'],['wet','wetness'],['coverage','coverage']])$('overall-'+id).value=r[key]||'unknown';for(const key of ['variations','general_conditions','notes'])$('overall-'+key).value=r[key]||'';$('overall-status').textContent=r.saved_at?'Avaliação geral salva carregada.':'Ainda não há avaliação geral salva.';}
function overallReport(){
 const host=$('overall-report');host.replaceChildren();const r=data.review.overall;
 host.append(el('h2','Avaliação geral salva'));
 if(!r)host.append(el('p','Ainda não registrada. As avaliações dos quadros permanecem separadas.'));
 else{host.append(el('p',`Pavimento predominante: ${data.materials[r.material]} · Pavimento vizinho: ${data.materials[r.adjacent_material]}`),el('p','Umidade geral: '+({unknown:'Não determinada',dry:'Seco',damp:'Úmido',wet:'Molhado',mixed:'Variável'})[r.wetness]),el('p','Conferência: '+({unknown:'Não informada',partial:'Parte do vídeo / quadros amostrados',complete:'Vídeo completo'})[r.coverage]));for(const [key,label] of [['variations','Variações'],['general_conditions','Condições gerais'],['notes','Observações e incertezas']])host.append(el('p',label+': '+(r[key]||'Não informado')));host.append(el('p','Salva em '+new Date(r.saved_at).toLocaleString('pt-BR')+'. Avaliação visual, sem conclusão automática de conformidade.'));}
 const evidence=$('overall-evidence');evidence.replaceChildren();const latest=new Map();for(const row of data.review.observations)latest.set(row.seconds,row);
 if(!latest.size)evidence.append(el('p','Nenhum quadro avaliado ainda.'));
 for(const [seconds,row] of [...latest].sort((a,b)=>a[0]-b[0])){const p=el('p'),b=el('button',`${seconds.toFixed(2)} s — ${data.materials[row.material]}`);b.onclick=()=>work(async()=>{showPanel('frames');$('seconds').value=seconds;await frame();$('frame-assessment').scrollIntoView({block:'start'});});p.append(b,document.createTextNode(row.conditions.map(x=>data.conditions[x]).join(' · ')||'Sem condições marcadas'));evidence.append(p);}
}
$('save-overall').onclick=()=>work(async()=>{
 if(saving)throw Error('Aguarde a gravação em andamento.');
 const request={revision:data.review.revision,material:$('overall-material').value,adjacent_material:$('overall-adjacent').value,wetness:$('overall-wet').value,coverage:$('overall-coverage').value};for(const key of ['variations','general_conditions','notes'])request[key]=$('overall-'+key).value;
 saving=true;$('save-overall').disabled=true;$('upload').disabled=true;
 try{data=await api(`/api/floor/${data.id}/overall-review`,request);report();$('overall-status').textContent='Avaliação do vídeo inteiro salva. As avaliações dos quadros foram preservadas.';}
 finally{saving=false;$('save-overall').disabled=false;$('upload').disabled=false;}
});

function attachMissionContext(source){
 const missionContext=new URLSearchParams(location.search).get('mission')||source?.mission_id;
 document.getElementById('mission-context-link')?.remove();
 if(missionContext){const a=el('a','← Voltar ao croqui da missão');a.id='mission-context-link';a.href='/route?mission='+encodeURIComponent(missionContext);document.querySelector('main').prepend(a);}
}
