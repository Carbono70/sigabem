import { createFileRoute, useNavigate } from "@tanstack/react-router";
import { useState } from "react";
import { ArrowRight } from "lucide-react";
import { Button } from "@/components/ui/button";
import { FlowTitle } from "@/components/flow-ui";
import { useApp } from "@/lib/app-state";
import { pageHead } from "@/lib/page-head";
import { readLocalitySearch } from "@/lib/package/localities";
import {
  AVOIDANCE_LABELS, DISTANCE_LABELS, ROUTE_CONDITION_LABELS, ROUTE_CONDITION_ORDER,
  parseRoutePreferencesSearch, type AvoidancePreference, type DistancePreference, type RouteConditionKey, type RoutePreferences,
} from "@/lib/route-preferences";

export const Route = createFileRoute("/preferencias-trajeto")({
  validateSearch: parseRoutePreferencesSearch,
  head: () => pageHead("Preferências do trajeto", "Salve como evitar condições e comparar distância nos trajetos."),
  component: RoutePreferencesPage,
});

const avoidanceOptions: readonly AvoidancePreference[] = ["must_avoid", "prefer_avoid", "no_preference"];
const distanceOptions: readonly DistancePreference[] = ["shortest_distance", "other_preferences"];

function RoutePreferencesPage() {
  const { prefs, setPrefs } = useApp();
  const search = Route.useSearch();
  const navigate = useNavigate();
  const [draft, setDraft] = useState<RoutePreferences>(() => ({ conditions: { ...prefs.routePreferences.conditions }, distance: prefs.routePreferences.distance }));
  const places = readLocalitySearch(search);
  const pairSearch = { origin: search.origin, destination: search.destination, ...places };

  const returnToOrigin = () => {
    if (search.from === "orientacao") return void navigate({ to: "/orientacao" });
    if (search.from === "pontos") return void navigate({ to: "/pontos", search: pairSearch });
    if (search.from === "rotas") return void navigate({ to: "/rotas", search: pairSearch });
    if (search.from === "rota" && search.routeId) return void navigate({ to: "/rota/$routeId", params: { routeId: search.routeId }, search: places });
    void navigate({ to: "/preferencias" });
  };
  const save = () => {
    setPrefs({ ...prefs, routePreferences: { conditions: { ...draft.conditions }, distance: draft.distance }, routePreferencesCompleted: true });
    returnToOrigin();
  };
  const cancel = () => {
    if (!prefs.routePreferencesCompleted) void navigate({ to: "/" });
    else returnToOrigin();
  };
  const setCondition = (key: RouteConditionKey, value: AvoidancePreference) => setDraft(current => ({
    ...current, conditions: { ...current.conditions, [key]: value },
  }));

  return <form className="route-preferences-form space-y-6" onSubmit={event => { event.preventDefault(); save(); }}>
    <FlowTitle>Preferências do trajeto</FlowTitle>
    <p>Escolha suas preferências. Se uma determinada classe de obstáculos não é aceitável, selecione "preciso evitar". Se ela pode ser contornável, apesar de indesejável, selecione "prefiro evitar". Se é indiferente, selecione "sem preferências".</p>
    <p className="support-band text-sm">Estas escolhas ficam salvas nas Preferências deste aparelho. Você pode revisá-las mais tarde.</p>
    <div className="space-y-5">
      {ROUTE_CONDITION_ORDER.map(key => <fieldset className="preferences-audio space-y-3" key={key}>
        <legend className="font-bold">{ROUTE_CONDITION_LABELS[key]}</legend>
        {avoidanceOptions.map(value => <label className="choice-row flex gap-3 items-start cursor-pointer" key={value}>
          <input type="radio" name={`condition-${key}`} value={value} checked={draft.conditions[key] === value} onChange={() => setCondition(key, value)} />
          <span className="font-semibold">{AVOIDANCE_LABELS[value]}</span>
        </label>)}
      </fieldset>)}
      <fieldset className="preferences-audio space-y-3">
        <legend className="font-bold">Distância</legend>
        <p className="text-sm" id="distance-preference-hint">A menor distância é considerada somente depois de remover trajetos incompatíveis com “Preciso evitar”.</p>
        {distanceOptions.map(value => <label className="choice-row flex gap-3 items-start cursor-pointer" key={value}>
          <input type="radio" name="distance-preference" value={value} checked={draft.distance === value} aria-describedby="distance-preference-hint" onChange={() => setDraft(current => ({ ...current, distance: value }))} />
          <span className="font-semibold">{DISTANCE_LABELS[value]}</span>
        </label>)}
      </fieldset>
    </div>
    <p className="text-sm">Avisos conhecidos podem confirmar uma condição, mas a falta de aviso nunca confirma ausência. Nenhum trajeto é criado ou recalculado.</p>
    <div className="space-y-3">
      <Button type="submit" className="w-full">Salvar e continuar<ArrowRight aria-hidden /></Button>
      <Button type="button" variant="outline" className="w-full" onClick={cancel}>Cancelar</Button>
    </div>
  </form>;
}

