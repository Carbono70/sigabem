import { createFileRoute, Link } from "@tanstack/react-router";
import { useEffect, useState, useRef } from "react";
import { Button } from "@/components/ui/button";
import { Trash2,Play } from "lucide-react";
import { AppVersion } from "@/components/AppVersion";
import { WalkingPanel } from "@/components/walking/WalkingPanel";
import { ReceivedWalking, type Received } from "@/components/walking/ReceivedWalking";
import { list,all,create,deleteExecution,planFromSnapshot,type MissionSnapshot } from "@/lib/walking/store";
import { openWalking, type WalkingRuntime } from "@/lib/walking/runtime";
import { submodes, type WalkingDraft } from "@/lib/walking/model";
import { useScreenTop } from "@/lib/screen-top";
export const Route=createFileRoute("/caminhada")({
  head:()=>({meta:[{title:"Caminhada — Assistente de Campo"},{name:"description",content:"Missões offline de Caminhada, gravação local, passagens manuais e retorno ZIP verificado."},{property:"og:title",content:"Caminhada — Assistente de Campo"},{property:"og:description",content:"Caminho acessível e Circulação geral, com gravação local e sensores opcionais."},{property:"og:type",content:"website"},{name:"twitter:card",content:"summary"}]}),component:WalkingPage,
});
function WalkingPage(){
  const [rows,setRows]=useState<WalkingDraft[]>([]),[runtime,setRuntime]=useState<WalkingRuntime>(),[error,setError]=useState(""),[missions,setMissions]=useState<MissionSnapshot[]>([]),[received,setReceived]=useState<Received[]>([]),[viewReceived,setViewReceived]=useState<Received>(),[pending,setPending]=useState<WalkingDraft>();
  const current=useRef(runtime),mounted=useRef(false);current.current=runtime;
  useEffect(()=>{mounted.current=true;return()=>{mounted.current=false;queueMicrotask(()=>{if(!mounted.current)current.current?.dispose();});};},[]);
  useScreenTop(runtime || viewReceived ? "walking-detail":"walking-list");
  const refresh=async()=>{setRows(await list());setMissions(await all<MissionSnapshot>("missions"));setReceived(await all<Received>("received"));};
  useEffect(()=>{void refresh().catch(e=>setError(String(e)));},[]);
  async function open(id:string){try{setRuntime(await openWalking(id,setError));}catch(e){setError(String(e));}}
  async function start(snapshot:MissionSnapshot){try{const row=await create(planFromSnapshot(snapshot));runtime?.dispose();setRuntime(await openWalking(row.id,setError));}catch(e){setError(String(e));}}
  if(runtime)return <WalkingPanel runtime={runtime} onNew={()=>{const snapshot=missions.find(m=>m.id===runtime.controller.draft.plan.id);if(snapshot)void start(snapshot);}} onBack={()=>{runtime.dispose();setRuntime(undefined);void refresh();}}/>;
  if(viewReceived)return <ReceivedWalking row={viewReceived} onBack={()=>{setViewReceived(undefined);void refresh();}}/>;
  const date=(v:string)=>new Date(v).toLocaleString("pt-BR",{day:"2-digit",month:"2-digit",year:"numeric",hour:"2-digit",minute:"2-digit",second:"2-digit"}).replace(",","");
  return <main className="mx-auto max-w-xl px-4 py-5 space-y-4"><Button asChild variant="ghost" size="tap"><Link to="/">Voltar às missões</Link></Button><h1 className="text-2xl font-bold">Caminhada</h1><p>{submodes.join(" · ")}</p><AppVersion/>{error && <p role="alert">{error}</p>}<section className="space-y-3"><h2 className="text-lg font-bold">Missões disponíveis</h2>{!missions.length && <p>Importe um pacote Caminhada na lista de missões.</p>}{missions.map(s=><article key={s.id} className="border border-border rounded-lg p-3"><h3 className="font-bold">{s.mission.title}</h3><p>{s.mission.submode==="accessible_path" ? submodes[0]:submodes[1]} · {s.mission.planned.waypoints.length} objetivos</p><Button variant="field" size="tap" className="mt-2" onClick={()=>void start(s)}><Play/>Iniciar nova execução</Button></article>)}</section><section><h2 className="text-lg font-bold">Execuções locais</h2>{!rows.length && <p>Nenhuma execução local.</p>}<ul className="space-y-3">{[...rows].sort((a,b)=>b.createdAt.localeCompare(a.createdAt)).map(row=><li key={row.id} className="flex gap-2 items-center"><Button variant="outline" size="xl" className="flex-1 min-w-0 whitespace-normal h-auto text-left" onClick={()=>void open(row.id)}>{row.plan.title} · {date(row.createdAt)} · {row.state==="draft" ? "Rascunho":"Guardada"}</Button><Button variant="ghost" size="tap" aria-label={`Apagar execução de ${date(row.createdAt)}`} title="Apagar execução" onClick={()=>setPending(row)}><Trash2/></Button></li>)}</ul></section>{pending && <section role="dialog" aria-modal="true" aria-label="Confirmar exclusão da Caminhada" className="border-2 border-destructive p-4 space-y-3 rounded-lg"><h2 className="font-bold">Apagar {pending.plan.title} · {date(pending.createdAt)}?</h2><p>Apaga somente esta execução, fotos, vídeos, ZIP preparado local e registros de envio. Missões compartilhadas, outras execuções, mapa e arquivos já baixados não são apagados.</p><Button variant="outline" size="tap" onClick={()=>setPending(undefined)}>Cancelar</Button><Button variant="destructive" size="tap" onClick={()=>void deleteExecution(pending.id).then(()=>{setPending(undefined);return refresh();}).catch(e=>setError(String(e)))}>Apagar esta execução</Button></section>}<section><h2 className="text-lg font-bold">Retornos recebidos</h2>{received.map(row=><Button key={row.id} variant="outline" size="xl" className="w-full whitespace-normal h-auto" onClick={()=>setViewReceived(row)}>{missions.find(m=>m.id===row.execution.mission_id)?.mission.title ?? "Caminhada"} · {date(row.execution.started_at)} · Recebida</Button>)}</section></main>;
}
