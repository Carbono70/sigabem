import { producerRankIndex, type ProducerRank } from "./package/producer-ranking";
import { lengthRecommendation, validRouteDistance } from "./navigation";
import { readLocalitySearch, type JourneyLocalities } from "./package/localities";
import type { Manifest, Route, Segment } from "./package/schema";

export type RouteConditionKey = "tactile_discontinuity" | "stairs_or_steps" | "ramps" | "vehicles";
export type AvoidancePreference = "must_avoid" | "prefer_avoid" | "no_preference";
export type DistancePreference = "shortest_distance" | "other_preferences";
export type RouteFeatureState = "present" | "absent" | "not_verifiable";

export interface RoutePreferences {
  conditions: Record<RouteConditionKey, AvoidancePreference>;
  distance: DistancePreference;
}

export const DEFAULT_ROUTE_PREFERENCES: RoutePreferences = {
  conditions: {
    tactile_discontinuity: "no_preference",
    stairs_or_steps: "no_preference",
    ramps: "no_preference",
    vehicles: "no_preference",
  },
  distance: "other_preferences",
};

export const ROUTE_CONDITION_LABELS: Record<RouteConditionKey, string> = {
  tactile_discontinuity: "Descontinuidade do piso tátil",
  stairs_or_steps: "Escadas e degraus",
  ramps: "Rampas",
  vehicles: "Travessias e circulação de veículos",
};
export const ROUTE_CONDITION_ORDER: readonly RouteConditionKey[] = ["tactile_discontinuity", "stairs_or_steps", "ramps", "vehicles"];
const SOFT_TIE_ORDER: readonly RouteConditionKey[] = ["tactile_discontinuity", "stairs_or_steps", "vehicles", "ramps"];
export const AVOIDANCE_LABELS: Record<AvoidancePreference, string> = {
  must_avoid: "Preciso evitar",
  prefer_avoid: "Prefiro evitar",
  no_preference: "Sem preferência",
};
export const DISTANCE_LABELS: Record<DistancePreference, string> = {
  shortest_distance: "Priorizar menor distância",
  other_preferences: "Priorizar as demais preferências",
};
export const PRODUCER_SCORING_UNAVAILABLE = "O mapa não fornece pontuações avançadas do produtor. A ordenação usa os atributos registrados e, quando necessário, o critério de comprimento já validado; nenhuma penalidade adicional é aplicada.";

const object = (value: unknown): value is Record<string, unknown> => typeof value === "object" && value !== null && !Array.isArray(value);
const avoidanceValues: readonly AvoidancePreference[] = ["must_avoid", "prefer_avoid", "no_preference"];

/** A completed marker is accepted only with a complete, strictly valid saved payload. */
export function readRoutePreferences(value: unknown): { preferences: RoutePreferences; valid: boolean } {
  const conditions = object(value) && object(value["conditions"]) ? value["conditions"] : {};
  let valid = object(value) && object(value["conditions"]);
  const parsed = {} as Record<RouteConditionKey, AvoidancePreference>;
  for (const key of ROUTE_CONDITION_ORDER) {
    const candidate = conditions[key];
    if (avoidanceValues.includes(candidate as AvoidancePreference)) parsed[key] = candidate as AvoidancePreference;
    else { parsed[key] = "no_preference"; valid = false; }
  }
  const distance = object(value) && (value["distance"] === "shortest_distance" || value["distance"] === "other_preferences")
    ? value["distance"] : "other_preferences";
  if (object(value) && value["distance"] !== distance) valid = false;
  return { preferences: { conditions: parsed, distance }, valid };
}

export type RoutePreferencesReturnTarget = "preferencias" | "orientacao" | "pontos" | "rotas" | "rota";
export interface RoutePreferencesSearch extends JourneyLocalities {
  from: RoutePreferencesReturnTarget;
  origin: string;
  destination: string;
  routeId: string;
}
const returnTargets: readonly RoutePreferencesReturnTarget[] = ["preferencias", "orientacao", "pontos", "rotas", "rota"];

/** Only local setup targets are representable; arbitrary URLs never become navigation targets. */
export function parseRoutePreferencesSearch(search: Record<string, unknown>): RoutePreferencesSearch {
  const candidate = search["from"];
  const from = returnTargets.includes(candidate as RoutePreferencesReturnTarget) ? candidate as RoutePreferencesReturnTarget : "preferencias";
  return {
    ...readLocalitySearch(search), from,
    origin: typeof search["origin"] === "string" ? search["origin"] : "",
    destination: typeof search["destination"] === "string" ? search["destination"] : "",
    routeId: typeof search["routeId"] === "string" ? search["routeId"] : "",
  };
}

export function routePreferencesSearch(
  from: RoutePreferencesReturnTarget,
  details: Partial<Omit<RoutePreferencesSearch, "from">> = {},
): RoutePreferencesSearch {
  return {
    ...readLocalitySearch(details), from,
    origin: details.origin ?? "", destination: details.destination ?? "", routeId: details.routeId ?? "",
  };
}

export interface RoutePreferenceFailure { condition: RouteConditionKey; state: Exclude<RouteFeatureState, "absent"> }
export interface RoutePreferenceEvaluation {
  producerRank?: ProducerRank;
  route: Route;
  states: Record<RouteConditionKey, RouteFeatureState>;
  conditionScores: Record<RouteConditionKey, number>;
  softScore: number;
  compatible: boolean;
  failures: RoutePreferenceFailure[];
}
export interface RankedRouteChoices {
  compatible: RoutePreferenceEvaluation[];
  incompatible: RoutePreferenceEvaluation[];
}

const combine = (states: RouteFeatureState[]): RouteFeatureState => {
  if (states.includes("present")) return "present";
  return states.length > 0 && states.every(state => state === "absent") ? "absent" : "not_verifiable";
};
const booleanFeature = (segments: (Segment | undefined)[], key: string): RouteFeatureState => combine(segments.map(segment => {
  if (!segment) return "not_verifiable";
  if (segment[key] === true) return "present";
  return segment[key] === false ? "absent" : "not_verifiable";
}));

function tactileDiscontinuity(segments: (Segment | undefined)[]): RouteFeatureState {
  return combine(segments.map(segment => {
    if (!segment) return "not_verifiable";
    if (segment["piso_tatil"] === false || segment["tatil_interrupcoes"] === true) return "present";
    // Continuity requires both explicit tactile support and explicit interruption status.
    if (segment["piso_tatil"] === true && segment["tatil_interrupcoes"] === false) return "absent";
    return "not_verifiable";
  }));
}

function vehicles(segments: (Segment | undefined)[]): RouteFeatureState {
  return combine(segments.map(segment => {
    if (!segment) return "not_verifiable";
    if (segment["vehicle_crossing"] === true || segment["vehicle_shared_circulation"] === true
      || segment["rua"] === true || segment["faixa_pedestre"] === true) return "present";
    // Both modern dimensions must be explicitly absent; legacy false flags cannot certify this.
    if (segment["vehicle_crossing"] === false && segment["vehicle_shared_circulation"] === false) return "absent";
    return "not_verifiable";
  }));
}

const WARNING_CODES: Record<RouteConditionKey, readonly string[]> = {
  tactile_discontinuity: ["tactile_discontinuity", "tatil_interrupcoes", "tactile_interruptions"],
  stairs_or_steps: ["stairs_or_steps", "stairs", "escada"],
  ramps: ["ramps", "ramp", "rampa"],
  vehicles: ["vehicles", "vehicle_crossing", "vehicle_shared_circulation", "crossing"],
};
const POSITIVE_WARNING_STATUSES = new Set(["present", "available", "ok", "partial", "blocked", "damaged", "registered_not_accessible"]);
function hasPositiveWarning(route: Route, condition: RouteConditionKey): boolean {
  return route.conditions.some(item => WARNING_CODES[condition].includes(item.code) && POSITIVE_WARNING_STATUSES.has(item.status));
}

function compareDistances(a: RoutePreferenceEvaluation, b: RoutePreferenceEvaluation): number {
  const left = validRouteDistance(a.route.distance_m) ? a.route.distance_m : null;
  const right = validRouteDistance(b.route.distance_m) ? b.route.distance_m : null;
  if (left !== null && right !== null && left !== right) return left < right ? -1 : 1;
  if ((left === null) !== (right === null)) return left === null ? 1 : -1;
  return 0;
}
function compareSoft(a: RoutePreferenceEvaluation, b: RoutePreferenceEvaluation): number {
  if (a.softScore !== b.softScore) return a.softScore - b.softScore;
  for (const key of SOFT_TIE_ORDER) {
    const difference = a.conditionScores[key] - b.conditionScores[key];
    if (difference) return difference;
  }
  return 0;
}
function compareIds(a: RoutePreferenceEvaluation, b: RoutePreferenceEvaluation): number {
  return a.route.id < b.route.id ? -1 : a.route.id > b.route.id ? 1 : 0;
}
function commonProducerPair(evaluations: RoutePreferenceEvaluation[]):boolean {
 return evaluations.length>0&&!!evaluations[0]?.producerRank&&evaluations.every(e=>e.producerRank?.pair_id===evaluations[0]!.producerRank!.pair_id);
}
function sortEvaluations(evaluations: RoutePreferenceEvaluation[], preferences: RoutePreferences): RoutePreferenceEvaluation[] {
  const useProducer=commonProducerPair(evaluations);
  return [...evaluations].sort((a, b) => {
    if (preferences.distance === "shortest_distance") {
      return compareDistances(a, b) || compareSoft(a, b) || compareIds(a, b);
    }
    return compareSoft(a, b) || (useProducer?a.producerRank!.rank-b.producerRank!.rank:0) || compareDistances(a, b) || compareIds(a, b);
  });
}

/** Build the segment index once for the whole route collection, then evaluate every route against it. */
export function evaluateRouteChoices(manifest: Manifest, routes: Route[], preferences: RoutePreferences): RankedRouteChoices {
  const segmentsById = new Map(manifest.segments.map(segment => [segment.id, segment]));
  const producer=producerRankIndex(manifest);
  const evaluated = routes.map(route => {
    const segments = route.segment_ids.map(id => segmentsById.get(id));
    const states: Record<RouteConditionKey, RouteFeatureState> = {
      tactile_discontinuity: tactileDiscontinuity(segments),
      stairs_or_steps: booleanFeature(segments, "escada"),
      ramps: booleanFeature(segments, "rampa"),
      vehicles: vehicles(segments),
    };
    for (const key of ROUTE_CONDITION_ORDER) {
      if (states[key] !== "present" && hasPositiveWarning(route, key)) states[key] = "present";
    }
    const conditionScores = {} as Record<RouteConditionKey, number>;
    const failures: RoutePreferenceFailure[] = [];
    let softScore = 0;
    for (const key of ROUTE_CONDITION_ORDER) {
      const preference = preferences.conditions[key];
      const state = states[key];
      const score = preference === "prefer_avoid" ? state === "absent" ? 0 : state === "present" ? 1 : 2 : 0;
      conditionScores[key] = score;
      softScore += score;
      if (preference === "must_avoid" && state !== "absent") failures.push({ condition: key, state });
    }
    return { route, states, conditionScores, softScore, compatible: failures.length === 0, failures, ...(producer.has(route.id)?{producerRank:producer.get(route.id)!}:{}) };
  });
  return {
    compatible: sortEvaluations(evaluated.filter(item => item.compatible), preferences),
    incompatible: sortEvaluations(evaluated.filter(item => !item.compatible), preferences),
  };
}

export interface RoutePreferenceRecommendation { route: Route; reason: string }
/** Recommendation is made only inside the hard-compatible set. */
export function recommendCompatibleRoutes(
  compatible: RoutePreferenceEvaluation[],
  preferences: RoutePreferences,
): RoutePreferenceRecommendation | null {
  if (compatible.length < 2) return null;
  const ranked = sortEvaluations(compatible, preferences);
  const top = ranked[0]!, second = ranked[1]!;
  const softFirst = compareSoft(top, second) < 0;
  const producerAvailable=commonProducerPair(ranked);
  if (preferences.distance === "shortest_distance" && validRouteDistance(top.route.distance_m)) {
    const hasUnknownDistance = ranked.some(item => !validRouteDistance(item.route.distance_m));
    return {
      route: top.route,
      reason: hasUnknownDistance
        ? "Entre as opções com distância informada, recomendamos o trajeto mais curto que atende às suas exigências."
        : "Recomendamos este trajeto por ser o mais curto entre as opções que atendem às suas exigências.",
    };
  }
  if (softFirst) {
    return { route: top.route, reason: "Recomendamos este trajeto por atender melhor às suas preferências." };
  }
  if(producerAvailable)return {route:top.route,reason:"Este trajeto atende às suas preferências e é recomendado pelo mapa."};
  const bestSoftGroup = ranked.filter(item => compareSoft(top, item) === 0);
  const fallback = lengthRecommendation(bestSoftGroup.map(item => item.route));
  if (!fallback) return null;
  const lengthReason = fallback.tied
    ? "Recomendamos este trajeto por estar entre os de menor comprimento informado no mapa."
    : "Recomendamos este trajeto por ter o menor comprimento informado no mapa.";
  return { route: fallback.route, reason: fallback.hasUnknown ? `${lengthReason} A comparação usa somente trajetos com distância informada.` : lengthReason };
}

export function featureStateLabel(state: RouteFeatureState): string {
  return state === "present" ? "condição presente" : state === "absent" ? "ausência confirmada pelos atributos" : "não verificável pelos dados do mapa";
}


/** Compare complete access combinations only after the user's native locality context is resolved.
 * Every pair retains its compatible alternatives. Personal priorities precede producer ordering.
 */
export function evaluateAccessCombinations(manifest:Manifest, group:import('./package/access-choices').AccessChoiceGroup, preferences:RoutePreferences){
 const byId=new Map(manifest.routes.map(r=>[r.id,r]));
 const ranking=producerRankIndex(manifest);
 const options=group.combinations.flatMap(combination=>{
  const routes=[...ranking.values()].filter(r=>r.pair_id===combination.pair_id).map(r=>byId.get(r.route_id)).filter((r):r is Route=>!!r);
  const choices=evaluateRouteChoices(manifest,routes,preferences);
  const evaluation=choices.compatible[0];
  return evaluation?[{combination,evaluation}]:[];
 });
 return options.sort((a,b)=>{
  const soft=compareSoft(a.evaluation,b.evaluation);
  const distance=compareDistances(a.evaluation,b.evaluation);
  return (preferences.distance==='shortest_distance'?distance||soft:soft)||a.combination.rank-b.combination.rank;
 });
}
