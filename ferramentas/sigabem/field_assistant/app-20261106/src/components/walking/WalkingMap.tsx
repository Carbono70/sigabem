import { lazy, Suspense, useEffect, useState } from "react";
import { ClientOnly } from "@tanstack/react-router";
import { Focus, Type } from "lucide-react";
import { Button } from "../ui/button";
import type { WalkingPlan } from "@/lib/walking/model";
import type { Sensors,Sample } from "@/lib/tactile/sensors";
import { livePosition } from "@/lib/walking/live-position";
import { observedTrace } from "@/lib/walking/trace";
const Vector=lazy(()=>import("./WalkingViewport"));
export function WalkingMap({plan,sensors,currentGPS}:{plan:WalkingPlan;sensors?:Sensors | undefined;currentGPS?:Sample | null | undefined}){
  const [now,setNow]=useState<number | null>(null);
  useEffect(()=>{setNow(Date.now());const timer=setInterval(()=>setNow(Date.now()),1000);return()=>clearInterval(timer);},[]);
  const current=now===null ? null:livePosition(currentGPS,now);
  const [labels,setLabels]=useState(true),[reframe,setReframe]=useState(0),trace=observedTrace(sensors);
  const hasGeography=!!(plan.context || plan.start.coordinate || plan.end.coordinate || plan.points.some(p=>p.coordinate) || plan.suggestedLine || trace.fixes.length || current);
  return <section className="space-y-2">
    <div className="flex gap-2"><Button variant="outline" size="tap" aria-pressed={labels} onClick={()=>setLabels(!labels)}><Type/>Textos</Button><Button variant="ghost" size="tap" aria-label="Centralizar caminhada" title="Centralizar caminhada" onClick={()=>setReframe(n=>n+1)}><Focus/>Centralizar</Button></div>
    <div className="h-80 border border-border overflow-hidden rounded-lg">{hasGeography ? <ClientOnly><Suspense fallback={<p>Carregando mapa local…</p>}><Vector plan={plan} sensors={sensors} current={current} labels={labels} reframe={reframe}/></Suspense></ClientOnly>:<p className="p-4">Mapa geográfico ainda não fornecido. Confirme o início no local.</p>}</div>
    <p role="status" className="text-sm">{current ? `Posição GPS atual · precisão ${current.accuracy} m. Não confirma o início nem passagem.`:currentGPS ? "Posição GPS atual indisponível ou expirada. Confirmação continua manual.":"Sem posição GPS atual. Confirmação continua manual."}</p>
    <p className="text-sm"><span className="text-primary">Planejado: linha tracejada</span> · <span className="text-destructive">GPS observado: linha contínua</span></p>
    {trace.fixes.length ? <p className="text-sm">Última precisão informada: {trace.fixes.at(-1)?.accuracy} m. Não confirma passagem.</p>:<p className="text-sm">Sem trajeto GPS observado. Passagens são manuais.</p>}
    {(trace.unlocated>0 || trace.gaps.length>0) && <p role="status" className="text-sm text-muted-foreground">Trechos sem precisão ou com interrupção não são ligados: {trace.unlocated} leituras sem precisão · {trace.gaps.length} interrupções.</p>}
  </section>;
}
