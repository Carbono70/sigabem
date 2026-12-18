import { createFileRoute, useNavigate, Link } from "@tanstack/react-router";
import { useEffect, useState, useId } from "react";
import { ArrowRight } from "lucide-react";
import { useApp } from "@/lib/app-state";
import { validPair } from "@/lib/prototype";
import { accessAllowed } from "@/lib/package/localities";
import { Button } from "@/components/ui/button";
import { Back, FlowTitle, PointLabel } from "@/components/flow-ui";
import { pageHead } from "@/lib/page-head";
import { readLocalitySearch } from "@/lib/package/localities";
import { LocalityPoints } from "@/components/locality-points";
import { RoutePreferencesGate, RoutePreferencesSummary } from "@/components/route-preferences-ui";
import { routePreferencesSearch } from "@/lib/route-preferences";

export const Route = createFileRoute("/pontos")({ validateSearch: (search: Record<string, unknown>) => ({ ...readLocalitySearch(search), origin: typeof search["origin"] === "string" ? search["origin"] : "", destination: typeof search["destination"] === "string" ? search["destination"] : "" }), head: () => pageHead("Origem e destino", "Escolha os pontos do mapa importado."), component: Points });

function Points() {
  const { ready, pkg, prefs } = useApp();
  const search = Route.useSearch();
  const [origin, setOrigin] = useState(search.origin);
  const [destination, setDestination] = useState(search.destination);
  const navigate = useNavigate();
  const oid = useId(), did = useId(), hintId = useId();
  const m = pkg?.manifest;
  const mapKey = m ? `${m.package_id}:${m.package_version}` : "";
  const preferenceSearch = routePreferencesSearch("pontos", { ...search, origin: search.origin, destination: search.destination });

  // Selections belong to one map and must remain currently enabled; never mix maps or stale availability.
  useEffect(() => {
    if (!m) return;
    setOrigin(current => current && !accessAllowed(m, current, false) ? "" : current);
    setDestination(current => current && (current === origin || !accessAllowed(m, current, true)) ? "" : current);
  }, [mapKey, origin]); // eslint-disable-line react-hooks/exhaustive-deps
  const choosePoints = (nextOrigin: string, nextDestination: string) => {
    setOrigin(nextOrigin); setDestination(nextDestination);
    if (m && validPair(m, nextOrigin, nextDestination)) void navigate({ to: "/rotas", search: { origin: nextOrigin, destination: nextDestination } });
  };

  if (ready && !prefs.routePreferencesCompleted) return <RoutePreferencesGate search={preferenceSearch} />;
  return <div className="planning-card space-y-5"><Back to="/orientacao" /><FlowTitle>De onde você sai? Aonde quer chegar?</FlowTitle>{!ready ? <p role="status">Carregando…</p> : !m ? <Button asChild><Link to="/mapa">Escolher mapa</Link></Button> : <>
    <RoutePreferencesSummary manifest={m} preferences={prefs.routePreferences} search={preferenceSearch} />
    {m.locality_navigation ? <LocalityPoints key={mapKey} m={m} initial={search} preferences={prefs.routePreferences} /> : <form className="space-y-5" onSubmit={event => { event.preventDefault(); if (validPair(m, origin, destination)) void navigate({ to: "/rotas", search: { origin, destination } }); }}>
      <p id={hintId} className="text-sm text-muted-foreground">Ao escolher os dois pontos, você seguirá para as opções de rota.</p>
      <div className="point-field point-field-origin"><label htmlFor={oid}><PointLabel>Origem</PointLabel></label><select id={oid} aria-describedby={hintId} value={origin} onChange={event => choosePoints(event.target.value, destination === event.target.value ? "" : destination)}><option value="">Escolha a origem</option>{m.pois.filter(p => accessAllowed(m, p.id, false)).map(p => <option key={p.id} value={p.id}>{p.name}</option>)}</select>{m.pois.find(p => p.id === origin)?.description && <p className="mt-2 text-sm text-muted-foreground">{m.pois.find(p => p.id === origin)?.description}</p>}</div>
      <div className="point-field point-field-destination"><label htmlFor={did}><PointLabel destination>Destino</PointLabel></label><select id={did} aria-describedby={hintId} value={destination} onChange={event => choosePoints(origin, event.target.value)}><option value="">Escolha o destino</option>{m.pois.filter(p => p.id !== origin && accessAllowed(m, p.id, true)).map(p => <option key={p.id} value={p.id}>{p.name}</option>)}</select>{m.pois.find(p => p.id === destination)?.description && <p className="mt-2 text-sm text-muted-foreground">{m.pois.find(p => p.id === destination)?.description}</p>}</div>
      <Button type="submit" disabled={!validPair(m, origin, destination)} className="w-full">Escolher trajeto<ArrowRight aria-hidden /></Button>
    </form>}
  </>}</div>;
}

