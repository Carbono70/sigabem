import type { Manifest, Route } from "./package/schema";
import { departureCoverage } from "./package/departure-coverage";
import { routeTransitions } from "./package/guidance-transitions";
import { routeTitleLabel } from "./route-presentation";

/** Legacy maps have no locality context: the explicitly selected POIs are the honest title. */
export function selectedRouteTitle(m: Manifest, route: Route): string {
  if (m.locality_navigation) return routeTitleLabel(route.title);
  const name = (id: string) => m.pois.find(poi => poi.id === id)?.name ?? id;
  return `${name(route.origin)} → ${name(route.destination)}`;
}

type RecordValue = Record<string, unknown>;
const object = (value: unknown): value is RecordValue => !!value && typeof value === "object" && !Array.isArray(value);
function canonical(value: unknown): string {
  const ordered = (item: unknown): unknown => Array.isArray(item)
    ? item.map(ordered)
    : object(item)
      ? Object.fromEntries(Object.keys(item).sort().map(key => [key, ordered(item[key])]))
      : item;
  return JSON.stringify(ordered(value)) ?? "undefined";
}
function copyWithout(value: object, keys: readonly string[]): RecordValue {
  return Object.fromEntries(Object.entries(value).filter(([key]) => !keys.includes(key)));
}
function indexedId(value: unknown, ids: string[]): unknown {
  return typeof value === "string" && ids.includes(value) ? `#${ids.indexOf(value)}` : value;
}

/** IDs generated separately for equivalent exports are positional; physical/review identities remain. */
function instructionSignature(m: Manifest, route: Route): unknown[] | null {
  const instructions = route.instruction_ids.map(id => m.instructions.find(instruction => instruction.id === id));
  if (!instructions.length || instructions.some(instruction => !instruction)) return null;
  return instructions.map(instruction => {
    const normalized = copyWithout(instruction!, ["id"]);
    if ("section_id" in normalized) normalized["section_id"] = indexedId(normalized["section_id"], route.section_ids);
    return normalized;
  });
}
function sectionSignature(m: Manifest, route: Route): unknown[] | null {
  const sections = route.section_ids.map(id => m.sections.find(section => section.id === id));
  if (sections.some(section => !section)) return null;
  return sections.map(section => {
    const normalized = copyWithout(section!, ["id", "instruction_ids"]);
    normalized["instruction_ids"] = section!.instruction_ids.map(id => indexedId(id, route.instruction_ids));
    return normalized;
  });
}
function transitionSignature(m: Manifest, route: Route): unknown[] {
  return routeTransitions(m, route.id).map(transition => {
    const normalized = copyWithout(transition, ["id", "route_id"]);
    for (const key of ["section_id"]) if (key in normalized) normalized[key] = indexedId(normalized[key], route.section_ids);
    for (const key of ["at_instruction_id", "instruction_id"]) if (key in normalized) normalized[key] = indexedId(normalized[key], route.instruction_ids);
    return normalized;
  });
}
function narrativeSignature(m: Manifest, route: Route): unknown {
  const contract = m.navigation_texts;
  if (!contract) return null;
  const entries = new Map(contract.entries.map(entry => [entry.id, entry]));
  const normalize = (entry: (typeof contract.entries)[number]) => {
    const normalized = copyWithout(entry, ["id"]);
    if (normalized["target_id"] === route.id) delete normalized["target_id"];
    return normalized;
  };
  const boundIds = new Set<string>();
  const bindings = contract.bindings.filter(binding => binding.route_id === route.id).map(binding => {
    boundIds.add(binding.text_id);
    const entry = entries.get(binding.text_id);
    return entry ? { purpose: binding.purpose, entry: normalize(entry) } : { purpose: binding.purpose, missing: true };
  });
  const unbound = contract.entries.filter(entry => entry.target_type === "route" && entry.target_id === route.id && !boundIds.has(entry.id))
    .map(normalize).sort((a, b) => canonical(a).localeCompare(canonical(b)));
  return { bindings, unbound };
}

/** Null means equivalence is not proven, so the route must remain separately visible. */
function equivalentSignature(m: Manifest, route: Route): string | null {
  if (m.locality_navigation || departureCoverage(m, route.id)) return null;
  const path = route["oriented_path"];
  if (!Array.isArray(path) || !path.length) return null;
  const instructions = instructionSignature(m, route);
  const sections = sectionSignature(m, route);
  if (!instructions || !sections) return null;
  const routeData = copyWithout(route, ["id", "title", "source_request", "instruction_ids", "section_ids"]);
  return canonical({
    route: routeData,
    instructions,
    sections,
    transitions: transitionSignature(m, route),
    narratives: narrativeSignature(m, route),
    // Pair/global guards are shared; route status, eligibility, instructions and transitions above retain every local gate.
  });
}

/** Presentation only: ranking and incompatibility evaluation always receive the original full route list. */
export function collapseEquivalentRouteChoices(m: Manifest, routes: Route[], preferredId?: string): Route[] {
  if (m.locality_navigation) return routes;
  const groups: { signature: string | null; routes: Route[] }[] = [];
  for (const route of routes) {
    const signature = equivalentSignature(m, route);
    const group = signature === null ? undefined : groups.find(candidate => candidate.signature === signature);
    if (group) group.routes.push(route);
    else groups.push({ signature, routes: [route] });
  }
  return groups.map(group => group.routes.find(route => route.id === preferredId) ?? group.routes[0]!);
}
