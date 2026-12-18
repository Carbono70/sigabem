import { createFileRoute, useNavigate, Link } from "@tanstack/react-router";
import { useEffect, useState, useId } from "react";
import { ArrowRight } from "lucide-react";
import { useApp } from "@/lib/app-state";
import { validPair } from "@/lib/prototype";
import { Button } from "@/components/ui/button";
import { Back, FlowTitle, PointLabel } from "@/components/flow-ui";
import { pageHead } from "@/lib/page-head";
import { readLocalitySearch } from '@/lib/package/localities';
import { LocalityPoints } from '@/components/locality-points';
export const Route = createFileRoute("/pontos")({ validateSearch: (s: Record<string, unknown>) => ({ ...readLocalitySearch(s), origin: typeof s["origin"] === "string" ? s["origin"] : "", destination: typeof s["destination"] === "string" ? s["destination"] : "" }), head: () => pageHead("Origem e destino", "Escolha os pontos do mapa importado."), component: Points });
function Points() {
 const { ready, pkg } = useApp(); const search = Route.useSearch(); const [origin,setOrigin] = useState(search.origin); const [destination,setDestination] = useState(search.destination); const navigate = useNavigate(); const oid = useId(); const did = useId(); const hintId = useId(); const m = pkg?.manifest;
 // Selections belong to one map: drop ids the current manifest does not declare (never mix maps).
 const mapKey = m ? `${m.package_id}:${m.package_version}` : "";
 useEffect(() => { if (!m) return; const has = (id: string) => m.pois.some(p => p.id === id); setOrigin(o => (o && !has(o) ? "" : o)); setDestination(d => (d && !has(d) ? "" : d)); }, [mapKey]); // eslint-disable-line react-hooks/exhaustive-deps
 const choosePoints = (nextOrigin: string, nextDestination: string) => {
  setOrigin(nextOrigin); setDestination(nextDestination);
  if (m && validPair(m,nextOrigin,nextDestination)) void navigate({ to: "/rotas", search: { origin: nextOrigin, destination: nextDestination } });
 };
 return <div className="planning-card space-y-5"><Back to="/orientacao" /><FlowTitle>De onde você sai? Aonde quer chegar?</FlowTitle>{!ready ? <p role="status">Carregando…</p> : !m ? <Button asChild><Link to="/mapa">Escolher mapa</Link></Button> : m.locality_navigation ? <LocalityPoints key={mapKey} m={m} initial={search}/> : <form className="space-y-5" onSubmit={e => { e.preventDefault(); if (validPair(m,origin,destination)) void navigate({ to: "/rotas", search: { origin, destination } }); }}>
 <p id={hintId} className="text-sm text-muted-foreground">Ao escolher os dois pontos, você seguirá para as opções de rota.</p>
 <div className="point-field point-field-origin"><label htmlFor={oid}><PointLabel>Origem</PointLabel></label><select id={oid} aria-describedby={hintId} value={origin} onChange={e => choosePoints(e.target.value,destination === e.target.value ? "" : destination)}><option value="">Escolha a origem</option>{m.pois.map(p => <option key={p.id} value={p.id} disabled={p.active === false || p.destination === false}>{p.name}{p.active === false ? " (indisponível)" : ""}</option>)}</select>{m.pois.find(p => p.id === origin)?.description && <p className="mt-2 text-sm text-muted-foreground">{m.pois.find(p => p.id === origin)?.description}</p>}</div>
 <div className="point-field point-field-destination"><label htmlFor={did}><PointLabel destination>Destino</PointLabel></label><select id={did} aria-describedby={hintId} value={destination} onChange={e => choosePoints(origin,e.target.value)}><option value="">Escolha o destino</option>{m.pois.map(p => <option key={p.id} value={p.id} disabled={p.active === false || p.destination === false || p.id === origin}>{p.name}{p.active === false || p.destination === false ? " (indisponível)" : ""}</option>)}</select>{m.pois.find(p => p.id === destination)?.description && <p className="mt-2 text-sm text-muted-foreground">{m.pois.find(p => p.id === destination)?.description}</p>}</div>
 <Button type="submit" disabled={!validPair(m,origin,destination)} className="w-full">Escolher trajeto<ArrowRight aria-hidden /></Button></form>}</div>;
}
