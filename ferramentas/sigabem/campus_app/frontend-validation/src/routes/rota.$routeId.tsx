import { createFileRoute, Link, useNavigate } from "@tanstack/react-router";
import { useEffect, useState } from "react";
import { Play, ArrowLeft } from "lucide-react";
import { Button } from "@/components/ui/button";
import { FlowTitle, PointLabel } from "@/components/flow-ui";
import { useApp } from "@/lib/app-state";
import { conditionLabel, distanceLabel, getRouteGroups, interfaceTestability, lengthRecommendation, sortedAlternatives, poiName, startability, type ReadingMode } from "@/lib/navigation";
import { readLocalitySearch, journeyLocalitiesAllowed } from '@/lib/package/localities';
import { LocalityJourney } from '@/components/locality-journey';
import { pageHead } from "@/lib/page-head";
import {NavigationNarration} from '@/components/navigation-narration';
import {recordedAudioAllowed} from '@/lib/prefs';
import {navigationText} from '@/lib/package/navigation-texts';
export const Route = createFileRoute("/rota/$routeId")({ validateSearch: readLocalitySearch, head: () => pageHead("Preparar percurso", "Confira a rota escolhido e inicie explicitamente."), component: Preparation });
function Preparation() {
 const {routeId} = Route.useParams(); const places = Route.useSearch(); const {ready,pkg,session,beginSession,prefs,endJourney,navigationActive} = useApp(); const navigate = useNavigate(); const [mode,setMode] = useState<ReadingMode>(prefs.detailMode); const [err,setErr] = useState(""); const [busy,setBusy] = useState(false);
 useEffect(() => { setMode(prefs.detailMode); },[prefs.detailMode]);
 if(!ready) return <p role="status">Carregando…</p>; const m = pkg?.manifest; const r = m?.routes.find(x => x.id === routeId);
 if(!m || !r) return <div className="space-y-4"><FlowTitle>Trajeto não encontrado</FlowTitle><Button asChild><Link to="/mapa">Escolher mapa</Link></Button></div>;
 const st = startability(m,r); const placesValid = journeyLocalitiesAllowed(m,r.origin,r.destination,places); if (!placesValid) st.ok = false; const test = interfaceTestability(m,r); if (!placesValid) test.ok = false; const groups = getRouteGroups(m,r); const chosen = mode === "trecho" && !groups.length ? "detalhado" : mode;
 const alternatives = sortedAlternatives(m,r.origin,r.destination);
 const recommendation = alternatives.length > 1 ? lengthRecommendation(alternatives) : null;
 const same = session && !session.arrived && session.routeId === r.id && session.packageId === m.package_id && session.packageVersion === m.package_version && session.originLocality === places.originLocality && session.destinationLocality === places.destinationLocality && session.originParentLocality === places.originParentLocality && session.destinationParentLocality === places.destinationParentLocality;
 const start = async () => { setBusy(true); setErr(""); try { if(navigationActive && !same && !(await endJourney())) return; if (Object.keys(places).length) beginSession(r.id,st.ok ? "guidance" : "interface_test",chosen,places); else beginSession(r.id,st.ok ? "guidance" : "interface_test",chosen); void navigate({to:"/percurso"}); } catch(e) { setErr((e as Error).message); } finally {setBusy(false);} };
 return <article className="space-y-5"><Button asChild variant="ghost" size="sm" className="justify-start px-0"><Link to="/rotas" search={{origin:r.origin,destination:r.destination,...places}}><ArrowLeft aria-hidden />Voltar aos trajetos</Link></Button><FlowTitle>Prepare seu trajeto</FlowTitle><h2 className="text-xl font-bold">{r.title}</h2><LocalityJourney m={m} origin={r.origin} destination={r.destination} places={places}/><div className="journey-points grid gap-3"><PointLabel>Origem: {poiName(m,r.origin)}</PointLabel><PointLabel destination>Destino: {poiName(m,r.destination)}</PointLabel></div><NavigationNarration m={m} routeId={r.id} phases={['journey_overview','departure_preparation']} fallback={r.overview||'Visão geral não informada.'} fallbackAudioId={r.overview_audio_id} audio={pkg?.audio} recorded={recordedAudioAllowed(prefs)}/><p className="text-sm text-muted-foreground">{distanceLabel(r)} · {r.estimated_time_minutes === null ? "Tempo não informado" : `${r.estimated_time_minutes} min (informado pelo mapa)`}</p>
 {recommendation?.route.id === r.id && <p>{recommendation.reason}</p>}
 {!navigationText(m,r.id,'departure_preparation') && <p>Orientações específicas de preparação não informadas neste mapa. A descrição disponível não confirma como se posicionar no acesso inicial.</p>}
 {r.status === "draft" && <p className="font-semibold">{test.ok ? "Roteiro em revisão — teste da interface disponível" : "Em revisão — somente consulta"}</p>}
 <details><summary>Condições do trajeto</summary>{r.conditions.length ? <ul className="space-y-2 mt-2">{r.conditions.map((c,i) => <li key={i}>{conditionLabel(c.code,c.status)}</li>)}</ul> : <p>Condições não informadas. Isso não significa ausência de barreiras.</p>}</details>
 {(st.ok || test.ok) && !same && <fieldset className="support-band space-y-2"><legend className="font-bold">Como prefere receber as instruções?</legend>{([["trecho","Por trecho"],["detalhado","Segmento a segmento"]] as const).map(([value,label]) => <label key={value} className="tap flex gap-3 items-center"><input type="radio" name="initial-mode" disabled={value === "trecho" && !groups.length} checked={chosen === value} onChange={() => setMode(value)} />{label}</label>)}{!groups.length && <p className="text-sm">Este mapa não divide a rota em trechos. As instruções serão recebidas segmento a segmento.</p>}</fieldset>}
 {!st.ok && test.ok && !same && <p id="test-warning" className="text-sm">Roteiro em revisão. Este teste não confirma a segurança do percurso.</p>}
 {same ? <Button asChild className="w-full"><Link to="/percurso"><Play aria-hidden />Retomar trajeto</Link></Button> : st.ok || test.ok ? <Button disabled={busy} aria-describedby={!st.ok ? "test-warning" : undefined} className="w-full" onClick={() => void start()}><Play aria-hidden />{st.ok ? "Iniciar" : "Iniciar teste da interface"}</Button> : <p role="note">Este trajeto está disponível somente para consulta. A orientação não está liberada.</p>}
 {err && <p role="alert" className="text-destructive">{err}</p>}</article>;
}

