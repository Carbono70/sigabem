import { describe, expect, it } from "vitest";
import { strToU8, unzipSync } from "fflate";
import { Blob as NodeBlob } from "node:buffer";
import type { StoredPackage } from "../lib/package/importer";
import { sha256Hex } from "../lib/package/importer";
import { buildReviewExport, exportSummary, photoSignatureMatches, EXPORT_LIMITATIONS } from "../lib/review/export";
import { locationFromCell } from "../lib/review/location";
import type { ReviewAnnotation, ReviewContext } from "../lib/review/model";
import type { StoredSchemeBytes } from "../lib/review/store";
import { schemeFiles, schemeJson, schemeManifest } from "./review-scheme-fixture";

const ctx = (extra: Partial<ReviewContext> = {}): ReviewContext => ({
  package_id: "synthetic-regression", package_version: "7", map_name: "Mapa sintético",
  route_id: "grouped", route_title: "Validação agrupada", reading_mode: "detalhado",
  instructions: [{ id: "i1", text: "Instrução sintética um.", segment_id: "seg-1", audio_id: "a1" }],
  consult_index: 0, confirmed_index: -1, captured_at: "2026-11-06T00:00:00.000Z",
  session_id: "session-1", source_sha256: "c".repeat(64), campus_id: "synthetic", source_revision: 7, scheme: null,
  ...extra,
});
const photo = (id: string, bytes: number[] = [137, 80, 78, 71, 13, 10, 26, 10]) => ({ id, name: `${id}.png`, type: "image/png", size: bytes.length, blob: new NodeBlob([new Uint8Array(bytes)], { type: "image/png" }) as unknown as Blob });
const ann = (id: string, extra: Partial<ReviewAnnotation> = {}): ReviewAnnotation => ({
  id, user_id: "u1", created_at: "2026-11-06T00:00:00.000Z", updated_at: "2026-11-06T00:00:00.000Z",
  category: "poi_condition", description: `Degrau solto ${id}`, location_text: "perto da rampa", persistence: "unknown",
  context: ctx(), location_scheme: null, photos: [], ...extra,
});

async function schemeStore() {
  const m = schemeManifest();
  const { scheme, schemeBytes, schemeSha } = await schemeFiles(m);
  const stored: StoredSchemeBytes = { sha256: schemeSha, scheme_id: "grouped-review", scheme_version: "proposal-1", route_id: "grouped", package_id: m.package_id, package_version: m.package_version, bytes: schemeBytes };
  return { scheme, schemeSha, getSchemeBytes: async (sha: string) => (sha === schemeSha ? stored : null) };
}

describe("export ZIP (sigabem-field-review v1)", () => {
  it("builds a verifiable ZIP: review.json, relatorio, photos, integridade with real hashes", async () => {
    const { scheme, schemeSha, getSchemeBytes } = await schemeStore();
    const loc = locationFromCell(scheme as never, schemeSha, 2, 3, "perto da rampa");
    const items = [ann("a1", { photos: [photo("f1")] , location_scheme: loc }), ann("a2", { category: "audio" })];
    const result = await buildReviewExport({ annotations: items, pkg: null, getSchemeBytes, now: new Date("2026-11-06T12:00:00Z"), reviewId: "11111111-2222-3333-4444-555555555555" });
    expect(result.ok).toBe(true);
    if (!result.ok) return;
    expect(result.fileName).toBe("sigabem-anotacoes-sem-nome-20261106-120000Z-11111111.zip");
    const files = unzipSync(result.bytes);
    const review = JSON.parse(new TextDecoder().decode(files["review.json"]!));
    expect(review.format).toBe("sigabem-field-review");
    expect(review.schema_version).toBe(1);
    expect(review.review_id).toBe("11111111-2222-3333-4444-555555555555");
    expect(review.session_id).toBe("session-1");
    expect(review.completed).toBe(false);
    expect(review.exporter).toEqual({ app_id: "sigabem", app_version: expect.any(String) });
    expect(review.source_bundle).toMatchObject({ package_id: "synthetic-regression", version: "7", sha256: "c".repeat(64), campus_id: "synthetic", source_revision: 7, map_name: "Mapa sintético" });
    expect(review.annotations).toHaveLength(2);
    expect(review.annotations[0]).toMatchObject({ annotation_id: "a1", category: "poi_condition", description: "Degrau solto a1", location_text: "perto da rampa" });
    expect(review.annotations[0].location.cell).toBe("C4");
    expect(review.annotations[0].location.uncertainty.kind).toBe("cell_area");
    expect(review.annotations[0].photo_refs).toEqual([{ id: "f1", path: expect.stringMatching(/^photos\/[0-9a-f-]{36}\.png$/), mime: "image/png", bytes: 8, sha256: await sha256Hex(new Uint8Array([137, 80, 78, 71, 13, 10, 26, 10])), name: "f1.png" }]);
    expect(review.annotations[1].location).toBeNull();
    expect(review.resources.schemes).toEqual([{ scheme_id: "grouped-review", scheme_version: "proposal-1", sha256: schemeSha, path: `review/${schemeSha}.json` }]);
    expect(review.resources.audio).toEqual([{ audio_id: "a1", status: "not_included", reason: expect.any(String) }]);
    expect(review.limitations).toEqual([...EXPORT_LIMITATIONS]);
    // No credentials or account identifiers anywhere in the envelope.
    const raw = new TextDecoder().decode(files["review.json"]!);
    expect(raw).not.toContain("u1");
    expect(raw).not.toMatch(/email|token|password/i);
    // Photos keep original bytes; scheme file is the original validated bytes.
    expect([...files[review.annotations[0].photo_refs[0].path]!]).toEqual([137, 80, 78, 71, 13, 10, 26, 10]);
    expect(await sha256Hex(files[`review/${schemeSha}.json`]!)).toBe(schemeSha);
    // review/index.json lists only the used scheme.
    const index = JSON.parse(new TextDecoder().decode(files["review/index.json"]!));
    expect(index.schemes).toHaveLength(1);
    // relatorio.txt is readable and mentions the notes.
    const relatorio = new TextDecoder().decode(files["relatorio.txt"]!);
    expect(relatorio).toContain("Degrau solto a1");
    expect(relatorio).toContain("célula C4");
    // integridade.json covers every file but itself, with correct hashes.
    const integrity = JSON.parse(new TextDecoder().decode(files["integridade.json"]!));
    expect(integrity.schema_version).toBe(1);
    const covered = new Set(integrity.files.map((f: { path: string }) => f.path));
    for (const path of Object.keys(files)) {
      if (path === "integridade.json") { expect(covered.has(path)).toBe(false); continue; }
      expect(covered.has(path)).toBe(true);
      const entry = integrity.files.find((f: { path: string }) => f.path === path)!;
      expect(entry.bytes).toBe(files[path]!.length);
      expect(entry.sha256).toBe(await sha256Hex(files[path]!));
    }
  });

  it("keeps stable annotation_ids across reexports but a new review_id each time", async () => {
    const { getSchemeBytes } = await schemeStore();
    const items = [ann("a1")];
    const first = await buildReviewExport({ annotations: items, pkg: null, getSchemeBytes });
    const second = await buildReviewExport({ annotations: items, pkg: null, getSchemeBytes });
    if (!first.ok || !second.ok) throw new Error("export falhou");
    const r1 = JSON.parse(new TextDecoder().decode(unzipSync(first.bytes)["review.json"]!));
    const r2 = JSON.parse(new TextDecoder().decode(unzipSync(second.bytes)["review.json"]!));
    expect(r1.annotations[0].annotation_id).toBe("a1");
    expect(r2.annotations[0].annotation_id).toBe("a1");
    expect(r1.review_id).not.toBe(r2.review_id);
  });

  it("legacy annotations export with explicit nulls and legacy context, never inferred ids", async () => {
    const { getSchemeBytes } = await schemeStore();
    const legacy = ann("old", { context: ctx({ session_id: null, source_sha256: null, scheme: null }) });
    const result = await buildReviewExport({ annotations: [legacy], pkg: null, getSchemeBytes });
    if (!result.ok) throw new Error("export falhou");
    const review = JSON.parse(new TextDecoder().decode(unzipSync(result.bytes)["review.json"]!));
    expect(review.session_id).toBeNull();
    expect(review.source_bundle.sha256).toBeNull();
    expect(review.limitations.join(" ")).toMatch(/contexto legado/);
  });

  it("refuses mixed maps/versions, empty selection, missing scheme bytes and unsupported photos", async () => {
    const { getSchemeBytes } = await schemeStore();
    expect((await buildReviewExport({ annotations: [], pkg: null, getSchemeBytes })).ok).toBe(false);
    const mixed = [ann("a1"), ann("a2", { context: ctx({ package_version: "8" }) })];
    const mixedResult = await buildReviewExport({ annotations: mixed, pkg: null, getSchemeBytes });
    expect(mixedResult.ok).toBe(false);
    if (!mixedResult.ok) expect(mixedResult.errors.join(" ")).toMatch(/mapas ou versões diferentes/);
    const withLoc = ann("a3", { location_scheme: locationFromCell((await schemeFiles(schemeManifest())).scheme as never, "d".repeat(64), 0, 0, "") });
    const missing = await buildReviewExport({ annotations: [withLoc], pkg: null, getSchemeBytes });
    expect(missing.ok).toBe(false);
    if (!missing.ok) expect(missing.errors.join(" ")).toMatch(/não está mais guardado/);
    const badPhoto = ann("a4", { photos: [{ id: "f9", name: "f9.txt", type: "text/plain", size: 3, blob: new NodeBlob([new Uint8Array([1])]) as unknown as Blob }] });
    expect((await buildReviewExport({ annotations: [badPhoto], pkg: null, getSchemeBytes })).ok).toBe(false);
  });

  it("summary flags mixed selections and counts photos", () => {
    expect(exportSummary([ann("a1", { photos: [photo("f1"), photo("f2")] }), ann("a2")])).toMatchObject({ count: 2, photos: 2, mixed: false });
    expect(exportSummary([ann("a1"), ann("a2", { context: ctx({ package_id: "outro" }) })]).mixed).toBe(true);
  });
  it("uses generated paths despite unsafe external ids and keeps two versions by SHA", async () => {
    const m = schemeManifest(); const records = new Map<string, StoredSchemeBytes>();
    const notes: ReviewAnnotation[] = [];
    for (const version of ["v1", "v2"]) {
      const bytes = strToU8(JSON.stringify({ ...schemeJson(m), scheme_id: "../../same/id", scheme_version: version }));
      const sha = await sha256Hex(bytes);
      records.set(sha, { sha256: sha, scheme_id: "../../same/id", scheme_version: version, route_id: "grouped", package_id: m.package_id, package_version: m.package_version, bytes });
      notes.push(ann(version, { photos: [photo("../../unsafe")], context: ctx({ scheme: { scheme_id: "../../same/id", scheme_version: version, scheme_sha256: sha, path: "review/original.json" } }) }));
    }
    const result = await buildReviewExport({ annotations: notes, pkg: null, getSchemeBytes: async sha => records.get(sha) ?? null });
    if (!result.ok) throw new Error(result.errors.join(" "));
    const files = unzipSync(result.bytes);
    const review = JSON.parse(new TextDecoder().decode(files["review.json"]));
    expect(review.resources.schemes).toHaveLength(2);
    expect(new Set(review.resources.schemes.map((s: {path: string}) => s.path)).size).toBe(2);
    for (const path of Object.keys(files)) { expect(path.split("/")).not.toContain(".."); expect(path).not.toContain("unsafe"); }
    expect(Object.keys(files).filter(p => p.startsWith("photos/"))).toHaveLength(2);
  });

  it("does not export unknown nested context properties", async () => {
    const polluted = ctx();
    Object.assign(polluted, { token: "secret-context", user_id: "secret-owner" });
    Object.assign(polluted.instructions[0] ?? {}, { password: "secret-instruction" });
    polluted.section = { id: "s1", title: "Trecho" }; Object.assign(polluted.section, { token: "secret-section" });
    const result = await buildReviewExport({ annotations: [ann("a", {context: polluted})], pkg: null, getSchemeBytes: async () => null });
    if (!result.ok) throw new Error(result.errors.join(" "));
    const raw = new TextDecoder().decode(unzipSync(result.bytes)["review.json"]);
    expect(raw).not.toMatch(/secret-context|secret-owner|secret-instruction|secret-section/);
  });

  it("checks each supported binary signature", () => {
    const encode = (text: string) => new TextEncoder().encode(text);
    expect(photoSignatureMatches(new Uint8Array([255, 216, 255, 0]), "image/jpeg")).toBe(true);
    expect(photoSignatureMatches(encode("GIF89a"), "image/gif")).toBe(true);
    expect(photoSignatureMatches(encode("RIFF0000WEBPVP8L"), "image/webp")).toBe(true);
    expect(photoSignatureMatches(encode("RIFF0000WEBP????"), "image/webp")).toBe(false);
    expect(photoSignatureMatches(encode("GIF89a"), "image/png")).toBe(false);
  });

  it("rejects inconsistent photo signatures and unverified HEIC", async () => {
    for (const p of [photo("bad", [1, 2, 3]), { ...photo("heic"), type: "image/heic" }]) {
      const result = await buildReviewExport({ annotations: [ann("a", {photos: [p]})], pkg: null, getSchemeBytes: async () => null });
      expect(result.ok).toBe(false);
      if (!result.ok) expect(result.errors.join(" ")).toMatch(/bytes não correspondem|não suportado/);
    }
  });

  it("blocks different known sources, keeps per-note unknowns and never enriches from a different source", async () => {
    const pkg = { manifest: { ...schemeManifest(), audio: [{ id: "a1", sha256: "d".repeat(64), text_hash: "e".repeat(64) }] }, sourceSha256: "b".repeat(64) } as StoredPackage;
    const args = { pkg, getSchemeBytes: async () => null };
    expect((await buildReviewExport({ ...args, annotations: [ann("a"), ann("b", {context: ctx({source_sha256: "b".repeat(64)})})] })).ok).toBe(false);
    const result = await buildReviewExport({ ...args, annotations: [ann("a"), ann("old", {context: ctx({source_sha256: null})})] });
    if (!result.ok) throw new Error(result.errors.join(" "));
    const review = JSON.parse(new TextDecoder().decode(unzipSync(result.bytes)["review.json"]));
    expect(review.source_bundle.sha256).toBeNull();
    expect(review.resources.audio[0].sha256).toBeUndefined();
    const matched = await buildReviewExport({ ...args, annotations: [ann("matching", {context: ctx({source_sha256: pkg.sourceSha256 ?? null})})] });
    if (!matched.ok) throw new Error(matched.errors.join(" "));
    expect(JSON.parse(new TextDecoder().decode(unzipSync(matched.bytes)["review.json"])).resources.audio[0].sha256).toBe("d".repeat(64));
    const captured = ctx(); captured.instructions[0] = { id: "i1", text: "Original", audio_id: "a1", audio_sha256: "f".repeat(64) };
    const out = await buildReviewExport({ ...args, annotations: [ann("a", {context: captured})] });
    if (!out.ok) throw new Error(out.errors.join(" "));
    expect(JSON.parse(new TextDecoder().decode(unzipSync(out.bytes)["review.json"])).resources.audio[0].sha256).toBe("f".repeat(64));
  });

});

describe("export preserves omitted alert_surface and null ramp", () => {
  it("scheme bytes in the ZIP are the original ones, without an injected alert_surface", async () => {
    const m = schemeManifest();
    const s = schemeJson(m) as { segments: Record<string, unknown>[] };
    s.segments = s.segments.map(g => { const c: Record<string, unknown> = { ...g, ramp: null, slope_direction: null }; delete c["alert_surface"]; return c; });
    const bytes = strToU8(JSON.stringify(s));
    const sha = await sha256Hex(bytes);
    const stored: StoredSchemeBytes = { sha256: sha, scheme_id: "grouped-review", scheme_version: "proposal-1", route_id: "grouped", package_id: m.package_id, package_version: m.package_version, bytes };
    const loc = locationFromCell(s as never, sha, 2, 3, "");
    const result = await buildReviewExport({ annotations: [ann("a1", { location_scheme: loc })], pkg: null, getSchemeBytes: async x => (x === sha ? stored : null), now: new Date("2026-11-06T12:00:00Z"), reviewId: "11111111-2222-3333-4444-555555555555" });
    expect(result.ok).toBe(true);
    if (!result.ok) return;
    const files = unzipSync(result.bytes);
    const match = Object.entries(files).find(([, b]) => b.length === bytes.length && new TextDecoder().decode(b) === new TextDecoder().decode(bytes));
    expect(match).toBeTruthy();
    expect(new TextDecoder().decode(files["review.json"]!)).not.toMatch(/alert_surface|alerta/i);
  });
});

