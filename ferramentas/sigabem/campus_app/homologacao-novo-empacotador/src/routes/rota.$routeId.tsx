import {departureCoverage} from '@/lib/package/departure-coverage';
import { createFileRoute, Link, useNavigate } from "@tanstack/react-router";
import { useEffect, useState } from "react";
import { Play, ArrowLeft } from "lucide-react";
import { Button } from "@/components/ui/button";
import { FlowTitle, PointLabel } from "@/components/flow-ui";
import { useApp } from "@/lib/app-state";
import { conditionLabel, distanceLabel, getRouteGroups, interfaceTestability, sortedAlternatives, poiName, startability, validRouteDistance, type ReadingMode } from "@/lib/navigation";
import { routeSectionCountLabel } from "@/lib/route-presentation";
import { selectedRouteTitle } from "@/lib/route-choice-presentation";
import { readLocalitySearch, journeyLocalitiesAllowed } from "@/lib/package/localities";
import { LocalityJourney } from "@/components/locality-journey";
import { pageHead } from "@/lib/page-head";
import { NavigationNarration } from "@/components/navigation-narration";
import { recordedAudioAllowed } from "@/lib/prefs";
import { navigationText, rehearsalNavigationText } from "@/lib/package/navigation-texts";
import { evaluateRouteChoices, recommendCompatibleRoutes, routePreferencesSearch } from "@/lib/route-preferences";
import { RoutePreferenceFailures, RoutePreferencesGate, RoutePreferencesSummary } from "@/components/route-preferences-ui";

export const Route = createFileRoute("/rota/$routeId")({ validateSearch: readLocalitySearch, head: () => pageHead("Preparar percurso", "Confira o trajeto escolhido e inicie explicitamente."), component: Preparation });

function Preparation() {
  const { routeId } = Route.useParams();
  const places = Route.useSearch();
  const { ready, pkg, session, beginSession, prefs, endJourney, navigationActive } = useApp();
  const navigate = useNavigate();
  const [mode, setMode] = useState<ReadingMode>(prefs.detailMode);
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  useEffect(() => { setMode(prefs.detailMode); }, [prefs.detailMode]);

  if (!ready) return <p role="status">Carregando…</p>;
  const m = pkg?.manifest;
  const route = m?.routes.find(item => item.id === routeId);
  const preferenceSearch = routePreferencesSearch("rota", { ...places, routeId, origin: route?.origin ?? "", destination: route?.destination ?? "" });
  if (!prefs.routePreferencesCompleted) return <RoutePreferencesGate search={preferenceSearch} />;
  if (!m || !route) return <div className="space-y-4"><FlowTitle>Trajeto não encontrado</FlowTitle><Button asChild><Link to="/mapa">Escolher mapa</Link></Button></div>;

  const st = startability(m, route);
  const placesValid = journeyLocalitiesAllowed(m, route.origin, route.destination, places);
  if (!placesValid) st.ok = false;
  const test = interfaceTestability(m, route);
  if (!placesValid) test.ok = false;
  const groups = getRouteGroups(m, route);
  const chosen = mode === "trecho" && !groups.length ? "detalhado" : mode;
  const ranked = evaluateRouteChoices(m, sortedAlternatives(m, route.origin, route.destination), prefs.routePreferences);
  const preferenceEvaluation = [...ranked.compatible, ...ranked.incompatible].find(evaluation => evaluation.route.id === route.id)!;
  const recommendation = ranked.compatible.length > 1 ? recommendCompatibleRoutes(ranked.compatible, prefs.routePreferences) : null;
  const same = session && !session.arrived && session.routeId === route.id && session.packageId === m.package_id && session.packageVersion === m.package_version && session.originLocality === places.originLocality && session.destinationLocality === places.destinationLocality && session.originParentLocality === places.originParentLocality && session.destinationParentLocality === places.destinationParentLocality;
  const preferenceAllowed = same === true || preferenceEvaluation.compatible;
  const coverage = departureCoverage(m, route.id);
  const rehearsal = !st.ok && test.ok;
  const preparation = navigationText(m,route.id,"departure_preparation") ?? (rehearsal ? rehearsalNavigationText(m,route.id,"departure_preparation") : undefined);
  const conditions = route.conditions.filter(condition => condition.status !== "unknown" && condition.status.trim());

  const start = async () => {
    setErr("");
    if (!preferenceAllowed) { setErr("Este trajeto não atende às suas exigências. Revise as preferências antes de iniciar outro trajeto."); return; }
    setBusy(true);
    try {
      if (navigationActive && !same && !(await endJourney())) return;
      if (coverage) beginSession(route.id, st.ok ? "guidance" : "interface_test", chosen, places, true);
      else if (Object.keys(places).length) beginSession(route.id, st.ok ? "guidance" : "interface_test", chosen, places);
      else beginSession(route.id, st.ok ? "guidance" : "interface_test", chosen);
      void navigate({ to: "/percurso" });
    } catch (error) { setErr((error as Error).message); }
    finally { setBusy(false); }
  };

  return <article className="space-y-5">
    <Button asChild variant="ghost" size="sm" className="justify-start px-0"><Link to="/rotas" search={{ origin: route.origin, destination: route.destination, ...places }}><ArrowLeft aria-hidden />Voltar aos trajetos</Link></Button>
    <FlowTitle>Prepare seu trajeto</FlowTitle>
    <RoutePreferencesSummary manifest={m} preferences={prefs.routePreferences} search={preferenceSearch} />
    {same && !preferenceEvaluation.compatible && <p role="note" className="support-band">Suas preferências atuais não atendem a este trajeto já iniciado. A sessão foi preservada; as novas escolhas serão aplicadas somente a futuros trajetos.</p>}
    <h2 className="text-xl font-bold">{selectedRouteTitle(m, route)}</h2>
    <LocalityJourney m={m} origin={route.origin} destination={route.destination} places={places} />
    <div className="journey-points grid gap-3"><PointLabel>Origem: {poiName(m, route.origin)}</PointLabel><PointLabel destination>Destino: {poiName(m, route.destination)}</PointLabel></div>
    {(!route.overview.includes(`dividido em ${route.section_ids.length} `) || groups.length!==route.section_ids.length) && <p>{routeSectionCountLabel(route.section_ids.length, groups.length)}</p>}
    <NavigationNarration m={m} routeId={route.id} phases={["journey_overview", "departure_preparation"]} rehearsal={rehearsal} fallback={route.overview || "Visão geral não informada."} fallbackAudioId={route.overview_audio_id} audio={pkg?.audio} recorded={recordedAudioAllowed(prefs)} />
    {coverage && !same && <p>Siga a preparação acima. Quando estiver no ponto indicado, use o botão de iniciar para declarar sua posição de partida. Ouvir a preparação não inicia a sessão nem confirma chegada.</p>}
    {!route.overview.trim() && validRouteDistance(route.distance_m) && <p>Distância aproximada: {distanceLabel(route).replace(/^aproximadamente /,"")}.</p>}
    {route.estimated_time_minutes !== null && <p>Tempo estimado: {route.estimated_time_minutes} minutos.</p>}
    {recommendation?.route.id === route.id && <p>{recommendation.reason}</p>}
    {!preparation && <p>Este trajeto ainda não tem orientação de saída disponível.</p>}
    {route.status === "draft" && !test.ok && <p className="font-semibold">Roteiro em revisão.</p>}
    {conditions.length > 0 && <details><summary>Condições do trajeto</summary><ul className="space-y-2 mt-2">{conditions.map((condition, index) => <li key={index}>{conditionLabel(condition.code, condition.status)}</li>)}</ul></details>}
    {!same && !preferenceEvaluation.compatible && <section role="note" className="support-band space-y-2"><h2 className="font-bold">Este trajeto não atende às suas exigências.</h2><RoutePreferenceFailures evaluation={preferenceEvaluation} /><p>Você pode consultar os dados, mas não iniciar este trajeto com as preferências atuais.</p></section>}
    {(st.ok || test.ok) && !same && preferenceEvaluation.compatible && <fieldset className="support-band space-y-2"><legend className="font-bold">Como prefere receber as instruções?</legend>{([["trecho", "Por trecho"], ["detalhado", "Segmento a segmento"]] as const).map(([value, label]) => <label key={value} className="tap flex gap-3 items-center"><input type="radio" name="initial-mode" disabled={value === "trecho" && !groups.length} checked={chosen === value} onChange={() => setMode(value)} />{label}</label>)}{!groups.length && <p className="text-sm">Este mapa não divide a rota em trechos. As instruções serão recebidas segmento a segmento.</p>}</fieldset>}
    {!st.ok && test.ok && !same && <p id="test-warning" className="text-sm">Você pode testar os textos e os botões. Simule as chegadas sem percorrer o caminho.</p>}
    {same ? <Button asChild className="w-full"><Link to="/percurso"><Play aria-hidden />Retomar trajeto</Link></Button> : (st.ok || test.ok) && preferenceEvaluation.compatible ? <Button disabled={busy} aria-describedby={!st.ok ? "test-warning" : undefined} className="w-full" onClick={() => void start()}><Play aria-hidden />{coverage ? (st.ok ? "Estou no ponto indicado. Iniciar" : "Estou no ponto indicado. Iniciar teste da interface") : (st.ok ? "Iniciar" : "Iniciar teste da interface")}</Button> : !preferenceEvaluation.compatible ? null : <p role="note">Este trajeto está disponível somente para consulta. A orientação não está liberada.</p>}
    {err && <p role="alert" className="text-destructive">{err}</p>}
  </article>;
}

