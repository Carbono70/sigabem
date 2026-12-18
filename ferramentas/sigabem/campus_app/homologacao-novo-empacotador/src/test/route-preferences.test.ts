import { describe, expect, it } from "vitest";
import {
  DEFAULT_ROUTE_PREFERENCES, evaluateRouteChoices, parseRoutePreferencesSearch, readRoutePreferences, recommendCompatibleRoutes,
  type RouteConditionKey, type RoutePreferences,
} from "../lib/route-preferences";
import { DEFAULT_PREFS, parsePrefs } from "../lib/prefs";
import { syntheticManifest } from "./navigation-fixture";
import type { Manifest, Route } from "../lib/package/schema";
import { parsePackageFile } from "../lib/package/importer";

const preferences = (conditions: Partial<RoutePreferences["conditions"]> = {}, distance: RoutePreferences["distance"] = "other_preferences"): RoutePreferences => ({
  conditions: { ...DEFAULT_ROUTE_PREFERENCES.conditions, ...conditions }, distance,
});

function singleRoute(segments: Record<string, unknown>[]) {
  const m = syntheticManifest();
  const route = m.routes[0]!;
  m.segments = segments.map((segment, index) => ({ id: `segment-${index}`, ...segment }));
  route.segment_ids = m.segments.map(segment => segment.id);
  return { m, route };
}

function state(segments: Record<string, unknown>[], condition: RouteConditionKey, routePreferences = preferences()) {
  const { m, route } = singleRoute(segments);
  const evaluation = evaluateRouteChoices(m, [route], routePreferences);
  return (evaluation.compatible[0] ?? evaluation.incompatible[0])!.states[condition];
}

interface RouteSpec { id: string; distance?: number | null; segment?: Record<string, unknown>; conditions?: Route["conditions"] }
function routeCollection(specs: RouteSpec[]): Manifest {
  const m = syntheticManifest();
  const base = m.routes[0]!;
  m.routes = specs.map(spec => ({ ...base, id: spec.id, distance_m: spec.distance === undefined ? 100 : spec.distance, segment_ids: [`${spec.id}-segment`], conditions: spec.conditions ?? [] }));
  m.segments = specs.map(spec => ({ id: `${spec.id}-segment`, ...spec.segment }));
  return m;
}

describe("route preference persistence migration", () => {
  it("keeps legacy output, font, contrast and detail while requiring the new onboarding", () => {
    const parsed = parsePrefs('{"fontScale":200,"highContrast":true,"outputMode":"screen_reader","audioChoiceMade":true,"detailMode":"detalhado"}');
    expect(parsed).toMatchObject({ fontScale: 200, highContrast: true, outputMode: "screen_reader", audioChoiceMade: true, detailMode: "detalhado", routePreferencesCompleted: false });
    expect(parsed.routePreferences).toEqual(DEFAULT_ROUTE_PREFERENCES);
  });

  it("round-trips a complete valid payload without resetting existing preferences", () => {
    const original = { ...DEFAULT_PREFS, fontScale: 150 as const, highContrast: true, outputMode: "screen_reader" as const, detailMode: "detalhado" as const,
      routePreferences: preferences({ stairs_or_steps: "must_avoid", ramps: "prefer_avoid" }, "shortest_distance"), routePreferencesCompleted: true };
    expect(parsePrefs(JSON.stringify(original))).toEqual(original);
  });

  it.each([
    '{"routePreferencesCompleted":true}',
    '{"routePreferencesCompleted":true,"routePreferences":null}',
    '{"routePreferencesCompleted":true,"routePreferences":{"conditions":{"tactile_discontinuity":"maybe"},"distance":"other_preferences"}}',
    '{"routePreferencesCompleted":true,"routePreferences":{"conditions":{"tactile_discontinuity":"no_preference","stairs_or_steps":"no_preference","ramps":"no_preference","vehicles":"no_preference"},"distance":"fastest"}}',
    'broken',
  ])("does not complete onboarding from corrupt payload %s", raw => {
    expect(parsePrefs(raw).routePreferencesCompleted).toBe(false);
  });

  it("requires every condition and a valid distance for a valid standalone payload", () => {
    expect(readRoutePreferences(DEFAULT_ROUTE_PREFERENCES).valid).toBe(true);
    expect(readRoutePreferences({ conditions: { ...DEFAULT_ROUTE_PREFERENCES.conditions, vehicles: true }, distance: "other_preferences" }).valid).toBe(false);
  });
});

describe("conservative route feature evaluation", () => {
  it("keeps empty or unverifiable segments unknown but compatible when nothing must be avoided", () => {
    const { m, route } = singleRoute([]);
    const result = evaluateRouteChoices(m, [route], preferences());
    expect(result.compatible[0]?.states).toEqual({ tactile_discontinuity: "not_verifiable", stairs_or_steps: "not_verifiable", ramps: "not_verifiable", vehicles: "not_verifiable" });
    expect(result.incompatible).toHaveLength(0);
  });

  it.each([
    [[], "not_verifiable"],
    [[{ piso_tatil: true, tatil_interrupcoes: false }], "absent"],
    [[{ piso_tatil: true }], "not_verifiable"],
    [[{ tatil_interrupcoes: false }], "not_verifiable"],
    [[{ piso_tatil: false, tatil_interrupcoes: false }], "present"],
    [[{ piso_tatil: true, tatil_interrupcoes: true }], "present"],
    [[{ piso_tatil: true, tatil_interrupcoes: false }, {}], "not_verifiable"],
    [[{ piso_tatil: "false", tatil_interrupcoes: false }], "not_verifiable"],
  ] as const)("evaluates tactile discontinuity with explicit continuity support %#", (segments, expected) => {
    expect(state([...segments], "tactile_discontinuity")).toBe(expected);
  });

  it.each(["escada", "rampa"] as const)("uses strict true/false for %s across every segment", key => {
    const condition: RouteConditionKey = key === "escada" ? "stairs_or_steps" : "ramps";
    expect(state([{ [key]: false }, { [key]: false }], condition)).toBe("absent");
    expect(state([{ [key]: false }, {}], condition)).toBe("not_verifiable");
    expect(state([{ [key]: false }, { [key]: true }], condition)).toBe("present");
    expect(state([{ [key]: 0 }], condition)).toBe("not_verifiable");
    expect(state([], condition)).toBe("not_verifiable");
  });

  it.each([
    [[{ vehicle_crossing: false, vehicle_shared_circulation: false }], "absent"],
    [[{ vehicle_crossing: false }], "not_verifiable"],
    [[{ vehicle_shared_circulation: false }], "not_verifiable"],
    [[{ rua: false }], "not_verifiable"],
    [[{ faixa_pedestre: false }], "not_verifiable"],
    [[{ vehicle_crossing: false, vehicle_shared_circulation: false, rua: true }], "present"],
    [[{ vehicle_crossing: false, vehicle_shared_circulation: false, faixa_pedestre: true }], "present"],
    [[{ vehicle_crossing: true, vehicle_shared_circulation: false }], "present"],
    [[{ vehicle_crossing: false, vehicle_shared_circulation: true }], "present"],
    [[{ vehicle_crossing: false, vehicle_shared_circulation: false }, {}], "not_verifiable"],
  ] as const)("combines both vehicle dimensions without legacy absence inference %#", (segments, expected) => {
    expect(state([...segments], "vehicles")).toBe(expected);
  });

  it("uses known positive route warnings but never treats omitted or negative warnings as absence", () => {
    const { m, route } = singleRoute([]);
    expect(state([], "ramps")).toBe("not_verifiable");
    route.conditions = [{ code: "ramp", status: "available" }];
    expect(evaluateRouteChoices(m, [route], preferences()).compatible[0]?.states.ramps).toBe("present");
    route.conditions = [{ code: "ramp", status: "absent" }];
    expect(evaluateRouteChoices(m, [route], preferences()).compatible[0]?.states.ramps).toBe("not_verifiable");
    route.conditions = [{ code: "piso_tatil", status: "absent" }];
    expect(evaluateRouteChoices(m, [route], preferences()).compatible[0]?.states.tactile_discontinuity).toBe("not_verifiable");
  });
});

describe("hard filtering, preference ranking and deterministic fallback", () => {
  it("applies must_avoid before distance and excludes present and unknown without relaxation", () => {
    const m = routeCollection([
      { id: "present-short", distance: 1, segment: { escada: true } },
      { id: "unknown-shortest", distance: 0, segment: {} },
      { id: "absent-long", distance: 100, segment: { escada: false } },
    ]);
    const result = evaluateRouteChoices(m, m.routes, preferences({ stairs_or_steps: "must_avoid" }, "shortest_distance"));
    expect(result.compatible.map(item => item.route.id)).toEqual(["absent-long"]);
    expect(result.incompatible.map(item => item.route.id).sort()).toEqual(["present-short", "unknown-shortest"]);
    const present = result.incompatible.find(item => item.route.id === "present-short")!;
    const unknown = result.incompatible.find(item => item.route.id === "unknown-shortest")!;
    expect(present.failures).toEqual([{ condition: "stairs_or_steps", state: "present" }]);
    expect(unknown.failures).toEqual([{ condition: "stairs_or_steps", state: "not_verifiable" }]);
  });

  it("ranks prefer_avoid as absent, present, then not verifiable", () => {
    const m = routeCollection([
      { id: "unknown", segment: {} },
      { id: "present", segment: { escada: true } },
      { id: "absent", segment: { escada: false } },
    ]);
    expect(evaluateRouteChoices(m, m.routes, preferences({ stairs_or_steps: "prefer_avoid" })).compatible.map(item => item.route.id)).toEqual(["absent", "present", "unknown"]);
  });

  it("uses tactile, stairs, vehicles and ramps as deterministic soft-score ties", () => {
    const m = routeCollection([
      { id: "a-tactile-present", segment: { piso_tatil: false, escada: false, vehicle_crossing: false, vehicle_shared_circulation: false, rampa: false } },
      { id: "z-stairs-present", segment: { piso_tatil: true, tatil_interrupcoes: false, escada: true, vehicle_crossing: false, vehicle_shared_circulation: false, rampa: false } },
    ]);
    const result = evaluateRouteChoices(m, m.routes, preferences({ tactile_discontinuity: "prefer_avoid", stairs_or_steps: "prefer_avoid" }));
    expect(result.compatible.map(item => [item.route.id, item.softScore])).toEqual([["z-stairs-present", 1], ["a-tactile-present", 1]]);
  });

  it("switches soft and distance priority only after the same hard filter", () => {
    const m = routeCollection([
      { id: "present-short", distance: 10, segment: { escada: true } },
      { id: "absent-long", distance: 100, segment: { escada: false } },
    ]);
    expect(evaluateRouteChoices(m, m.routes, preferences({ stairs_or_steps: "prefer_avoid" }, "other_preferences")).compatible[0]?.route.id).toBe("absent-long");
    expect(evaluateRouteChoices(m, m.routes, preferences({ stairs_or_steps: "prefer_avoid" }, "shortest_distance")).compatible[0]?.route.id).toBe("present-short");
  });

  it("uses the validated length criterion and then IDs for final ties", () => {
    const m = routeCollection([{ id: "z", distance: 100, segment: { escada: false } }, { id: "a", distance: 100, segment: { escada: false } }, { id: "short", distance: 50, segment: { escada: false } }]);
    expect(evaluateRouteChoices(m, m.routes, preferences()).compatible.map(item => item.route.id)).toEqual(["short", "a", "z"]);
    const unknown = routeCollection([{ id: "z", distance: null }, { id: "a", distance: null }]);
    const ranked = evaluateRouteChoices(unknown, unknown.routes, preferences());
    expect(ranked.compatible.map(item => item.route.id)).toEqual(["a", "z"]);
    expect(recommendCompatibleRoutes(ranked.compatible, preferences())).toBeNull();
  });

  it("recommends a soft winner even when every distance is unknown", () => {
    const m = routeCollection([{ id: "unknown", distance: null, segment: {} }, { id: "absent", distance: null, segment: { escada: false } }]);
    const ranked = evaluateRouteChoices(m, m.routes, preferences({ stairs_or_steps: "prefer_avoid" }));
    expect(recommendCompatibleRoutes(ranked.compatible, preferences({ stairs_or_steps: "prefer_avoid" }))?.route.id).toBe("absent");
  });

  it("breaks a best-soft-group tie by distance without promoting a shorter worse route", () => {
    const m = routeCollection([
      { id: "a-no-ramp", distance: 200, segment: { rampa: false } },
      { id: "b-no-ramp", distance: 300, segment: { rampa: false } },
      { id: "c-ramp", distance: 50, segment: { rampa: true } },
    ]);
    const soft = preferences({ ramps: "prefer_avoid" });
    const ranked = evaluateRouteChoices(m, m.routes, soft);
    expect(ranked.compatible.map(item => item.route.id)).toEqual(["a-no-ramp", "b-no-ramp", "c-ramp"]);
    const recommendation = recommendCompatibleRoutes(ranked.compatible, soft);
    expect(recommendation?.route.id).toBe("a-no-ramp");
    expect(recommendation?.reason).not.toMatch(/empacotador|custo equivalente|identificador|não verificável|ausência registrada|Distância:/i);

    const shortest = preferences({ ramps: "prefer_avoid" }, "shortest_distance");
    const distanceRanked = evaluateRouteChoices(m, m.routes, shortest);
    expect(recommendCompatibleRoutes(distanceRanked.compatible, shortest)?.route.id).toBe("c-ramp");
  });

  it("does not use a worse group's valid distance when the best soft group has unknown distances", () => {
    const m = routeCollection([
      { id: "a-no-ramp", distance: null, segment: { rampa: false } },
      { id: "b-no-ramp", distance: null, segment: { rampa: false } },
      { id: "c-ramp", distance: 50, segment: { rampa: true } },
    ]);
    const soft = preferences({ ramps: "prefer_avoid" });
    const ranked = evaluateRouteChoices(m, m.routes, soft);
    expect(ranked.compatible.map(item => item.route.id)).toEqual(["a-no-ramp", "b-no-ramp", "c-ramp"]);
    expect(recommendCompatibleRoutes(ranked.compatible, soft)).toBeNull();
  });

  it("keeps hard restrictions unchanged before the best-soft-group distance tie-break", () => {
    const m = routeCollection([
      { id: "a-no-ramp", distance: 200, segment: { rampa: false } },
      { id: "b-no-ramp", distance: 300, segment: { rampa: false } },
      { id: "c-ramp", distance: 50, segment: { rampa: true } },
    ]);
    const hard = preferences({ ramps: "must_avoid" });
    const ranked = evaluateRouteChoices(m, m.routes, hard);
    expect(ranked.compatible.map(item => item.route.id)).toEqual(["a-no-ramp", "b-no-ramp"]);
    expect(ranked.incompatible.map(item => item.route.id)).toEqual(["c-ramp"]);
    expect(recommendCompatibleRoutes(ranked.compatible, hard)?.route.id).toBe("a-no-ramp");
  });

  it("indexes the manifest segments once for a whole route collection", () => {
    const m = routeCollection([{ id: "a" }, { id: "b" }, { id: "c" }]);
    let mapCalls = 0;
    m.segments = new Proxy(m.segments, { get(target, property, receiver) { if (property === "map") mapCalls++; return Reflect.get(target, property, receiver); } });
    evaluateRouteChoices(m, m.routes, preferences());
    expect(mapCalls).toBe(1);
  });
});

it("does not accept the standalone candidate route-choice format as an installable map", async () => {
  await expect(parsePackageFile("candidate.json", new TextEncoder().encode(JSON.stringify({ format: "sigabem.route-choice/1", schema_version: 1 })))).rejects.toThrow(/format|Formato/);
});

describe("allowlisted route-preference return search", () => {
  it("preserves local pair and locality fields while rejecting an external return target", () => {
    expect(parseRoutePreferencesSearch({ from: "https://external.invalid", origin: "A", destination: "B", routeId: "r", originLocality: "campus", destinationParentLocality: "building" })).toMatchObject({ from: "preferencias", origin: "A", destination: "B", routeId: "r", originLocality: "campus", destinationParentLocality: "building" });
    expect(parseRoutePreferencesSearch({ from: "rotas", originLocality: 4 }).from).toBe("rotas");
  });
});

