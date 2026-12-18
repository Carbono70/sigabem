import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { unzipSync, zipSync, strToU8 } from "fflate";
import { buildAnnotation, captureReviewContext, REVIEW_CATEGORIES, type ReviewAnnotation } from "../lib/review/model";
import { buildReviewExport } from "../lib/review/export";
import { loadSender, metadataDisplayName, reviewFileName, safeSenderName, saveSender } from "../lib/review/sender";
import { buildingPath, isSelectionTap, schemePlane, schemeViewport, validateReviewScheme } from "../lib/review/scheme";
import { locationFromCell, locationFromPoint } from "../lib/review/location";
import { parsePackageFile } from "../lib/package/importer";
import { startSession } from "../lib/navigation";
import { schemeFiles, schemeJson, schemeManifest } from "./review-scheme-fixture";

afterEach(() => { cleanup(); localStorage.clear(); vi.restoreAllMocks(); });
const entry = { route_id: "grouped", scheme_id: "grouped-review", scheme_version: "proposal-1", path: "review/grouped.json", sha256: "a".repeat(64) };
const validScheme = () => { const m = schemeManifest(); const c = validateReviewScheme(schemeJson(m), entry, m); if (!c.ok) throw new Error(c.errors.join(" ")); return c.scheme; };
const note = (): ReviewAnnotation => ({ id: "note-1", user_id: "private-owner", created_at: "2026-11-06T00:00:00Z", updated_at: "2026-11-06T00:00:00Z", category: "map_error", description: "Relato legado", persistence: "unknown", location_scheme: null, photos: [], context: { package_id: "p", package_version: "1", route_id: "r", route_title: "Título real", reading_mode: "detalhado", instructions: [{ id: "i", text: "Roteiro real" }], consult_index: 0, confirmed_index: 0, captured_at: "2026-11-06T00:00:00Z" } });

describe("annotator compatibility and sender", () => {
  it("offers exactly four new category ids, preserves legacy category and point across edit/export", async () => {
    expect(REVIEW_CATEGORIES.map(c => c[0])).toEqual(["poi_condition", "script", "audio", "observation"]);
    const old = note(); const scheme = validScheme(); old.location_scheme = locationFromPoint(scheme, "a".repeat(64), .3, .4, "keyboard", "Original");
    const updated = buildAnnotation({ category: old.category, description: "Editado", location_text: "", persistence: old.persistence, location: old.location_scheme, photos: [] }, { previous: old, context: { ...old.context, route_title: "Não usar" }, userId: old.user_id, id: "new", now: new Date("2026-11-06T20:00:00Z") });
    expect(updated.category).toBe("map_error"); expect(updated.context).toBe(old.context); expect(updated.location_scheme?.position_normalized).toEqual([.3, .4]);
    const bytes = strToU8(JSON.stringify(scheme)); const { sha256Hex } = await import("../lib/package/importer"); const sha = await sha256Hex(bytes);
    if (updated.location_scheme) updated.location_scheme.scheme_sha256 = sha;
    const result = await buildReviewExport({ annotations: [updated], pkg: null, senderName: "Ricardo", now: new Date("2026-11-06T20:42:00Z"), reviewId: "12345678-1111-2222-3333-444444444444", getSchemeBytes: async () => ({ sha256: sha, scheme_id: scheme.scheme_id, scheme_version: scheme.scheme_version, package_id: "p", package_version: "1", route_id: "r", bytes }) });
    if (!result.ok) throw new Error(result.errors.join(" "));
    const r = JSON.parse(new TextDecoder().decode(unzipSync(result.bytes)["review.json"]));
    expect(r.annotations[0].category).toBe("map_error"); expect(r.annotations[0].location.position_normalized).toEqual([.3,.4]);
    expect(r.author).toEqual({ display_name: "Ricardo", verification: "declared/unverified", role: "sender" });
    expect(r.created_at).toBe("2026-11-06T20:42:00.000Z"); expect(r).not.toHaveProperty("user_id"); expect(JSON.stringify(r)).not.toContain("private-owner");
    expect(result.fileName).toBe("sigabem-anotacoes-Ricardo-20261106-204200Z-12345678.zip");
  });
  it("requires a nonblank sender for sending but accepts legacy export without author", async () => {
    const args = { annotations: [note()], pkg: null, getSchemeBytes: async () => null };
    expect((await buildReviewExport({ ...args, senderName: " \n " })).ok).toBe(false);
    const legacy = await buildReviewExport(args); if (!legacy.ok) throw new Error("legacy export");
    expect(JSON.parse(new TextDecoder().decode(unzipSync(legacy.bytes)["review.json"]))).not.toHaveProperty("author");
  });
  it("never derives a name from email and isolates local preference by account", () => {
    expect(metadataDisplayName({ email: "secret@example.test", user_id: "secret", access_token: "secret" })).toBe("");
    expect(metadataDisplayName({ full_name: "  Ana  ", token: "secret" })).toBe("Ana");
    saveSender("a", "Ana"); saveSender("b", "Bia"); expect(loadSender("a")).toBe("Ana"); expect(loadSender("b")).toBe("Bia");
  });
  it("sanitizes Windows/path/control names and limits filename length with UTC timestamp", () => {
    expect(safeSenderName("CON")).toBe("nome-CON");
    expect(safeSenderName("../Ana\\:<>|?*\u0000")).not.toMatch(/[<>:"/\\|?*\u0000]/);
    expect(safeSenderName("a".repeat(100))).toHaveLength(60);
    expect(reviewFileName("Jose\u0301", new Date("2026-11-06T17:42:00-03:00"), "../../unsafe")).toBe("sigabem-anotacoes-José-20261106-204200Z-unsafe.zip");
  });
  it("captures canonical names and real section ordinal, never changes legacy context", () => {
    const m = schemeManifest(); const route = m.routes.find(r => r.id === "grouped"); if (!route) throw new Error("route");
    const c = captureReviewContext(m, route, startSession(m, route.id, null, "guidance", "trecho"), new Set());
    expect(c?.origin_name).toBe(m.pois.find(p => p.id === route.origin)?.name); expect(c?.section?.ordinal).toBe(1);
    expect(note().context.section).toBeUndefined();
  });
});

describe("global grid and building validation", () => {
  it("C4 is always an area with null position across section/full viewport and zoom", () => {
    const s = validScheme(); const selected = locationFromCell(s, "a".repeat(64), 2, 3, "");
    expect(schemeViewport(s, new Set(["seg-1"]), true)).not.toEqual([0,0,100,100]);
    expect(schemeViewport(s, new Set(), true)).toEqual([0,0,100,schemePlane(s).height]);
    expect(selected).toMatchObject({ cell: "C4", method: "cell", position_normalized: null, uncertainty: { kind: "cell_area", normalized_bounds: [.25,.375,.375,.5] } });
  });
  it("distinguishes tap from drag, including a drag returning to its start", () => {
    expect(isSelectionTap({ x: 10,y: 10,moved: false }, 14,14)).toBe(true);
    expect(isSelectionTap({ x: 10,y: 10,moved: false }, 30,10)).toBe(false);
    expect(isSelectionTap({ x: 10,y: 10,moved: true }, 10,10)).toBe(false);
  });
  it("accepts actual polygons with holes and rejects open/out-of-bounds/duplicate/oversized geometry", () => {
    const m = schemeManifest(); const outer = [[.1,.1],[.9,.1],[.9,.9],[.1,.1]]; const hole = [[.2,.2],[.3,.2],[.3,.3],[.2,.2]];
    const b = { building_id: "real", name: "Prédio real", original_geometry: { type: "Polygon", coordinates: [outer,hole] }, normalized_polygons: [[outer,hole]] };
    const c = validateReviewScheme({ ...schemeJson(m), building_context_version: 1, buildings: [b] },entry,m);
    if (!c.ok) throw new Error(c.errors.join(" ")); const building = c.scheme.buildings?.[0]; if (!building) throw new Error("building");
    expect(buildingPath(building).match(/ Z/g)).toHaveLength(2);
    for (const buildings of [[{...b, normalized_polygons: [[[...outer.slice(0,3)]]]}],[{...b, normalized_polygons: [[[[2,.1],...outer.slice(1)]]]}],[b,b],Array.from({length:501},(_,i)=>({...b,building_id:String(i)}))]) expect(validateReviewScheme({...schemeJson(m),building_context_version:1,buildings},entry,m).ok).toBe(false);
    expect(validateReviewScheme(schemeJson(m),entry,m).ok).toBe(true);
  });
  it("invalid buildings isolate only the visual resource during real ZIP import", async () => {
    const f = await schemeFiles(); const s = {...f.scheme,building_context_version:1,buildings:[{building_id:"x",normalized_polygons:[]}]};
    const bytes = strToU8(JSON.stringify(s)); const {sha256Hex} = await import("../lib/package/importer"); const sha = await sha256Hex(bytes);
    const index = strToU8(JSON.stringify({schema_version:1,schemes:[{...entry,sha256:sha}]}));
    f.manifest["review_resources"] = { schema_version: 1, capabilities: ["review-scheme-v1", "review-location-v1"], index_path: "review/index.json", index_sha256: await sha256Hex(index) };
    const p = await parsePackageFile("invalid-building.zip",zipSync({"manifest.json":strToU8(JSON.stringify(f.manifest)),"review/index.json":index,"review/grouped.json":bytes}));
    expect(p.manifest.routes.length).toBe(f.manifest.routes.length); expect(p.review).toBeUndefined(); expect(p.reviewError).toMatch(/building|prédio/i);
  });
});
