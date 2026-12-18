import { createFileRoute, Link } from "@tanstack/react-router";
import { useEffect, useId, useRef, useState } from "react";
import { ArrowLeft, ArrowRight, List } from "lucide-react";
import { Button } from "@/components/ui/button";
import { FlowTitle } from "@/components/flow-ui";
import { useApp } from "@/lib/app-state";
import { validPair } from "@/lib/prototype";
import { sortedAlternatives, lengthRecommendation, poiName, distanceLabel, conditionLabel, interfaceTestability } from "@/lib/navigation";
import type { Manifest, Route as MapRoute, PoiId } from "@/lib/package/schema";
import { readLocalitySearch, journeyLocalitiesAllowed, type JourneyLocalities } from '@/lib/package/localities';
import { LocalityJourney } from '@/components/locality-journey';
import { pageHead } from "@/lib/page-head";
import {NavigationNarration} from '@/components/navigation-narration';
import {recordedAudioAllowed} from '@/lib/prefs';
export const Route = createFileRoute("/rotas")({ validateSearch: (s: Record<string,unknown>) => ({ ...readLocalitySearch(s), origin: typeof s["origin"] === "string" ? s["origin"] : "", destination: typeof s["destination"] === "string" ? s["destination"] : "" }), head: () => pageHead("Escolha seu trajeto", "Compare as alternativas do mapa e escolha antes de iniciar."), component: Routes });
function Routes() {
 const { pkg, ready } = useApp(); const search = Route.useSearch(); const { origin,destination } = search; const m = pkg?.manifest;
 if (!ready) return <p role="status">Carregando…</p>;
 if (!m || (!validPair(m,origin,destination) || !journeyLocalitiesAllowed(m,origin,destination,search))) return <div className="space-y-4"><FlowTitle>Escolha origem e destino</FlowTitle><Button asChild><Link to="/pontos" search={{origin:"",destination:""}}>Alterar pontos</Link></Button></div>;
 return <RouteChoice key={`${m.package_id}:${m.package_version}:${origin}:${destination}`} m={m} origin={origin as PoiId} destination={destination as PoiId} places={readLocalitySearch(search)} />;
}

function RouteFacts({ m, route }: { m: Manifest; route: MapRoute }) {
 return <div className="space-y-3">
  <p className="text-sm">{distanceLabel(route)} · {route.estimated_time_minutes === null ? "Tempo não informado" : `${route.estimated_time_minutes} min (informado pelo mapa)`}</p>
  {route.conditions.length > 0 ? <ul className="text-sm space-y-1">{route.conditions.map((c,i) => <li key={i}>{conditionLabel(c.code,c.status)}</li>)}</ul> : <p className="text-sm text-muted-foreground">Condições não informadas; isso não significa ausência de barreiras.</p>}
  {route.status === "draft" && <p className="text-sm font-semibold">{interfaceTestability(m,route).ok ? "Roteiro em revisão — teste da interface disponível" : "Em revisão — somente consulta"}</p>}
 </div>;
}

function RouteChoice({ m, origin, destination, places }: { m: Manifest; origin: PoiId; destination: PoiId; places: JourneyLocalities }) {
 const {pkg,prefs}=useApp();
 const [expandedMap, setExpandedMap] = useState<Manifest | null>(null);
 const showOthers = expandedMap !== m;
 const userToggled = useRef(false);
 const alternativesId = useId(); const questionId = useId();
 const alternativesTitle = useRef<HTMLHeadingElement>(null);
 const toggleRef = useRef<HTMLButtonElement>(null);
 useEffect(() => { if (showOthers && userToggled.current) alternativesTitle.current?.focus(); }, [showOthers]);
 const routes = sortedAlternatives(m,origin,destination);
 const recommendation = routes.length > 1 ? lengthRecommendation(routes) : null;
 const suggestion = recommendation?.route;
 const single = routes.length === 1 ? routes[0] : undefined;
 const featured = suggestion ?? single;
 const alternatives = routes.filter(r => r.id !== suggestion?.id);
 const toggle = () => { userToggled.current=true; setExpandedMap(showOthers ? m : null); if (showOthers) toggleRef.current?.focus(); };
 return <div className="space-y-5">
  <Button asChild variant="ghost" size="sm" className="justify-start px-0"><Link to="/pontos" search={{origin,destination,...places}}><ArrowLeft aria-hidden />Voltar / alterar pontos</Link></Button>
  <FlowTitle focusKey={`${m.package_id}:${m.package_version}:${origin}:${destination}`}>Escolha seu trajeto</FlowTitle>
  <LocalityJourney m={m} origin={origin} destination={destination} places={places}/>
  <section aria-label="Apresentação do trajeto" className="journey-points space-y-4">
   <p>{routes.length > 1 ? `O trajeto de ${poiName(m,origin)} até ${poiName(m,destination)} possui mais de um trajeto possível. Há ${routes.length} opções no mapa.` : `O trajeto de ${poiName(m,origin)} até ${poiName(m,destination)} ${single ? "possui um trajeto no mapa. Não há outros trajetos para comparar." : "não possui trajetos no mapa."}`}</p>
   {suggestion ? <><h2 className="text-xl font-bold">Recomendamos: {suggestion.title}.</h2><p>{recommendation?.reason}</p></> : routes.length > 1 ? <p>Não é possível comparar o comprimento dos trajetos: nenhum possui distância informada válida no mapa.</p> : single ? <h2 className="text-xl font-bold">{single.title}</h2> : null}
   {featured && (m.publication_status === "interface_test" || featured.status === "draft") && <p className="text-sm font-semibold text-warning-foreground">{m.publication_status === "interface_test" ? "Mapa para teste da interface." : "Trajeto em revisão."} A acessibilidade não está confirmada.</p>}
   {featured && <NavigationNarration m={m} routeId={featured.id} phases={['alternative_summary']} fallback={featured.overview} fallbackAudioId={featured.overview_audio_id} audio={pkg?.audio} recorded={!!prefs&&recordedAudioAllowed(prefs)}/>}
  </section>
  {routes.length > 1 && <p id={questionId} className="font-semibold">{suggestion ? "Deseja conhecer as outras opções?" : "Deseja conhecer as opções de trajeto?"}</p>}
  <div className="control-grid">
   {featured && <Button asChild className="w-full"><Link to="/rota/$routeId" params={{routeId:featured.id}} {...(Object.keys(places).length ? {search:places} : {})}>{suggestion ? "Escolher trajeto recomendado" : "Confirmar este trajeto"}<ArrowRight aria-hidden /></Link></Button>}
   {routes.length > 1 && <Button ref={toggleRef} variant="outline" className="w-full" onClick={toggle} aria-expanded={showOthers} aria-controls={alternativesId} aria-describedby={questionId}><List aria-hidden />{showOthers ? "Recolher opções" : suggestion ? "Sim, conhecer outras opções" : "Sim, conhecer as opções"}</Button>}
  </div>
  <section id={alternativesId} hidden={!showOthers || routes.length < 2} aria-labelledby={`${alternativesId}-title`} className="space-y-4">
   <h2 id={`${alternativesId}-title`} ref={alternativesTitle} tabIndex={-1} className="text-xl font-bold">{suggestion ? "Outras opções de trajeto" : "Opções de trajeto"}</h2>
   {showOthers && alternatives.map(r => <article key={r.id} className="card route-option space-y-3"><h3 className="text-xl font-bold">{r.title}</h3><NavigationNarration m={m} routeId={r.id} phases={['alternative_summary']} fallback={r.overview} fallbackAudioId={r.overview_audio_id} audio={pkg?.audio} recorded={!!prefs&&recordedAudioAllowed(prefs)}/><RouteFacts m={m} route={r} /><Button asChild variant="outline" className="w-full"><Link to="/rota/$routeId" params={{routeId:r.id}} {...(Object.keys(places).length ? {search:places} : {})}>Escolher este trajeto<span className="sr-only">: {r.title}</span><ArrowRight aria-hidden /></Link></Button></article>)}
  </section>
  {featured && <details className="support-details"><summary>{suggestion ? "Detalhes do trajeto recomendado" : "Detalhes do trajeto"}</summary><RouteFacts m={m} route={featured} /></details>}
 </div>;
}

