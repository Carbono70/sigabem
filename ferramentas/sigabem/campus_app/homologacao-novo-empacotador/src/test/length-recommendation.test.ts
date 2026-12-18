import { describe, expect, it } from "vitest";
import { distanceLabel, lengthRecommendation, sortedAlternatives, suggestedRoute, validRouteDistance } from "../lib/navigation";
import type { Route } from "../lib/package/schema";
import { syntheticManifest } from "./navigation-fixture";

function alternative(id: string, distance_m: number | null, reason: string | null = null): Route {
  const base = syntheticManifest().routes[0];
  if (!base) throw new Error("Missing fixture");
  return { ...base, id, distance_m, recommendation_reason: reason };
}

describe("initial route cost equals informed total length", () => {
  it("selects the shortest, ignoring contradictory legacy reasons and input order without mutating routes", () => {
    const longer = alternative("longer", 181.2, "Legacy preference for this route");
    const shortest = alternative("shortest", 142);
    const longest = alternative("longest", 333.2);
    const routes = [longest, longer, shortest];
    const before = structuredClone(routes);
    expect(suggestedRoute(routes)?.id).toBe("shortest");
    expect(suggestedRoute([...routes].reverse())?.id).toBe("shortest");
    expect(routes).toEqual(before);
    expect(lengthRecommendation(routes)).toMatchObject({ route: { id: "shortest" }, tied: false, hasUnknown: false });
  });

  it("limits comparison to known distances when some are missing or invalid", () => {
    const routes = [alternative("unknown", null), alternative("bad-negative", -1), alternative("nan", NaN), alternative("infinite", Infinity), alternative("finite", 181.2)];
    expect(lengthRecommendation(routes)).toMatchObject({ route: { id: "finite" }, hasUnknown: true, tied: false });
  });

  it("provides no recommendation when every distance is invalid or absent even with a legacy reason", () => {
    const routes = [null, NaN, Infinity, -Infinity, -1].map((distance, i) => alternative(`invalid-${i}`, distance, "Legacy reason"));
    expect(suggestedRoute(routes)).toBeNull();
    expect(lengthRecommendation(routes)).toBeNull();
    expect(lengthRecommendation([])).toBeNull();
    expect(validRouteDistance(undefined)).toBe(false);
    expect(validRouteDistance("142")).toBe(false);
  });

  it("accepts zero length and does not treat it as missing", () => {
    expect(suggestedRoute([alternative("longer", 1), alternative("zero", 0)])?.id).toBe("zero");
  });

  it("resolves exact ties by identifier regardless of input order and reports the tie with unknowns", () => {
    const routes = [alternative("z", 142), alternative("a", 142), alternative("unknown", null)];
    expect(lengthRecommendation(routes)).toMatchObject({ route: { id: "a" }, tied: true, hasUnknown: true });
    expect(suggestedRoute([...routes].reverse())?.id).toBe("a");
    expect(lengthRecommendation([alternative("a", 142.001), alternative("z", 142)])).toMatchObject({ route: { id: "z" }, tied: false });
  });

  it("uses concise distance labels in explanations", () => {
    const measured = { ...alternative("m", 142), distance_method: "measured" };
    const estimated = { ...alternative("e", 181.2), distance_method: "estimated_polyline_between_linked_entrances" };
    expect(distanceLabel(measured)).toBe("aproximadamente 140 metros");
    expect(distanceLabel(estimated)).toBe("aproximadamente 180 metros");
    expect(lengthRecommendation([measured, estimated])?.reason).toContain(distanceLabel(measured));
    expect(lengthRecommendation([estimated, alternative("unknown", null)])?.reason).toContain(distanceLabel(estimated));
  });

  it.each([
    [0,"aproximadamente 0 metros"],
    [9.999,"aproximadamente 10 metros"],
    [10,"aproximadamente 10 metros"],
    [362.8,"aproximadamente 365 metros"],
    [237.8,"aproximadamente 240 metros"],
    [365,"aproximadamente 365 metros"],
  ])("rounds display distance %s without changing its value", (distance,expected) => {
    const route={...alternative("estimated",distance),distance_method:"estimated"};
    expect(distanceLabel(route)).toBe(expected);expect(route.distance_m).toBe(distance);
  });

  it("rounds measured display while preserving exact numeric ordering", () => {
    const measured={...alternative("measured",362.8),distance_method:"measured"};
    expect(distanceLabel(measured)).toBe("aproximadamente 365 metros");
    const first={...alternative("z-first",362.8),distance_method:"estimated"};
    const second={...alternative("a-second",363.2),distance_method:"estimated"};
    expect(distanceLabel(first)).toBe(distanceLabel(second));
    expect(suggestedRoute([second,first])?.id).toBe("z-first");
    expect(lengthRecommendation([second,first])?.reason).toContain("aproximadamente 365 metros");
  });

  it("keeps methods out of user-facing distance labels", () => {
    expect(distanceLabel({...alternative("missing",12.5),distance_method:null})).toBe("aproximadamente 15 metros");
    expect(distanceLabel({...alternative("custom",12.5),distance_method:"registered_custom"})).toBe("aproximadamente 15 metros");
  });

  it("sorts all alternatives of only the selected pair using lengths and identifiers", () => {
    const m = syntheticManifest();
    m.routes = [alternative("z", 142), alternative("a", 142), alternative("unknown", null), alternative("short", 100), { ...alternative("other-pair", 0), origin: "B", destination: "A" }];
    expect(sortedAlternatives(m, "A", "B").map(r => r.id)).toEqual(["short", "a", "z", "unknown"]);
  });
});

