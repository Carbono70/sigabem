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

  it("retains measurement metadata in calculated explanations", () => {
    const measured = { ...alternative("m", 142), distance_method: "measured" };
    const estimated = { ...alternative("e", 181.2), distance_method: "estimated_polyline_between_linked_entrances" };
    expect(distanceLabel(measured)).toBe("142 m (medida)");
    expect(distanceLabel(estimated)).toBe("181 m (estimada)");
    expect(lengthRecommendation([measured, estimated])?.reason).toContain(distanceLabel(measured));
    expect(lengthRecommendation([estimated, alternative("unknown", null)])?.reason).toContain(distanceLabel(estimated));
  });

  it("sorts all alternatives of only the selected pair using lengths and identifiers", () => {
    const m = syntheticManifest();
    m.routes = [alternative("z", 142), alternative("a", 142), alternative("unknown", null), alternative("short", 100), { ...alternative("other-pair", 0), origin: "B", destination: "A" }];
    expect(sortedAlternatives(m, "A", "B").map(r => r.id)).toEqual(["short", "a", "z", "unknown"]);
  });
});
