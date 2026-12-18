"use strict";
let savedDossiersRecord=null,savedDossiersSource=null,savedDossiersBusy=false,savedDossiersSequence=0;
function savedDossierContext(){const source=dossierSelection();return source?JSON.stringify(source):null}
function savedDossierGuard(){cutGuard();if(assessmentDraft)throw Error("Salve ou descarte a avaliação aberta antes de trocar o dossiê");if(assessmentSaving||assessmentLoading||comparisonBusy||comparisonLoading||dossierBusy||consumerStartBusy)throw Error("Aguarde a operação em andamento antes de trocar o dossiê")}
function renderSavedDossiers(){
 const context=savedDossierContext();if(context!==savedDossiersSource){savedDossiersSource=context;savedDossiersRecord=null;savedDossiersBusy=false;savedDossiersSequence++}
 const selected=$("savedDossierChoice").value;$("savedDossierChoice").replaceChildren();node("option","Selecione um dossiê",$("savedDossierChoice")).value="";
 for(const row of savedDossiersRecord?.dossiers||[]){const option=node("option",`${row.file_count} arquivos, incluindo manifesto · ${row.key.slice(0,8)}`,$("savedDossierChoice"));option.value=row.key}
 if(savedDossiersRecord?.dossiers.some(r=>r.key===selected))$("savedDossierChoice").value=selected;
 $("refreshSavedDossiers").disabled=!context||savedDossiersBusy;$("savedDossierChoice").disabled=savedDossiersBusy||!savedDossiersRecord?.dossiers.length;$("openSavedDossier").disabled=savedDossiersBusy||!$("savedDossierChoice").value;
 $("savedDossiersInfo").textContent=savedDossiersBusy?"Conferindo dossiês salvos e suas fontes…":savedDossiersRecord?`${savedDossiersRecord.dossiers.length} dossiê(s) desta seleção; ${savedDossiersRecord.issues.length} registro(s) com problema. Nenhum foi aberto automaticamente.`:"Selecione as fontes da inspeção e consulte os dossiês salvos.";
}
async function refreshSavedDossiers(){
 renderSavedDossiers();const sources=dossierSelection(),context=savedDossierContext();if(!sources)return;const sequence=++savedDossiersSequence;savedDossiersBusy=true;renderSavedDossiers();
 try{const query=new URLSearchParams();for(const k of ["assessment_key","comparison_key"])if(sources[k])query.set(k,sources[k]);const suffix=query.toString()?"?"+query.toString():"";const result=await api("/api/dossier-history/"+sources.inspection_key+suffix);
  if(sequence!==savedDossiersSequence||context!==savedDossierContext())return;if(JSON.stringify(result.sources)!==context)throw Error("Os dossiês não pertencem às fontes selecionadas");savedDossiersRecord=result;
 }finally{if(sequence===savedDossiersSequence){savedDossiersBusy=false;renderSavedDossiers()}}
}
async function openSavedDossier(){
 savedDossierGuard();const key=$("savedDossierChoice").value,context=savedDossierContext();if(!key||context!==savedDossiersSource||!savedDossiersRecord?.dossiers.some(r=>r.key===key))throw Error("Consulte e selecione um dossiê destas fontes");
 const sequence=++savedDossiersSequence,token=++dossierSequence;savedDossiersBusy=true;renderSavedDossiers();const current=()=>sequence===savedDossiersSequence&&context===savedDossierContext()&&token===dossierSequence;
 try{const record=await api("/api/dossiers/"+key);if(!current())return;savedDossierGuard();if(record.key!==key||JSON.stringify(record.sources)!==context)throw Error("O dossiê não pertence às fontes selecionadas");dossierRecord=record;renderDossier();await loadConsumerHistory(key);
  if(current()&&dossierRecord?.key===key)setStatus("Dossiê salvo reaberto e histórico de testes consultado, sem gerar outro arquivo, iniciar teste ou conceder aprovação.");
 }finally{if(sequence===savedDossiersSequence){savedDossiersBusy=false;renderSavedDossiers()}}
}
$("refreshSavedDossiers").onclick=act(refreshSavedDossiers);$("openSavedDossier").onclick=act(openSavedDossier);$("savedDossierChoice").onchange=()=>{$("openSavedDossier").disabled=savedDossiersBusy||!$("savedDossierChoice").value};renderSavedDossiers();
