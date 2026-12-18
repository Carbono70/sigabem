import type {Manifest} from '@/lib/package/schema';
import { Link } from "@tanstack/react-router";
import { ArrowRight, Settings2 } from "lucide-react";
import { Button } from "./ui/button";
import { FlowTitle } from "./flow-ui";
import {
  AVOIDANCE_LABELS, DISTANCE_LABELS, ROUTE_CONDITION_LABELS, ROUTE_CONDITION_ORDER,
  featureStateLabel, type RoutePreferenceEvaluation, type RoutePreferences, type RoutePreferencesSearch,
} from "@/lib/route-preferences";

export function RoutePreferencesGate({ search }: { search: RoutePreferencesSearch }) {
  return <div className="planning-card space-y-5">
    <FlowTitle>Preferências do trajeto</FlowTitle>
    <p>Antes de escolher origem e destino, responda como o SigaBem deve comparar os trajetos deste aparelho.</p>
    <p className="text-sm">Você poderá revisar essas escolhas depois. Nenhuma gravação é reproduzida nesta etapa.</p>
    <Button asChild className="w-full"><Link to="/preferencias-trajeto" search={search}>Responder preferências e continuar<ArrowRight aria-hidden /></Link></Button>
  </div>;
}

export function RoutePreferencesSummary({ preferences, search }: { preferences: RoutePreferences; search: RoutePreferencesSearch; manifest?:Manifest|undefined }) {
  return <section className="support-band space-y-3" aria-labelledby="route-preferences-summary-title">
    <h2 id="route-preferences-summary-title" className="font-bold">Suas preferências do trajeto</h2>
    <dl className="space-y-2 text-sm">
      {ROUTE_CONDITION_ORDER.map(key => <div key={key}><dt className="inline font-semibold">{ROUTE_CONDITION_LABELS[key]}: </dt><dd className="inline">{AVOIDANCE_LABELS[preferences.conditions[key]]}.</dd></div>)}
      <div><dt className="inline font-semibold">Distância: </dt><dd className="inline">{DISTANCE_LABELS[preferences.distance]}.</dd></div>
    </dl>
    <Button asChild variant="outline" className="w-full"><Link to="/preferencias-trajeto" search={search}><Settings2 aria-hidden />Editar preferências do trajeto</Link></Button>
  </section>;
}

export function RoutePreferenceFailures({ evaluation }: { evaluation: RoutePreferenceEvaluation }) {
  return <ul className="space-y-1 text-sm" aria-label="Incompatibilidades com suas exigências">
    {evaluation.failures.map(failure => <li key={failure.condition}><strong>{ROUTE_CONDITION_LABELS[failure.condition]}:</strong> {featureStateLabel(failure.state)}.</li>)}
  </ul>;
}

