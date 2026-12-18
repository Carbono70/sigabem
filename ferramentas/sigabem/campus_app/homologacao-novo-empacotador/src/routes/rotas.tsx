import { createFileRoute, Link } from "@tanstack/react-router";
import { useEffect, useId, useRef, useState } from "react";
import { ArrowLeft, ArrowRight, List } from "lucide-react";
import { Button } from "@/components/ui/button";
import { FlowTitle } from "@/components/flow-ui";
import { useApp } from "@/lib/app-state";
import { validPair } from "@/lib/prototype";
import { sortedAlternatives, poiName, distanceLabel, conditionLabel, interfaceTestability, validRouteDistance } from "@/lib/navigation";
import { collapseEquivalentRouteChoices, selectedRouteTitle } from "@/lib/route-choice-presentation";
import type { Manifest, Route as MapRoute, PoiId } from "@/lib/package/schema";
import { readLocalitySearch, journeyLocalitiesAllowed, type JourneyLocalities } from "@/lib/package/localities";
import { LocalityJourney } from "@/components/locality-journey";
import { pageHead } from "@/lib/page-head";
import { NavigationNarration } from "@/components/navigation-narration";
import { recordedAudioAllowed } from "@/lib/prefs";
import { evaluateRouteChoices, recommendCompatibleRoutes, routePreferencesSearch } from "@/lib/route-preferences";
import { RoutePreferenceFailures, RoutePreferencesGate, RoutePreferencesSummary } from "@/components/route-preferences-ui";

export const Route = createFileRoute("/rotas")({ validateSearch: (search: Record<string, unknown>) => ({ ...readLocalitySearch(search), origin: typeof search["origin"] === "string" ? search["origin"] : "", destination: typeof search["destination"] === "string" ? search["destination"] : "" }), head: () => pageHead("Escolha seu trajeto", "Compare as alternativas do mapa e escolha antes de iniciar."), component: Routes });

function Routes() {
  const { pkg, ready, prefs } = useApp();
  const search = Route.useSearch();
  const { origin, destination } = search;
  const m = pkg?.manifest;
  const preferenceSearch = routePreferencesSearch("rotas", { ...search, origin, destination });
  if (!ready) return <p role="status">Carregando…</p>;
  if (!prefs.routePreferencesCompleted) return <RoutePreferencesGate search={preferenceSearch} />;
  if (!m || !validPair(m, origin, destination) || !journeyLocalitiesAllowed(m, origin, destination, search)) return <div className="space-y-4"><FlowTitle>Escolha origem e destino</FlowTitle><Button asChild><Link to="/pontos" search={{ origin: "", destination: "" }}>Alterar pontos</Link></Button></div>;
  return <RouteChoice key={`${m.package_id}:${m.package_version}:${origin}:${destination}`} m={m} origin={origin as PoiId} destination={destination as PoiId} places={readLocalitySearch(search)} />;
}

function RouteFacts({ m, route }: { m: Manifest; route: MapRoute }) {
  const conditions = route.conditions.filter(condition => condition.status !== "unknown" && condition.status.trim());
  return <div className="space-y-3">
    {(validRouteDistance(route.distance_m) || route.estimated_time_minutes !== null) && <p className="text-sm">{[validRouteDistance(route.distance_m) ? distanceLabel(route) : "", route.estimated_time_minutes !== null ? `${route.estimated_time_minutes} min (informado pelo mapa)` : ""].filter(Boolean).join(" · ")}</p>}
    {conditions.length > 0 && <ul className="text-sm space-y-1">{conditions.map((condition, index) => <li key={index}>{conditionLabel(condition.code, condition.status)}</li>)}</ul>}
    {route.status === "draft" && <p className="text-sm font-semibold">{interfaceTestability(m, route).ok ? "Roteiro em revisão — teste da interface disponível" : "Em revisão — somente consulta"}</p>}
  </div>;
}

function RouteChoice({ m, origin, destination, places }: { m: Manifest; origin: PoiId; destination: PoiId; places: JourneyLocalities }) {
  const { pkg, prefs } = useApp();
  const [showOthers, setShowOthers] = useState(false);
  const [visibleAlternativeCount, setVisibleAlternativeCount] = useState(2);
  const userToggled = useRef(false);
  const alternativesId = useId(), questionId = useId();
  const alternativesTitle = useRef<HTMLHeadingElement>(null);
  const toggleRef = useRef<HTMLButtonElement>(null);
  useEffect(() => { if (showOthers && userToggled.current) alternativesTitle.current?.focus(); }, [showOthers]);

  const allRoutes = sortedAlternatives(m, origin, destination);
  const ranked = evaluateRouteChoices(m, allRoutes, prefs.routePreferences);
  const compatibleRoutes = ranked.compatible.map(evaluation => evaluation.route);
  const recommendation = compatibleRoutes.length > 1 ? recommendCompatibleRoutes(ranked.compatible, prefs.routePreferences) : null;
  const suggestion = recommendation?.route;
  const routes = collapseEquivalentRouteChoices(m, compatibleRoutes, suggestion?.id);
  const single = routes.length === 1 ? routes[0] : undefined;
  const featured = suggestion ?? single;
  const alternatives = routes.filter(route => route.id !== featured?.id);
  const visibleAlternatives = alternatives.slice(0, visibleAlternativeCount);
  const presentedCount = routes.length + ranked.incompatible.length;
  const preferenceSearch = routePreferencesSearch("rotas", { ...places, origin, destination });
  const toggle = () => {
    userToggled.current = true;
    if (showOthers) { setShowOthers(false); toggleRef.current?.focus(); }
    else { setVisibleAlternativeCount(2); setShowOthers(true); }
  };

  return <div className="space-y-5">
    <Button asChild variant="ghost" size="sm" className="justify-start px-0"><Link to="/pontos" search={{ origin, destination, ...places }}><ArrowLeft aria-hidden />Voltar / alterar pontos</Link></Button>
    <FlowTitle focusKey={`${m.package_id}:${m.package_version}:${origin}:${destination}`}>Escolha seu trajeto</FlowTitle>
    <RoutePreferencesSummary manifest={m} preferences={prefs.routePreferences} search={preferenceSearch} />
    <LocalityJourney m={m} origin={origin} destination={destination} places={places} />
    <section aria-label="Apresentação do trajeto" className="journey-points space-y-4">
      <p>{presentedCount > 1 ? `O trajeto de ${poiName(m, origin)} até ${poiName(m, destination)} possui mais de um trajeto possível. Há ${presentedCount} opções no mapa.` : `O trajeto de ${poiName(m, origin)} até ${poiName(m, destination)} ${presentedCount === 1 ? "possui um trajeto no mapa. Não há outros trajetos para comparar." : "não possui trajetos no mapa."}`}</p>
      {ranked.incompatible.length > 0 && <p>{routes.length} {routes.length === 1 ? "opção atende" : "opções atendem"} às suas exigências.</p>}
      {allRoutes.length > 0 && routes.length === 0 && <><p role="status" className="font-semibold">Nenhum trajeto disponível neste mapa atende a todas as suas exigências.</p><p>Isso não significa que não exista um caminho físico. Revise suas preferências ou consulte as incompatibilidades registradas abaixo.</p></>}
      {suggestion ? <><h2 className="text-xl font-bold">Recomendamos: {selectedRouteTitle(m, suggestion)}.</h2><p>{recommendation?.reason}</p></> : routes.length > 1 ? <p>Não é possível recomendar por comprimento ou pelas demais preferências: as distâncias são desconhecidas e os dados de condição não distinguem as opções.</p> : single ? <h2 className="text-xl font-bold">{selectedRouteTitle(m, single)}</h2> : null}
      {featured && (m.publication_status === "interface_test" || featured.status === "draft") && <p className="text-sm font-semibold text-warning-foreground">{m.publication_status === "interface_test" ? "Mapa para teste da interface." : "Trajeto em revisão."} A acessibilidade não está confirmada.</p>}
      {featured && <NavigationNarration m={m} routeId={featured.id} phases={["alternative_summary"]} fallback={featured.overview} fallbackAudioId={featured.overview_audio_id} audio={pkg?.audio} recorded={!!prefs && recordedAudioAllowed(prefs)} />}
    </section>
    {routes.length > 1 && <p id={questionId} className="font-semibold">{suggestion ? "Deseja conhecer as outras opções?" : "Deseja conhecer as opções de trajeto?"}</p>}
    <div className="control-grid">
      {featured && <Button asChild className="w-full"><Link to="/rota/$routeId" params={{ routeId: featured.id }} {...(Object.keys(places).length ? { search: places } : {})}>{suggestion ? "Escolher trajeto recomendado" : "Confirmar este trajeto"}<ArrowRight aria-hidden /></Link></Button>}
      {routes.length > 1 && <Button ref={toggleRef} variant="outline" className="w-full" onClick={toggle} aria-expanded={showOthers} aria-controls={alternativesId} aria-describedby={questionId}><List aria-hidden />{showOthers ? "Recolher opções" : suggestion ? "Sim, conhecer outras opções" : "Sim, conhecer as opções"}</Button>}
    </div>
    <section id={alternativesId} hidden={!showOthers || routes.length < 2} aria-labelledby={`${alternativesId}-title`} className="space-y-4">
      <h2 id={`${alternativesId}-title`} ref={alternativesTitle} tabIndex={-1} className="text-xl font-bold">{suggestion ? "Outras opções de trajeto" : "Opções de trajeto"}</h2>
      {showOthers && <div id={`${alternativesId}-list`} className="space-y-4">{visibleAlternatives.map(route => <article key={route.id} className="card route-option space-y-3"><h3 className="text-xl font-bold">{selectedRouteTitle(m, route)}</h3><NavigationNarration m={m} routeId={route.id} phases={["alternative_summary"]} fallback={route.overview} fallbackAudioId={route.overview_audio_id} audio={pkg?.audio} recorded={!!prefs && recordedAudioAllowed(prefs)} /><RouteFacts m={m} route={route} /><Button asChild variant="outline" className="w-full"><Link to="/rota/$routeId" params={{ routeId: route.id }} {...(Object.keys(places).length ? { search: places } : {})}>Escolher este trajeto<span className="sr-only">: {selectedRouteTitle(m, route)}</span><ArrowRight aria-hidden /></Link></Button></article>)}</div>}
      {showOthers && visibleAlternatives.length < alternatives.length && <Button type="button" variant="ghost" className="w-full" aria-controls={`${alternativesId}-list`} onClick={() => setVisibleAlternativeCount(count => count + 2)}>Mostrar mais opções</Button>}
    </section>
    {featured && <details className="support-details"><summary>{suggestion ? "Detalhes do trajeto recomendado" : "Detalhes do trajeto"}</summary><RouteFacts m={m} route={featured} /></details>}
    {ranked.incompatible.length > 0 && <details className="support-details space-y-3" open={routes.length === 0 ? true : undefined}>
      <summary>Consultar incompatibilidades ({ranked.incompatible.length})</summary>
      <p className="text-sm">Esta consulta não recomenda nem libera o início destes trajetos.</p>
      {ranked.incompatible.map(evaluation => <article key={evaluation.route.id} className="card route-option space-y-3"><h3 className="text-xl font-bold">{selectedRouteTitle(m, evaluation.route)}</h3><RoutePreferenceFailures evaluation={evaluation} /><RouteFacts m={m} route={evaluation.route} /></article>)}
    </details>}
  </div>;
}

