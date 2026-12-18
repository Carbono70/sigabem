import { describe, expect, it } from "vitest";
import { strFromU8, strToU8, unzipSync, zipSync } from "fflate";
import { parsePackageFile, verifyStoredPackage, sha256Hex } from "../lib/package/importer";
import { triStateText, validateReviewScheme } from "../lib/review/scheme";
import { schemeJson, schemeManifest } from "./review-scheme-fixture";

const entry = { route_id: "grouped", scheme_id: "grouped-review", scheme_version: "proposal-1", path: "review/grouped.json", sha256: "0".repeat(64) };
const withSeg = (patch: Record<string, unknown>, remove: string[] = []) => {
  const m = schemeManifest(); const s = schemeJson(m) as { segments: Record<string, unknown>[] };
  s.segments = s.segments.map(g => { const c = { ...g, ...patch }; remove.forEach(k => delete c[k]); return c; });
  return { m, s };
};

describe("segment accessibility flags", () => {
  it("alert_surface true/false/null/absent are accepted; absence stays absent", () => {
    for (const v of [true, false, null]) { const { m, s } = withSeg({ alert_surface: v }); const r = validateReviewScheme(s, entry, m); expect(r.ok).toBe(true); if (r.ok) expect(r.scheme.segments[0]!.alert_surface).toBe(v); }
    const { m, s } = withSeg({}, ["alert_surface"]); const r = validateReviewScheme(s, entry, m);
    expect(r.ok).toBe(true); if (r.ok) expect("alert_surface" in r.scheme.segments[0]!).toBe(false);
  });
  it("rejects string/number alert_surface, tactile_paving and ramp", () => {
    for (const patch of [{ alert_surface: "sim" }, { alert_surface: 1 }, { tactile_paving: "true" }, { tactile_paving: 0 }, { ramp: "null" }, { ramp: 0 }]) {
      const { m, s } = withSeg(patch); expect(validateReviewScheme(s, entry, m).ok).toBe(false);
    }
  });
  it("tactile_paving is preserved separately from alert_surface", () => {
    const { m, s } = withSeg({ tactile_paving: true }, ["alert_surface"]); const r = validateReviewScheme(s, entry, m);
    expect(r.ok).toBe(true); if (r.ok) { expect(r.scheme.segments[0]!.tactile_paving).toBe(true); expect(r.scheme.segments[0]!.alert_surface).toBeUndefined(); }
  });
  it("ramp null is valid and described as não informada, never false", () => {
    const { m, s } = withSeg({ ramp: null, slope_direction: null }); const r = validateReviewScheme(s, entry, m);
    expect(r.ok).toBe(true); if (r.ok) expect(r.scheme.segments[0]!.ramp).toBeNull();
    expect(triStateText(null)).toBe("não informada"); expect(triStateText(false)).toBe("não"); expect(triStateText(true)).toBe("sim"); expect(triStateText(undefined)).toBeNull();
  });
  it("context segment flags follow the same rule", () => {
    const m = schemeManifest(); const s = schemeJson(m) as Record<string, unknown>;
    s["context_segments"] = [{ segment_id: "ctx-1", normalized_geometry: [[0.2, 0.2], [0.3, 0.3]], ramp: null, tactile_paving: false }];
    const r = validateReviewScheme(s, entry, m); expect(r.ok).toBe(true);
    if (r.ok) { expect(r.scheme.context_segments?.[0]).toMatchObject({ ramp: null, tactile_paving: false }); expect("alert_surface" in r.scheme.context_segments![0]!).toBe(false); }
    s["context_segments"] = [{ segment_id: "ctx-1", normalized_geometry: [[0.2, 0.2], [0.3, 0.3]], ramp: "x" }];
    expect(validateReviewScheme(s, entry, m).ok).toBe(false);
  });
  it("real importer: ZIP with alert_surface omitted and ramp null imports, verifies and keeps original bytes", async () => {
    const { m, s } = withSeg({ ramp: null, slope_direction: null }, ["alert_surface"]);
    const schemeBytes = strToU8(JSON.stringify(s));
    const index = { schema_version: 1, schemes: [{ ...entry, sha256: await sha256Hex(schemeBytes) }] };
    const indexBytes = strToU8(JSON.stringify(index));
    (m as { review_resources?: unknown }).review_resources = { schema_version: 1, capabilities: ["review-scheme-v1", "review-location-v1"], index_path: "review/index.json", index_sha256: await sha256Hex(indexBytes) };
    const zip = zipSync({ "manifest.json": strToU8(JSON.stringify(m)), "review/index.json": indexBytes, "review/grouped.json": schemeBytes });
    const pkg = await parsePackageFile("mapa.zip", zip);
    expect(pkg.reviewError).toBeUndefined();
    const stored = pkg.review!.schemes["review/grouped.json"]!;
    expect(stored.scheme.segments.every(g => g.ramp === null && !("alert_surface" in g))).toBe(true);
    expect(strFromU8(stored.bytes)).toBe(strFromU8(schemeBytes));
    expect(strFromU8(stored.bytes)).not.toContain("alert_surface");
    await expect(verifyStoredPackage(pkg)).resolves.toBeUndefined();
    expect(Object.keys(unzipSync(zip))).toContain("review/grouped.json");
  });
});

