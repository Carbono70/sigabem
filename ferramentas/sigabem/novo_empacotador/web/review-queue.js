"use strict";
let reviewQueueRecord=null,reviewQueueBusy=false,reviewQueueLoadingKey=null,reviewQueueSequence=0,reviewQueuePage=0;
function reviewQueueMatches(record){return !!record&&record.source.narrative_key===narrativeRecord?.key&&record.source.candidate_key===candidateRecord?.key&&record.source.base_plan_key===actionPlanRecord?.key&&record.source.review_key===(actionReviewRecord?.key||null)}
function queueLocalityName(request,role){
 const snapshot=inspectionMapRecord?.snapshot;return snapshot?.localities?.find(x=>x.id===request[role+"_locality_id"])?.name||snapshot?.pois?.find(x=>x.id===request[role+"_id"])?.name||request[role+"_id"];
}
function queueSegmentLabel(step){if(!step)return "destino final";const segment=inspectionMapRecord?.snapshot.segments.find(s=>s.id===step.segment_id);return "segmento "+(segment?.number??step.segment_id)+(step.direction==="forward"?" (A → B)":" (B → A)")}
function renderReviewQueue(){
 if(reviewQueueLoadingKey&&reviewQueueLoadingKey!==narrativeRecord?.key){reviewQueueSequence++;reviewQueueBusy=false;reviewQueueLoadingKey=null}
 if(reviewQueueRecord&&!reviewQueueMatches(reviewQueueRecord)){reviewQueueRecord=null;reviewQueuePage=0;reviewQueueSequence++;reviewQueueBusy=false}
 $("loadReviewQueue").disabled=!narrativeRecord||reviewQueueBusy;$("downloadReviewQueue").disabled=!reviewQueueRecord;
 const panel=$("reviewQueueGroups");panel.replaceChildren();const kind=$("reviewQueueKind").value;
 const groups=(reviewQueueRecord?.groups||[]).filter(g=>kind==="all"||g.kind===kind);const pages=Math.max(1,Math.ceil(groups.length/10));reviewQueuePage=Math.min(reviewQueuePage,pages-1);
 $("reviewQueuePrevious").disabled=reviewQueuePage===0;$("reviewQueueNext").disabled=reviewQueuePage+1>=pages;$("reviewQueuePage").textContent=reviewQueueRecord?`Página ${reviewQueuePage+1} de ${pages}; ${groups.length} grupo(s).`:"";
 if(!reviewQueueRecord){$("reviewQueueInfo").textContent=reviewQueueBusy?"Consultando a narrativa congelada…":"Componha a narrativa e carregue a fila de pendências desta versão.";return}
 const c=reviewQueueRecord.counts;$("reviewQueueInfo").textContent=`${c.events_without_text} eventos sem texto: ${c.checkpoint_occurrences} fechamentos em ${c.checkpoint_contexts} contextos e ${c.initial_orientation_occurrences} orientações iniciais em ${c.initial_orientation_contexts} contextos. ${c.other_events_without_text} outros eventos sem texto, detalhados no arquivo. ${c.bound_departure_handoffs} partidas já vinculadas; continuam sujeitas à revisão.`;
 for(const g of groups.slice(reviewQueuePage*10,reviewQueuePage*10+10)){
  const card=node("article",undefined,panel);card.className="route-card";node("h4",`${g.title} · ${g.occurrence_count} ocorrência(s)`,card);node("p",g.decision,card);
  node("p",g.kind==="departure"?"Partida pelo "+queueSegmentLabel(g.context.first_oriented_segment):"Entrada pelo "+queueSegmentLabel(g.context.incoming)+"; saída: "+queueSegmentLabel(g.context.outgoing),card).className="help";
  const details=node("details",undefined,card);node("summary","Ocorrências e evidências deste contexto",details);
  for(const o of g.occurrences){const row=node("div",undefined,details);const pair=candidateRecord.candidate.package.pairs.find(p=>p.id===o.pair_id),alternative=o.alternative_index;
   node("p",`${queueLocalityName(o.request,"origin")} → ${queueLocalityName(o.request,"destination")} · alternativa ${alternative} · trecho ${o.section_index}`,row);
   if(o.last_movement)node("p",`Último deslocamento: ${actionDistance(o.last_movement.length_m)}. Comprimento original e sentido constam na evidência.`,row).className="help";
   const button=node("button","Localizar ocorrência no mapa",row);button.type="button";button.className="secondary";button.onclick=act(()=>locateQueueOccurrence(o));
   const evidence=node("details",undefined,row);node("summary","Fonte e dados desta ocorrência",evidence);node("pre",JSON.stringify(o,null,2),evidence);
  }
 }
}
async function loadReviewQueue(){
 renderReviewQueue();const key=narrativeRecord?.key;if(!key)return;const sequence=++reviewQueueSequence;reviewQueueLoadingKey=key;reviewQueueBusy=true;renderReviewQueue();
 try{const result=await api("/api/narrative-review-queue/"+key);if(sequence!==reviewQueueSequence||key!==narrativeRecord?.key||!reviewQueueMatches(result))return;reviewQueueRecord=result;reviewQueuePage=0}
 finally{if(sequence===reviewQueueSequence){reviewQueueBusy=false;reviewQueueLoadingKey=null;renderReviewQueue()}}
}
function locateQueueOccurrence(occurrence){
 cutGuard();if(reviewSaving||reuseSaving||reviewEditorDirty)throw Error("Salve ou cancele a edição aberta antes de localizar outra ocorrência");
 if(!reviewQueueMatches(reviewQueueRecord))throw Error("A fila não corresponde à narrativa inspecionada; carregue novamente");
 const valid=reviewQueueRecord.groups.some(g=>g.occurrences.some(o=>o===occurrence));if(!valid)throw Error("Ocorrência não pertence à fila carregada");
 const target=occurrence.target,pair=candidateRecord.candidate.package.pairs.find(p=>p.id===target.pair_id),route=pair?.routes.find(r=>r.id===target.route_id);
 if(!route)throw Error("Trajeto não pertence ao candidato inspecionado");
 currentPair=pair;currentRoute=route;currentChoice=null;currentSection=null;currentActionRoute=route.id;currentActionId=null;currentActionSegments=target.segment_ids.slice();
 renderRoutes();drawGraph();$("segmentInfo").textContent="Pendência de texto · trecho "+occurrence.section_index+" · nó "+target.node_id+". Confira as evidências antes de ajustar.";$("mapGraph").scrollIntoView({block:"center"});
}
$("loadReviewQueue").onclick=act(loadReviewQueue);
$("downloadReviewQueue").onclick=()=>{if(reviewQueueMatches(reviewQueueRecord))download(JSON.stringify(reviewQueueRecord,null,2),"fila-revisao-"+reviewQueueRecord.source.narrative_key+".json","application/json;charset=utf-8")};
$("reviewQueueKind").onchange=()=>{reviewQueuePage=0;renderReviewQueue()};
$("reviewQueuePrevious").onclick=()=>{reviewQueuePage=Math.max(0,reviewQueuePage-1);renderReviewQueue()};
$("reviewQueueNext").onclick=()=>{reviewQueuePage++;renderReviewQueue()};
renderReviewQueue();
