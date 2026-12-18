"use strict";
let savedInspectionsRecord=null,savedInspectionsSource=null,savedInspectionsBusy=false,savedInspectionsSequence=0;
function savedInspectionContext(){return narrativeRecord?JSON.stringify({narrative_key:narrativeRecord.key,narrative_sha256:narrativeRecord.sha256}):null}
function savedInspectionGuard(){cutGuard();if(assessmentDraft)throw Error("Salve ou descarte a avaliação aberta antes de trocar a inspeção");if(assessmentSaving||inspectionBusy||comparisonBusy||dossierBusy||consumerStartBusy)throw Error("Aguarde a operação em andamento antes de trocar a inspeção")}
function renderSavedInspections(){
 const context=savedInspectionContext();if(context!==savedInspectionsSource){savedInspectionsSource=context;savedInspectionsRecord=null;savedInspectionsBusy=false;savedInspectionsSequence++}
 const selected=$("savedInspectionChoice").value;$("savedInspectionChoice").replaceChildren();node("option","Selecione uma inspeção",$("savedInspectionChoice")).value="";
 for(const row of savedInspectionsRecord?.inspections||[]){const option=node("option",`${row.occurrences} ocorrências · ${row.structural_checks} verificações estruturais · ${row.key.slice(0,8)}`,$("savedInspectionChoice"));option.value=row.key}
 if(savedInspectionsRecord?.inspections.some(r=>r.key===selected))$("savedInspectionChoice").value=selected;
 $("refreshSavedInspections").disabled=!context||savedInspectionsBusy;$("savedInspectionChoice").disabled=savedInspectionsBusy||!savedInspectionsRecord?.inspections.length;$("openSavedInspection").disabled=savedInspectionsBusy||!$("savedInspectionChoice").value;
 $("savedInspectionsInfo").textContent=savedInspectionsBusy?"Consultando inspeções salvas…":savedInspectionsRecord?`${savedInspectionsRecord.inspections.length} relatório(s) desta narrativa; ${savedInspectionsRecord.issues.length} registro(s) com problema. Ocorrências podem repetir um mesmo problema; não são aprovações.`:"Abra uma narrativa e consulte suas inspeções salvas.";
}
async function refreshSavedInspections(){
 renderSavedInspections();const key=narrativeRecord?.key,context=savedInspectionContext();if(!key)return;const sequence=++savedInspectionsSequence;savedInspectionsBusy=true;renderSavedInspections();
 try{const result=await api("/api/inspection-history/"+key);if(sequence!==savedInspectionsSequence||context!==savedInspectionContext())return;
  if(JSON.stringify(result.source)!==context)throw Error("O histórico não pertence à narrativa inspecionada");savedInspectionsRecord=result;
 }finally{if(sequence===savedInspectionsSequence){savedInspectionsBusy=false;renderSavedInspections()}}
}
async function openSavedInspection(){
 savedInspectionGuard();const key=$("savedInspectionChoice").value,context=savedInspectionContext();
 if(!key||context!==savedInspectionsSource||!savedInspectionsRecord?.inspections.some(r=>r.key===key))throw Error("Consulte e selecione uma inspeção desta narrativa");
 const sequence=++savedInspectionsSequence,token=++inspectionSequence;savedInspectionsBusy=true;renderSavedInspections();
 const current=()=>sequence===savedInspectionsSequence&&context===savedInspectionContext()&&token===inspectionSequence;
 try{const record=await api("/api/inspections/"+key);if(!current())return;savedInspectionGuard();
  if(record.key!==key||record.narrative_key!==narrativeRecord.key||record.report.narrative_sha256!==narrativeRecord.sha256)throw Error("A inspeção não pertence à narrativa aberta");
  inspectionRecord=record;inspectionPage=0;renderInspection();await loadAssessments(key);if(!current()||inspectionRecord?.key!==key)return;await loadComparisonSources(key);
  if(current()&&inspectionRecord?.key===key)setStatus("Inspeção salva reaberta com suas evidências e histórico de avaliações, sem criar decisões ou conceder aprovação.");
 }finally{if(sequence===savedInspectionsSequence){savedInspectionsBusy=false;renderSavedInspections()}}
}
$("refreshSavedInspections").onclick=act(refreshSavedInspections);$("openSavedInspection").onclick=act(openSavedInspection);$("savedInspectionChoice").onchange=()=>{$("openSavedInspection").disabled=savedInspectionsBusy||!$("savedInspectionChoice").value};renderSavedInspections();
