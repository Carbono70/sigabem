"use strict";
let savedNarrativesRecord=null,savedNarrativesSource=null,savedNarrativesBusy=false,savedNarrativesSequence=0;
function savedNarrativesContext(){const source=narrativeSource();return source?JSON.stringify({candidate_key:candidateRecord?.key,...source}):null}
function savedNarrativeGuard(){
 cutGuard();if(guidanceReviewDirty||editorialDirty||packageHumanDirty||assessmentDraft)throw Error("Salve ou descarte a revisão aberta antes de trocar a narrativa");
 if(adaptationBusy||packagePreparationBusy||guidanceReviewBusy||editorialBusy||packageHumanBusy||assessmentSaving)throw Error("Aguarde a operação em andamento antes de trocar a narrativa");
}
function renderSavedNarratives(){
 const source=savedNarrativesContext();if(source!==savedNarrativesSource){savedNarrativesSource=source;savedNarrativesRecord=null;savedNarrativesBusy=false;savedNarrativesSequence++}
 const selected=$("savedNarrativeChoice").value;$("savedNarrativeChoice").replaceChildren();node("option","Selecione uma narrativa",$("savedNarrativeChoice")).value="";
 for(const row of savedNarrativesRecord?.narratives||[]){const option=node("option",`${row.route_count} trajetos · ${row.events_without_text} lacunas · ${row.departure_handoff_count} partidas vinculadas · ${row.key.slice(0,8)}`,$("savedNarrativeChoice"));option.value=row.key}
 if(savedNarrativesRecord?.narratives.some(r=>r.key===selected))$("savedNarrativeChoice").value=selected;
 $("refreshSavedNarratives").disabled=!source||savedNarrativesBusy;$("savedNarrativeChoice").disabled=savedNarrativesBusy||!savedNarrativesRecord?.narratives.length;
 $("openSavedNarrative").disabled=savedNarrativesBusy||!$("savedNarrativeChoice").value;
 $("savedNarrativesInfo").textContent=savedNarrativesBusy?"Consultando a biblioteca local…":savedNarrativesRecord?`${savedNarrativesRecord.narratives.length} narrativa(s) desta versão; ${savedNarrativesRecord.issues.length} registro(s) com problema. Nenhuma foi escolhida automaticamente.`:"Carregue o plano e a revisão e consulte suas narrativas salvas.";
}
async function refreshSavedNarratives(){
 renderSavedNarratives();const source=narrativeSource(),context=savedNarrativesContext();if(!source)return;
 const sequence=++savedNarrativesSequence;savedNarrativesBusy=true;renderSavedNarratives();
 try{const suffix=source.review_key?"?review_key="+encodeURIComponent(source.review_key):"";const result=await api("/api/narrative-history/"+source.base_plan_key+suffix);
  if(sequence!==savedNarrativesSequence||context!==savedNarrativesContext())return;
  if(JSON.stringify(result.source)!==context)throw Error("A biblioteca retornou outra versão de fontes");savedNarrativesRecord=result;
 }finally{if(sequence===savedNarrativesSequence){savedNarrativesBusy=false;renderSavedNarratives()}}
}
async function openSavedNarrative(){
 savedNarrativeGuard();const key=$("savedNarrativeChoice").value,context=savedNarrativesContext();
 if(!key||!savedNarrativesRecord?.narratives.some(r=>r.key===key)||context!==savedNarrativesSource)throw Error("Consulte e selecione uma narrativa desta versão");
 const sequence=++savedNarrativesSequence,narrativeToken=++narrativeSequence;savedNarrativesBusy=true;renderSavedNarratives();
 try{const record=await api("/api/narratives/"+key);
  if(sequence!==savedNarrativesSequence||context!==savedNarrativesContext()||narrativeToken!==narrativeSequence)return;
  savedNarrativeGuard();const source=narrativeSource();if(record.key!==key||record.candidate_key!==candidateRecord?.key||record.base_plan_key!==source.base_plan_key||record.review_key!==source.review_key)throw Error("A narrativa não pertence às fontes inspecionadas");
  narrativeRecord=record;renderNarrative();setStatus("Narrativa salva reaberta com seus textos e vínculos originais, sem recomposição ou aprovação.");
 }finally{if(sequence===savedNarrativesSequence){savedNarrativesBusy=false;renderSavedNarratives()}}
}
$("refreshSavedNarratives").onclick=act(refreshSavedNarratives);$("openSavedNarrative").onclick=act(openSavedNarrative);
$("savedNarrativeChoice").onchange=()=>{$("openSavedNarrative").disabled=savedNarrativesBusy||!$("savedNarrativeChoice").value};
renderSavedNarratives();
