import { describe, expect, it } from "vitest";
import { strToU8, zipSync } from "fflate";
import { parsePackageFile, verifyStoredPackage, createMemoryStore } from "../lib/package/importer";
import { validateReviewIndex, validateReviewResources, validateReviewScheme, gridCellAt, cellBounds, cellLabel, columnLabel } from "../lib/review/scheme";
import { locationFromCell, locationFromPoint, locationErrors } from "../lib/review/location";
import { captureReviewContext } from "../lib/review/model";
import { startSession } from "../lib/navigation";
import { schemeFiles, schemeManifest, schemeJson } from "./review-scheme-fixture";

describe("grid math", () => {
  const grid = { columns: 8, rows: 8, fixed: true as const };
  it("columns are A..Z, origin top-left, labels like C4", () => {
    expect(columnLabel(0)).toBe("A"); expect(columnLabel(25)).toBe("Z");
    expect(cellLabel(2, 3)).toBe("C4");
  });
  it("C4 is an AREA with normalized bounds, not a center point", () => {
    expect(cellBounds(grid, 2, 3)).toEqual([0.25, 0.375, 0.375, 0.5]);
  });
  it("u/v = 1 lands in the last cell; internal borders use floor", () => {
    expect(gridCellAt(grid, 1, 1).label).toBe("H8");
    expect(gridCellAt(grid, 0.25, 0.375).label).toBe("C4"); // exactly on the border -> next cell
    expect(gridCellAt(grid, 0.2499, 0.3749).label).toBe("B3");
    expect(gridCellAt(grid, 0, 0).label).toBe("A1");
  });
});

describe("location builders", () => {
  it("cell method: area with bounds and null point; pointer: approximate point with cell", async () => {
    const m = schemeManifest();
    const { scheme, schemeSha } = await schemeFiles(m);
    const cell = locationFromCell(scheme as never, schemeSha, 2, 3, "perto da rampa");
    expect(cell.method).toBe("cell");
    expect(cell.cell).toBe("C4");
    expect(cell.position_normalized).toBeNull();
    expect(cell.uncertainty).toEqual({ kind: "cell_area", normalized_bounds: [0.25, 0.375, 0.375, 0.5] });
    expect(cell.scheme_sha256).toBe(schemeSha);
    expect(locationErrors(cell)).toEqual([]);
    const pt = locationFromPoint(scheme as never, schemeSha, 0.3, 0.4, "pointer", "");
    expect(pt.method).toBe("pointer");
    expect(pt.cell).toBe("C4");
    expect(pt.position_normalized).toEqual([0.3, 0.4]);
    expect(pt.uncertainty).toEqual({ kind: "approximate_point" });
    expect(locationErrors(pt)).toEqual([]);
  });
  it("rejects tampered stored locations", async () => {
    const m = schemeManifest();
    const { scheme, schemeSha } = await schemeFiles(m);
    const cell = locationFromCell(scheme as never, schemeSha, 2, 3, "");
    expect(locationErrors({ ...cell, position_normalized: [0.1, 0.1] })).not.toEqual([]); // cell area cannot carry a point
    expect(locationErrors({ ...cell, scheme_sha256: "zz" })).not.toEqual([]);
    expect(locationErrors({ ...cell, method: "gps" })).not.toEqual([]);
    expect(locationErrors(null)).not.toEqual([]);
  });
});

describe("review resources validation", () => {
  it("accepts the contractual fixture end-to-end", async () => {
    const m = schemeManifest();
    const { manifest, schemeSha } = await schemeFiles(m);
    const resources = validateReviewResources((manifest as { review_resources?: unknown }).review_resources);
    expect(resources.ok).toBe(true);
    if (!resources.ok) return;
    const index = validateReviewIndex({ schema_version: 1, schemes: [{ route_id: "grouped", scheme_id: "grouped-review", scheme_version: "proposal-1", path: "review/grouped.json", sha256: schemeSha }] }, resources.resources);
    expect(index.ok).toBe(true);
    if (!index.ok) return;
    const scheme = validateReviewScheme(schemeJson(m), index.index.schemes[0]!, m);
    expect(scheme.ok).toBe(true);
  });
  it("refuses malformed resources, unsafe paths and bad hashes", async () => {
    expect(validateReviewResources(null).ok).toBe(false);
    expect(validateReviewResources({ schema_version: 2, capabilities: ["review-scheme-v1", "review-location-v1"], index_path: "review/index.json", index_sha256: "0".repeat(64) }).ok).toBe(false);
    expect(validateReviewResources({ schema_version: 1, capabilities: ["review-scheme-v1"], index_path: "review/index.json", index_sha256: "0".repeat(64) }).ok).toBe(false);
    expect(validateReviewResources({ schema_version: 1, capabilities: ["review-scheme-v1", "review-location-v1"], index_path: "../index.json", index_sha256: "0".repeat(64) }).ok).toBe(false);
    const m = schemeManifest();
    const { manifest } = await schemeFiles(m);
    const resources = validateReviewResources((manifest as { review_resources?: unknown }).review_resources);
    if (!resources.ok) throw new Error("fixture inválida");
    expect(validateReviewIndex({ schema_version: 1, schemes: [{ route_id: "grouped", scheme_id: "x", scheme_version: "1", path: "audio/x.json", sha256: "0".repeat(64) }] }, resources.resources).ok).toBe(false);
    expect(validateReviewIndex({ schema_version: 1, schemes: [{ route_id: "grouped", scheme_id: "x", scheme_version: "1", path: "review/index.json", sha256: "0".repeat(64) }] }, resources.resources).ok).toBe(false);
  });
  it("validates contextual branch geometry and references before rendering", () => {
    const m = schemeManifest(); const base = schemeJson(m);
    const entry = { route_id: "grouped", scheme_id: "grouped-review", scheme_version: "proposal-1", path: "review/grouped.json", sha256: "0".repeat(64) };
    const branch = { segment_id: "branch-1", start_node_id: "n2", end_node_id: "n5", normalized_geometry: [[0.4, 0.6], [0.8, 0.8]], token: "not-rendered" };
    const valid = validateReviewScheme({ ...base, context_segments: [branch] }, entry, m);
    expect(valid.ok).toBe(true);
    if (valid.ok) expect(valid.scheme.context_segments).toEqual([{ segment_id: "branch-1", start_node_id: "n2", end_node_id: "n5", normalized_geometry: [[0.4, 0.6], [0.8, 0.8]] }]);
    for (const bad of [{ ...branch, normalized_geometry: [[0, 0], [Infinity, 1]] }, { ...branch, segment_id: "seg-1" }, { ...branch, start_node_id: {} }]) expect(validateReviewScheme({ ...base, context_segments: [bad] }, entry, m).ok).toBe(false);
    expect(validateReviewScheme({ ...base, description: { origin: {} } }, entry, m).ok).toBe(false);
  });
  it("refuses schemes that disagree with the manifest or exceed limits", async () => {
    const m = schemeManifest();
    const entry = { route_id: "grouped", scheme_id: "grouped-review", scheme_version: "proposal-1", path: "review/grouped.json", sha256: "0".repeat(64) };
    const base = schemeJson(m);
    expect(validateReviewScheme({ ...base, source: { package_id: m.package_id, package_version: "outra" } }, entry, m).ok).toBe(false);
    expect(validateReviewScheme({ ...base, route_id: "inexistente" }, entry, m).ok).toBe(false);
    expect(validateReviewScheme({ ...base, grid: { columns: 27, rows: 8, fixed: true } }, entry, m).ok).toBe(false);
    expect(validateReviewScheme({ ...base, grid: { columns: 8, rows: 8, fixed: false } }, entry, m).ok).toBe(false);
    const segs = base["segments"] as object[];
    const badNorm = { ...base, segments: [{ ...segs[0]!, normalized_geometry: [[0.1, 0.9], [1.2, 0.5]] }, { ...segs[1]! }] };
    expect(validateReviewScheme(badNorm, entry, m).ok).toBe(false);
    const dup = { ...base, segments: [...segs, segs[0]!] };
    expect(validateReviewScheme(dup, entry, m).ok).toBe(false);
    const badRef = { ...base, instructions: [{ id: "i1", text: "x", segment_id: "fantasma" }] };
    expect(validateReviewScheme(badRef, entry, m).ok).toBe(false);
    const badAudio = { ...base, audio_refs: [{ id: "fantasma", path: "audio/x.wav", sha256: "0".repeat(64) }] };
    expect(validateReviewScheme(badAudio, entry, m).ok).toBe(false);
  });
});

describe("importer integration", () => {
  const zipWith = async (tamper?: (files: Record<string, Uint8Array>, m: ReturnType<typeof schemeManifest>) => void) => {
    const m = schemeManifest();
    const { files } = await schemeFiles(m);
    if (tamper) tamper(files, m);
    return parsePackageFile("mapa.zip", zipSync({ "manifest.json": strToU8(JSON.stringify(m)), ...files }));
  };
  it("stores original index/scheme bytes and the source ZIP hash", async () => {
    const pkg = await zipWith();
    expect(pkg.reviewError).toBeUndefined();
    expect(pkg.review?.index.schemes[0]?.route_id).toBe("grouped");
    expect(pkg.review?.schemes["review/grouped.json"]?.scheme.grid.columns).toBe(8);
    expect(pkg.sourceSha256).toMatch(/^[0-9a-f]{64}$/);
    await expect(verifyStoredPackage(pkg)).resolves.toBeUndefined();
  });
  it("invalid optional resources isolate the graphic feature with a warning; the map still imports", async () => {
    const tampered = await zipWith(files => { files["review/grouped.json"] = strToU8("{}"); });
    expect(tampered.review).toBeUndefined();
    expect(tampered.reviewError).toMatch(/Marcação no esquema indisponível/);
    expect(tampered.manifest.routes.length).toBeGreaterThan(0); // navigation data intact
    const badHash = await zipWith((files, m) => { (m as { review_resources?: { index_sha256: string } }).review_resources!.index_sha256 = "1".repeat(64); });
    expect(badHash.review).toBeUndefined();
    expect(badHash.reviewError).toMatch(/Checksum do índice/);
  });
  it("restore revalidation rejects tampered stored scheme bytes", async () => {
    const pkg = await zipWith();
    const tampered = { ...pkg, review: { ...pkg.review!, schemes: { ...pkg.review!.schemes, "review/grouped.json": { bytes: strToU8("{}"), scheme: pkg.review!.schemes["review/grouped.json"]!.scheme } } } };
    await expect(verifyStoredPackage(tampered)).rejects.toThrow(/alterado|inválido/);
    const store = createMemoryStore();
    await store.commit(pkg);
    await expect(store.getActive()).resolves.toBe(pkg);
  });
  it("legacy JSON maps keep working with a text-only warning", async () => {
    const m = schemeManifest();
    (m as { review_resources?: unknown }).review_resources = { schema_version: 1, capabilities: ["review-scheme-v1", "review-location-v1"], index_path: "review/index.json", index_sha256: "0".repeat(64) };
    const pkg = await parsePackageFile("mapa.json", strToU8(JSON.stringify(m)));
    expect(pkg.review).toBeUndefined();
    expect(pkg.reviewError).toMatch(/ZIP/);
  });
});

describe("capture snapshot identity", () => {
  it("new captures carry session/source identity; absent extras become explicit nulls, never inferred", async () => {
    const m = schemeManifest();
    const r = m.routes.find(x => x.id === "grouped")!;
    const s = startSession(m, "grouped", null, "guidance", "detalhado");
    expect(s.id).toBeTruthy();
    const ctx = captureReviewContext(m, r, s, new Set(), new Date(), { sourceSha256: "a".repeat(64), sessionId: s.id ?? null, scheme: { scheme_id: "grouped-review", scheme_version: "proposal-1", scheme_sha256: "b".repeat(64), path: "review/grouped.json" } })!;
    expect(ctx.session_id).toBe(s.id);
    expect(ctx.source_sha256).toBe("a".repeat(64));
    expect(ctx.campus_id).toBe(m.campus_id);
    expect(ctx.source_revision).toBe(m.source_revision);
    expect(ctx.scheme?.scheme_id).toBe("grouped-review");
    const legacy = captureReviewContext(m, r, s, new Set())!;
    expect(legacy.session_id).toBeNull();
    expect(legacy.source_sha256).toBeNull();
    expect(legacy.scheme).toBeNull();
  });
});

