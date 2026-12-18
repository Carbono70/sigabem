const kinds=['direcional','alerta'];
const colours=[['auto','Não informar'],['amarelo','Amarelo'],['vermelho','Vermelho'],['preto','Preto'],['cinza','Cinza'],['branco','Branco'],['azul','Azul'],['verde','Verde']];
export function createCalibration(api,notify){
  const root=document.getElementById('calibration-cards');let catalog=[];const cards={};
  for(const kind of kinds){
    const card=document.createElement('section');card.className='calibration-card';
    const title=document.createElement('h3');title.textContent=kind==='direcional'?'Blocos direcionais':'Blocos de alerta';card.append(title);
    const makeLabel=(text,control)=>{const label=document.createElement('label');label.textContent=text;label.append(control);card.append(label);return control;};
    const colour=document.createElement('select');colour.id=`colour-${kind}`;for(const [value,text]of colours)colour.add(new Option(text,value));makeLabel('Cor predominante',colour);
    const select=document.createElement('select');select.id=`reference-${kind}`;makeLabel('Foto do catálogo',select);
    const file=document.createElement('input');file.type='file';file.accept='.jpg,.jpeg,.png,.webp';file.id=`photo-${kind}`;makeLabel('Adicionar foto ao catálogo',file);
    const editor=document.createElement('div');editor.className='reference-editor';editor.hidden=true;card.append(editor);
    const nameLabel=document.createElement('label');nameLabel.textContent='Nome no catálogo';const name=document.createElement('input');name.maxLength=80;name.setAttribute('aria-label',`Nome da referência de ${kind}`);nameLabel.append(name);editor.append(nameLabel);
    const help=document.createElement('p');help.className='muted';help.textContent='Arraste sobre a foto para selecionar apenas o bloco, incluindo seu relevo. A área marcada é usada na comparação.';editor.append(help);
    const canvas=document.createElement('canvas');canvas.width=480;canvas.height=300;canvas.setAttribute('aria-label',`Área da foto de ${kind}`);canvas.className='reference-canvas';editor.append(canvas);
    const coords=document.createElement('details');const summary=document.createElement('summary');summary.textContent='Ajustar recorte por porcentagem';coords.append(summary);const fields=document.createElement('div');fields.className='crop-fields';coords.append(fields);editor.append(coords);
    const inputs=['Esquerda','Topo','Direita','Base'].map((text,index)=>{const label=document.createElement('label');label.textContent=text;const input=document.createElement('input');input.type='number';input.min=0;input.max=100;input.step=1;input.setAttribute('aria-label',`${text} da foto de ${kind} (%)`);label.append(input);fields.append(label);return input;});
    const actions=document.createElement('div');actions.className='reference-actions';const reset=document.createElement('button');reset.type='button';reset.className='quiet';reset.textContent='Foto inteira';const save=document.createElement('button');save.type='button';save.className='quiet';save.textContent='Salvar referência';actions.append(reset,save);editor.append(actions);
    const status=document.createElement('p');status.className='reference-status';status.setAttribute('aria-live','polite');card.append(status);root.append(card);
    const state={kind,colour,select,file,name,editor,canvas,inputs,save,status,item:null,image:null,crop:[0,0,1,1],dirty:false,pending:null,transform:null};cards[kind]=state;
    function draw(syncFields=true){const c=canvas.getContext('2d');c.clearRect(0,0,480,300);c.fillStyle='#e9eeeb';c.fillRect(0,0,480,300);if(!state.image)return;const image=state.image;const scale=Math.min(480/image.width,300/image.height);const width=image.width*scale,height=image.height*scale;const x=(480-width)/2,y=(300-height)/2;state.transform={x,y,width,height};c.drawImage(image,x,y,width,height);const [x0,y0,x1,y1]=state.crop;c.strokeStyle='#00b174';c.lineWidth=3;c.strokeRect(x+x0*width,y+y0*height,(x1-x0)*width,(y1-y0)*height);if(syncFields)for(let i=0;i<4;i++)inputs[i].value=Math.round(state.crop[i]*100);}
    function dirty(){state.dirty=true;status.textContent='Recorte ou nome alterado. Será salvo ao analisar, ou use “Salvar referência”.';}
    function show(item){state.item=item?structuredClone(item):null;editor.hidden=!item;state.dirty=false;state.image=null;if(!item){status.textContent='Sem foto: a análise usa os relevos e as juntas do vídeo.';return;}name.value=item.label;state.crop=[...item.crop];status.textContent=item.assessment?.warnings.join(' ')||'Referência disponível para reutilizar em outros vídeos.';const image=new Image();image.onload=()=>{if(state.item?.id===item.id){state.image=image;draw();}};image.onerror=()=>notify('Não foi possível abrir a foto do catálogo.');image.src=item.preview;}
    select.addEventListener('change',()=>show(catalog.find(item=>item.id===select.value)));
    name.addEventListener('input',dirty);reset.addEventListener('click',()=>{state.crop=[0,0,1,1];draw();dirty();});
    for(const [i,input]of inputs.entries())input.addEventListener('input',()=>{const n=Number(input.value);if(!Number.isFinite(n)||n<0||n>100)return;state.crop[i]=n/100;draw(false);dirty();});
    let start=null;
    function point(e){const box=canvas.getBoundingClientRect(),t=state.transform;return [Math.max(0,Math.min(1,((e.clientX-box.left)*480/box.width-t.x)/t.width)),Math.max(0,Math.min(1,((e.clientY-box.top)*300/box.height-t.y)/t.height))];}
    canvas.addEventListener('pointerdown',e=>{if(!state.transform)return;start=point(e);canvas.setPointerCapture(e.pointerId);});
    canvas.addEventListener('pointermove',e=>{if(!start)return;const p=point(e);state.crop=[Math.min(start[0],p[0]),Math.min(start[1],p[1]),Math.max(start[0],p[0]),Math.max(start[1],p[1])];draw();});
    canvas.addEventListener('pointerup',()=>{if(start){start=null;dirty();}});canvas.addEventListener('pointercancel',()=>{start=null;});
    state.saveChanges=async()=>{if(!state.item||!state.dirty)return;save.disabled=true;try{const item=await api(`/api/references/${state.item.id}`,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({label:name.value,crop:state.crop})});catalog=catalog.filter(x=>x.id!==item.id).concat(item);show(item);refreshSelects();status.textContent='Referência salva no catálogo.'+(item.assessment?.warnings.length?' '+item.assessment.warnings.join(' '):'');}finally{save.disabled=false;}};
    save.addEventListener('click',()=>{state.pending=state.saveChanges().catch(e=>notify(e.message)).finally(()=>state.pending=null);});
    file.addEventListener('change',()=>{const chosen=file.files[0];if(!chosen)return;if(chosen.size>16*1024**2){notify('A foto deve ter até 16 MB.');file.value='';return;}file.disabled=true;status.textContent='Adicionando foto ao catálogo local…';state.pending=(async()=>{try{const item=await api(`/api/references?kind=${kind}&name=${encodeURIComponent(chosen.name)}`,{method:'POST',body:chosen});catalog=catalog.filter(x=>x.id!==item.id).concat(item);state.item=item;refreshSelects();select.value=item.id;show(item);}catch(e){notify(e.message);}finally{file.disabled=false;file.value='';state.pending=null;}})();});
    state.show=show;
  }
  function refreshSelects(){for(const state of Object.values(cards)){const selected=state.item?.id||'';state.select.replaceChildren(new Option('Sem foto de referência',''));for(const item of catalog.filter(x=>x.kind===state.kind).sort((a,b)=>a.label.localeCompare(b.label)))state.select.add(new Option(item.label,item.id));state.select.value=selected;}}
  return {
    async init(){catalog=await api('/api/references');refreshSelects();for(const state of Object.values(cards))state.show(null);},
    async collect(){const result={};for(const state of Object.values(cards)){if(state.pending)await state.pending;await state.saveChanges();const colour=state.colour.value,reference=state.select.value;if(colour!=='auto'||reference)result[state.kind]={colour,reference:reference||null};}return result;}
  };
}
