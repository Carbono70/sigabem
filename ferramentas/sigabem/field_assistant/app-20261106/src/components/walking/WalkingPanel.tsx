import { useEffect, useRef, useState } from "react";
import { Check, Flag, MapPin, Play, Square, RefreshCw, Share2, Download, Camera, ArrowRight } from "lucide-react";
import { Button } from "../ui/button";
import { WalkingMap } from "./WalkingMap";
import { occurrenceCategories, reviewIssues, completed } from "@/lib/walking/model";
import type { WalkingRuntime } from "@/lib/walking/runtime";
import { diagnose, freeze, get, verifiedBlob, mediaBlob, type Prepared } from "@/lib/walking/store";
import { prepareWalking, type WalkingExchangeAdapter } from "@/lib/walking/preparation";
import { downloadBlob } from "@/lib/exportResults";
import { useScreenTop } from "@/lib/screen-top";
import { diagnosticBuildMeta } from "@/lib/build-info";
import { sensorStatus } from "@/lib/tactile/presentation3";
import { walkingAdapter } from "@/lib/walking/serialization";
import { AppVersion } from "../AppVersion";
import { useWalkingPreviews } from "./useWalkingPreviews";
export function WalkingPanel({runtime,adapter,onBack,onNew}:{runtime:WalkingRuntime;adapter?:WalkingExchangeAdapter;onBack:()=>void;onNew?:()=>void}){
  const [,render]=useState(0),[message,setMessage]=useState(""),[photoBusy,setPhotoBusy]=useState(false),[busy,setBusy]=useState(false),[prepared,setPrepared]=useState<Prepared>();
  const video=useRef<HTMLVideoElement>(null),alive=useRef(true),c=runtime.controller,row=c.presented,frozen=row.state!=="draft";
  const last=row.takes.at(-1),take=row.takes.find(t=>t.id===row.selectedTake) ?? last;
  const urls=useWalkingPreviews(row.id,row.takes,take);
  const canonical=!!row.plan.mission,effectiveAdapter=adapter ?? (canonical ? walkingAdapter:undefined);
  const previousPoint=row.plan.points.findIndex(p=>p.id===last?.marks.filter(m=>m.kind==="passage").at(-1)?.pointId);
  useScreenTop(`walking:${row.id}:${row.screen}`);
  useEffect(()=>{alive.current=true;const unsub=c.subscribe(()=>render(n=>n+1));runtime.sensors.update=()=>render(n=>n+1);return()=>{alive.current=false;unsub();runtime.sensors.update=()=>{};};},[runtime,c]);
  useEffect(()=>{const element=video.current;if(!frozen && row.screen==="film" && element && runtime.capture.stream?.active){element.srcObject=runtime.capture.stream;void element.play().catch(()=>{});}},[row.screen,frozen,runtime]);
  useEffect(()=>{void get<Prepared>("prepared",row.id).then(setPrepared);},[row.id]);
  async function action(fn:()=>Promise<unknown>){try{await fn();setMessage("");}catch(error){setMessage(error instanceof Error ? error.message:String(error));}}
  async function openCamera(){const element=video.current;if(!element)throw Error("Prévia da câmera não montada");if(frozen)throw Error("Somente leitura");await runtime.capture.preview(element);}
  async function photo(takeId:string,occurrenceId:string,file?:File){
    if(photoBusy || frozen)return;setPhotoBusy(true);
    try{
      const mediaId=file ? await runtime.attachPhoto(file):await runtime.photo();
      if(!alive.current || c.draft.state!=="draft")return;
      const occurrence=c.draft.takes.find(t=>t.id===takeId)?.occurrences.find(o=>o.id===occurrenceId);
      if(occurrence)await c.patchOccurrence(takeId,occurrenceId,{photoIds:[...occurrence.photoIds,mediaId]});
    }catch(error){setMessage(`Ocorrência preservada sem nova foto: ${String(error)}`);}finally{setPhotoBusy(false);}
  }
  async function conclude(){
    setBusy(true);try{await c.saveSensors(runtime.sensors.data);c.draft=await freeze(row.id,c.draft.revision);runtime.capture.closePreview();runtime.sensors.dispose();render(n=>n+1);setMessage("Caminhada guardada e congelada localmente.");}catch(error){setMessage(String(error));}finally{setBusy(false);}
  }
  async function zip(){setBusy(true);try{const file=await prepareWalking(row.id,effectiveAdapter);setPrepared(file);c.draft=(await get<typeof row>("drafts",row.id)) ?? c.draft;render(n=>n+1);}catch(error){setMessage(String(error));}finally{setBusy(false);}}
  async function share(){if(!prepared)return;const file=new File([prepared.blob],prepared.filename,{type:"application/zip"});try{if(!navigator.canShare?.({files:[file]}) || !navigator.share){setMessage("Compartilhamento indisponível; baixe o arquivo.");return;}await navigator.share({files:[file],title:"Caminhada"});const {transport}=await import("@/lib/walking/store");await transport(row.id,"share_handoff");setMessage("Encaminhado ao sistema; recebimento não comprovado.");}catch(error){setMessage(error instanceof DOMException && error.name==="AbortError" ? "Compartilhamento cancelado; originais preservados.":"Falha ao compartilhar; arquivo preservado.");}}
  const disabled=busy || c.busy || c.saveFailed;
  const sensorData=structuredClone(runtime.sensors.data);
  return <main className="mx-auto max-w-xl px-4 py-5 space-y-4">
    <Button variant="ghost" size="tap" disabled={c.recording || c.busy || busy} onClick={onBack}><ArrowRight className="rotate-180"/>Voltar</Button>
    <header><h1 className="text-2xl font-bold">Caminhada</h1><h2 className="text-lg font-bold">{row.plan.title}</h2><p>{row.plan.submode} · {row.plan.circuit ? "Circuito":"Início e fim abertos"}</p><p className="text-sm text-muted-foreground">Esta evidência não certifica acessibilidade.</p>{row.plan.mission?.instructions && <p className="whitespace-pre-line">{row.plan.mission.instructions}</p>}<AppVersion/></header>
    {(message || c.error) && <p role="alert" className="text-destructive">{message || c.error}</p>}
    {c.saveFailed && <div><p>Salvamento pendente; originais preservados.</p><Button variant="outline" size="tap" disabled={c.busy} onClick={()=>void action(()=>c.retry())}><RefreshCw/>Tentar salvar novamente</Button></div>}
    {row.screen==="locate" ? <>
      <WalkingMap plan={row.plan} sensors={sensorData} currentGPS={frozen ? null:runtime.sensors.gpsLast}/>
      <p><MapPin className="inline"/>Início: {row.plan.start.label}</p>
      <Button variant="outline" size="tap" onClick={()=>void action(()=>runtime.sensors.requestGPS())}>Solicitar GPS opcional</Button>
      <p role="status">GPS: {runtime.sensors.data.availability.gps.status==="denied" ? "Sem permissão":runtime.sensors.data.availability.gps.status==="collected" ? "Coletado":"Sem leitura confiável"}</p>
      <Button variant="field" size="xl" className="w-full" disabled={disabled || frozen} onClick={()=>void action(()=>c.confirmStart())}><Check/>Confirmar início</Button>
    </>:<>
      {!frozen && row.screen==="film" && <>
        <div className="flex justify-between items-center"><h2 className="font-bold">Filmar caminhada</h2><Button variant="outline" size="tap" title="Marcar ocorrência" aria-label="Marcar ocorrência" disabled={!c.recording || disabled} onClick={()=>void action(()=>c.mark())}><Flag/></Button></div>
        <p>Mostre o chão à frente e as bordas do caminho</p>
        <details><summary>Sensores opcionais</summary><Button variant="outline" size="tap" disabled={disabled} onClick={()=>void action(()=>runtime.sensors.requestGPS())}>Solicitar GPS opcional</Button><Button variant="outline" size="tap" disabled={disabled} onClick={()=>void action(()=>runtime.sensors.requestOrientation())}>Solicitar orientação opcional</Button><p>GPS: {sensorStatus(runtime.sensors.data.availability.gps.status)} · Orientação: {sensorStatus(runtime.sensors.data.availability.compass.status)}</p></details>
        <video ref={video} muted playsInline className="w-full aspect-video bg-muted rounded-lg" aria-label="Câmera ao vivo da Caminhada"/>
        <div className="flex flex-wrap gap-2"><Button variant="outline" size="tap" disabled={disabled || c.recording} onClick={()=>void action(()=>openCamera())}><Camera/>Abrir câmera</Button><Button variant="outline" size="tap" disabled={c.recording} onClick={()=>{runtime.capture.closePreview();if(video.current)video.current.srcObject=null;}}>Fechar câmera</Button>
          {!c.recording ? <Button variant="field" size="tap" disabled={disabled || (canonical && row.takes.length>0)} onClick={()=>void action(()=>runtime.start())}><Play/>{row.takes.length ? "Gravar nova tomada":"Iniciar gravação"}</Button>:canonical ? <><div className="w-full space-y-2"><h3 className="font-bold">Objetivos do percurso</h3>{row.plan.points.map((p,i)=><div key={p.id}>{i<=previousPoint ? <p>{last?.marks.some(m=>m.pointId===p.id) ? "✓ Passagem registrada":"Não visitado"} · {p.label}</p>:<Button variant="outline" size="tap" className="w-full whitespace-normal h-auto min-h-12" disabled={disabled} onClick={()=>void action(()=>c.passage(p.id))}><Check/>Passei por {p.label}</Button>}</div>)}</div><Button variant="field" size="tap" disabled={disabled} onClick={()=>void action(()=>c.finish(true))}><Check/>Cheguei ao destino · encerrar</Button><Button variant="outline" size="tap" disabled={disabled} onClick={()=>void action(()=>c.finish(false))}><Square/>Encerrar antes do destino</Button></>:<><Button variant="field" size="tap" disabled={disabled} onClick={()=>void action(()=>c.passage())}><Check/>{row.plan.points[last?.marks.filter(m=>m.kind==="passage").length ?? 0]?.label ? `Passei por ${row.plan.points[last?.marks.filter(m=>m.kind==="passage").length ?? 0]?.label}`:"Encerrar caminhada"}</Button><Button variant="outline" size="tap" onClick={()=>void action(()=>c.stop())}><Square/>Interromper</Button></>}
        </div>
        {c.busy && <p role="status">Guardando localmente; aguarde antes da próxima passagem.</p>}
        {last?.state==="interrupted" && <p role="status">Gravação interrompida preservada. Inicie nova execução desde o início.</p>}
      </>}
      {take && urls[take.mediaId] && <section className="space-y-2"><h2 className="font-bold">Vídeo guardado{take.accepted ? " · Aceito ✓":""}</h2><video src={urls[take.mediaId]} controls playsInline className="w-full aspect-video" aria-label="Vídeo guardado da Caminhada"/>
        {!frozen && take.state==="stopped" && !take.accepted && <Button variant="field" size="xl" disabled={disabled} onClick={()=>void action(()=>runtime.accept(take.id))}><Check/>Aceitar vídeo</Button>}
      </section>}
      {take && <section><h2 className="font-bold">Passagens registradas</h2><ol>{take.marks.map(m=><li key={m.id}>{m.kind==="start" ? "Início":m.kind==="finish" ? "Fim":row.plan.points.find(p=>p.id===m.pointId)?.label} · {(m.ms/1000).toFixed(3)} s</li>)}</ol></section>}
      {row.takes.map(t=>t.occurrences.length ? <section key={t.id} className="space-y-3"><h2 className="font-bold">Ocorrências{t.id!==take?.id ? " · Tomada anterior preservada":""}</h2>{t.occurrences.map((o,i)=><article key={o.id} className="border border-border rounded-lg p-3 space-y-2"><h3 className="font-bold">Ocorrência {i+1} · {(o.ms/1000).toFixed(3)} s</h3>
        {o.photoIds.map(id=>urls[id] ? <img key={id} src={urls[id]} alt={`Foto guardada da ocorrência ${i+1}`} className="w-full max-h-72 object-contain"/>:<p key={id}>Foto sem prévia verificada; consulte o diagnóstico.</p>)}
        {!frozen && <><div className="flex flex-wrap gap-2"><Button variant="outline" size="tap" disabled={photoBusy || disabled || !runtime.capture.simultaneousPhoto} onClick={()=>void photo(t.id,o.id)}><Camera/>Fotografar</Button>{!runtime.capture.simultaneousPhoto && <label className="text-sm">Fotografar após a gravação<input type="file" accept="image/jpeg,image/png,image/webp" capture="environment" disabled={photoBusy || disabled || c.recording} onChange={event=>{const file=event.target.files?.[0];if(file)void photo(t.id,o.id,file);event.target.value="";}}/></label>}<label className="text-sm">Anexar foto opcional<input type="file" accept="image/jpeg,image/png,image/webp" disabled={photoBusy || disabled} onChange={event=>{const file=event.target.files?.[0];if(file)void photo(t.id,o.id,file);event.target.value="";}}/></label></div><p className="text-sm">Sem foto não impede concluir.</p>{!runtime.capture.simultaneousPhoto && <p className="text-sm">Foto simultânea indisponível; anexe agora ou fotografe depois, sem interromper o vídeo.</p>}</>}
        <label className="block">Categoria<select className="block w-full border border-input bg-background p-2" value={o.category} disabled={frozen || c.saveFailed} onChange={e=>void action(()=>c.patchOccurrence(t.id,o.id,{category:e.target.value as typeof o.category}))}>{occurrenceCategories.map(category=><option key={category}>{category}</option>)}</select></label>
        <label className="flex gap-2"><input type="checkbox" checked={o.blocked} disabled={frozen || c.saveFailed} onChange={e=>void action(()=>c.patchOccurrence(t.id,o.id,{blocked:e.target.checked}))}/>Bloqueio</label>
        {canonical && o.blocked && <label className="block">Ponto bloqueado (opcional)<select className="block w-full border border-input bg-background p-2" disabled={frozen || c.saveFailed} value={o.pointId ?? ""} onChange={e=>void action(()=>c.patchOccurrence(t.id,o.id,{pointId:e.target.value}))}><option value="">Não informado</option>{row.plan.points.map(p=><option key={p.id} value={p.id}>{p.label}</option>)}</select></label>}
        <label className="flex gap-2"><input type="checkbox" checked={o.detour} disabled={frozen || c.saveFailed} onChange={e=>void action(()=>c.patchOccurrence(t.id,o.id,{detour:e.target.checked}))}/>Desvio</label>
        <label className="block">Observação opcional<textarea className="block w-full border border-input bg-background p-2" value={o.note} disabled={frozen || c.saveFailed} onChange={e=>void action(()=>c.patchOccurrence(t.id,o.id,{note:e.target.value}))}/></label>
      </article>)}</section>:null)}
      {row.screen==="review" && <><WalkingMap plan={row.plan} sensors={sensorData} currentGPS={frozen ? null:runtime.sensors.gpsLast}/>{canonical && take && <p role="status">{completed(row.plan,take) ? "Percurso completo declarado":"Percurso parcial: chegada não declarada ou objetivos não visitados"}. Nenhuma visita é inferida do GPS.</p>}{!frozen && <><p>{reviewIssues(row).join(" ")}</p><Button variant="field" size="xl" disabled={disabled || reviewIssues(row).length>0 || photoBusy} onClick={()=>void conclude()}><Check/>Concluir e guardar localmente</Button></>}</>}
      {canonical && row.takes.length>0 && !c.recording && onNew && <Button variant="outline" size="tap" disabled={disabled || photoBusy} onClick={onNew}><RefreshCw/>Nova tentativa · nova execução</Button>}
      {!canonical && !frozen && row.screen==="review" && <Button variant="outline" size="tap" disabled={disabled} onClick={()=>void action(async()=>{await c.saveSensors(runtime.sensors.data);const {update}=await import("@/lib/walking/store");c.draft=await update(row.id,c.draft.revision,value=>({...value,screen:"film"}));render(n=>n+1);})}><RefreshCw/>Gravar novamente (preserva originais)</Button>}
      {frozen && <p role="status">Caminhada guardada · somente leitura.</p>}
      <Button variant="outline" size="tap" disabled={busy || !effectiveAdapter || !frozen || !!prepared} onClick={()=>void zip()}><Download/>Preparar ZIP</Button>{!effectiveAdapter && <p className="text-sm">Este plano local não tem missão canônica para intercâmbio.</p>}
      {prepared && <><Button variant="outline" size="tap" onClick={()=>downloadBlob(prepared.blob,prepared.filename)}><Download/>Baixar ZIP preparado</Button><Button variant="outline" size="tap" onClick={()=>void share()}><Share2/>Compartilhar ZIP preparado</Button></>}
      <Button variant="ghost" size="tap" onClick={()=>void action(async()=>{const diagnostics=await diagnose(row.id);downloadBlob(new Blob([JSON.stringify({...diagnosticBuildMeta(row.createdBuild),local_origin:"walking_indexeddb",diagnostics},null,2)],{type:"application/json"}),"diagnostico-caminhada.json");})}>Baixar diagnóstico local</Button>
      <details><summary>Preservar mídias locais</summary>{row.takes.map((t,i)=><div key={t.id}><Button variant="ghost" size="tap" onClick={()=>void action(async()=>downloadBlob(await mediaBlob(t.mediaId),`video-local-tomada-${i+1}.bin`))}><Download/>Bytes disponíveis · tomada {i+1} (sem certificação)</Button>{t.occurrences.map((o,j)=>o.photoIds.map((id,k)=><div key={`${o.id}:${id}`} className="flex flex-wrap gap-2"><Button variant="outline" size="tap" onClick={()=>void action(async()=>{const blob=await verifiedBlob(id),extension=blob.type.includes("png") ? "png":blob.type.includes("webp") ? "webp":"jpg";downloadBlob(blob,`foto-original-tomada-${i+1}-ocorrencia-${j+1}-${k+1}.${extension}`);})}><Download/>Foto original verificada · ocorrência {j+1} · foto {k+1}</Button><Button variant="ghost" size="tap" onClick={()=>void action(async()=>downloadBlob(await mediaBlob(id),`foto-bytes-tomada-${i+1}-ocorrencia-${j+1}-${k+1}.bin`))}><Download/>Bytes disponíveis da foto (sem certificação)</Button></div>))}</div>)}</details>
    </>}
  </main>;
}
