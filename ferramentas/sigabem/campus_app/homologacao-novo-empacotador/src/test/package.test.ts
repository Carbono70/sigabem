import { describe, expect, it } from "vitest";
import { zipSync, strToU8 } from "fflate";
import { createMemoryStore, importPackage, ImportError, parsePackageFile, sha256Hex } from "@/lib/package/importer";
import { isSafeEntryPath } from "@/lib/package/schema";
import type { Manifest } from "@/lib/package/schema";
import { conditionLabel, distanceLabel, confirmAt, confirmNext, consultNext, consultPrev, pause, physicalBack, resume, startSession, startability, getRouteSteps } from "@/lib/navigation";

// Fictitious test fixtures only.
const wav = () => {
  const b = new Uint8Array(44);
  b.set(strToU8("RIFF"), 0);
  b.set(strToU8("WAVEfmt "), 8);
  return b;
};

function manifest(over: Partial<Manifest> = {}, sha = "0".repeat(64)): Manifest {
  return {
    format: "campus-accessible-navigation", schema_version: 1, package_id: "test-pkg", package_version: "1",
    campus_id: "test", source_revision: "r1", generated_at: "2026-01-01T00:00:00Z", publication_status: "lab",
    pois: [{ id: "A", name: "Teste A" }, { id: "B", name: "Teste B" }, { id: "C", name: "Teste C", active: false }],
    sections: [{ id: "s1", title: "T1", instruction_ids: ["i1", "i2"] }],
    instructions: [
      { id: "i1", text: "Passo um", confirmable: true, audio_id: "a1" },
      { id: "i2", text: "Passo dois", confirmable: true },
    ],
    audio: [{ id: "a1", path: "audio/a1.wav", text_hash: "b".repeat(64), sha256: sha }],
    segments: [{ id: "g1" }],
    routes: [
      { id: "r-ok", origin: "A", destination: "B", title: "Aprovado", status: "approved", eligible: true, distance_m: null,
        distance_method: null, estimated_time_minutes: null, recommendation_reason: null, overview: "x", conditions: [],
        section_ids: ["s1"], instruction_ids: ["i1", "i2"], segment_ids: ["g1"] },
      { id: "r-draft", origin: "A", destination: "B", title: "Rascunho", status: "draft", eligible: true, distance_m: 10,
        distance_method: "estimated", estimated_time_minutes: null, recommendation_reason: null, overview: "x", conditions: [],
        section_ids: [], instruction_ids: ["i1"], segment_ids: [] },
    ],
    ...over,
  } as Manifest;
}

const asJson = (m: unknown) => strToU8(JSON.stringify(m));
async function goodZip(version = "1") {
  const w = wav();
  const m = manifest({ package_version: version }, await sha256Hex(w));
  return zipSync({ "manifest.json": asJson(m), "audio/a1.wav": w });
}

describe("import", () => {
  it("valid ZIP imports with verified audio", async () => {
    const p = await parsePackageFile("p.zip", await goodZip());
    expect(p.audioVerifiedCount).toBe(1);
    expect(p.audio["a1"]!.type).toBe("audio/wav");
  });

  it("invalid import preserves the previous package", async () => {
    const store = createMemoryStore();
    await importPackage(store, "p.zip", await goodZip("1"), { navigationActive: false });
    await expect(importPackage(store, "bad.json", strToU8("{nope"), { navigationActive: false })).rejects.toBeInstanceOf(ImportError);
    await expect(importPackage(store, "bad.json", asJson({ ...manifest(), schema_version: 2 }), { navigationActive: false })).rejects.toThrow();
    expect((await store.getActive())?.manifest.package_version).toBe("1");
  });

  it("rejects failing checksum and keeps previous", async () => {
    const store = createMemoryStore();
    await importPackage(store, "p.zip", await goodZip("1"), { navigationActive: false });
    const bad = zipSync({ "manifest.json": asJson(manifest({ package_version: "2" }, "a".repeat(64))), "audio/a1.wav": wav() });
    await expect(importPackage(store, "b.zip", bad, { navigationActive: false })).rejects.toThrow(/SHA-256/);
    expect((await store.getActive())?.manifest.package_version).toBe("1");
  });

  it("rejects dangerous paths", async () => {
    for (const p of ["../x", "/etc/x", "a/../b", "C:/x", "a\\b", "./a"]) expect(isSafeEntryPath(p)).toBe(false);
    const evil = zipSync({ "manifest.json": asJson(manifest()), "../evil.wav": wav() });
    await expect(parsePackageFile("e.zip", evil)).rejects.toThrow(/perigoso/);
    const badAudio = manifest();
    badAudio.audio[0]!.path = "audio/../../x.wav";
    await expect(parsePackageFile("m.json", asJson(badAudio))).rejects.toThrow(/inseguro/);
  });

  it("rejects broken references and duplicate ids", async () => {
    const m = manifest();
    m.routes[0]!.instruction_ids = ["missing"];
    m.pois.push({ id: "A", name: "dup" });
    await expect(parsePackageFile("m.json", asJson(m))).rejects.toThrow(/inexistente|duplicado/);
  });

  it("JSON without audio stays usable by text", async () => {
    const p = await parsePackageFile("m.json", asJson(manifest()));
    expect(p.audioVerifiedCount).toBe(0);
    expect(Object.keys(p.audio)).toHaveLength(0);
  });

  it("blocks replacement during an active route", async () => {
    const store = createMemoryStore();
    await expect(importPackage(store, "p.zip", await goodZip(), { navigationActive: true })).rejects.toThrow(/andamento/);
    expect(await store.getActive()).toBeNull();
  });
});

describe("navigation", () => {
  const m = manifest();
  it("draft route cannot start", () => {
    expect(startability(m, m.routes[1]!).ok).toBe(false);
    expect(() => startSession(m, "r-draft")).toThrow();
  });
  it("approved but not eligible cannot start", () => {
    const m2 = manifest();
    m2.routes[0]!.eligible = false;
    expect(() => startSession(m2, "r-ok")).toThrow();
  });
  it("consulting does not confirm position", () => {
    let s = startSession(m, "r-ok");
    s = consultNext(s, 2);
    expect(s.consultIndex).toBe(1);
    expect(s.confirmedIndex).toBe(-1);
    s = consultPrev(s, 2);
    expect(s.confirmedIndex).toBe(-1);
    s = confirmNext(s, getRouteSteps(m, m.routes[0]!));
    expect(s.confirmedIndex).toBe(0);
    s = physicalBack(s, getRouteSteps(m, m.routes[0]!));
    expect(s.confirmedIndex).toBe(-1);
  });
  it("resume is pinned to the package version", () => {
    const s = pause(startSession(m, "r-ok"));
    expect(resume(s, manifest({ package_version: "2" })).ok).toBe(false);
    expect(resume(s, m).ok).toBe(true);
  });
});

describe("contract compatibility (synthetic fixtures)", () => {
  const draftOnly = () => manifest({
    source_revision: 7 as unknown as string, sections: [], instructions: [], audio: [], segments: [],
    pois: [{ id: "A", name: "Sint A", active: null, destination: null }, { id: "B", name: "Sint B", active: true, destination: null }, { id: "C", name: "Sint C" }] as Manifest["pois"],
    routes: [{ id: "d1", origin: "A", destination: "B", title: "Sint", status: "draft", eligible: false, distance_m: 12.5,
      distance_method: "estimated_polyline_between_linked_entrances", estimated_time_minutes: null, recommendation_reason: null,
      overview: "", conditions: [{ code: "entrance_graph_links", status: "documented" }], section_ids: [], instruction_ids: [], segment_ids: [] }],
  });

  it("accepts integer source_revision, drafts, empty sections/instructions and null POI flags", async () => {
    const p = await parsePackageFile("s.json", asJson(draftOnly()));
    expect(p.manifest.source_revision).toBe(7);
    expect(p.manifest.pois[0]!.active).toBeNull();
    expect(startability(p.manifest, p.manifest.routes[0]!).ok).toBe(false);
  });

  it("rejects negative or fractional source_revision and empty string", async () => {
    for (const v of [-1, 1.5, ""]) await expect(parsePackageFile("s.json", asJson({ ...draftOnly(), source_revision: v }))).rejects.toThrow(/source_revision/);
    await expect(parsePackageFile("s.json", asJson({ ...draftOnly(), source_revision: "rev-a" }))).resolves.toBeTruthy();
  });

  it("verifies text_hash against exact UTF-8 text", async () => {
    const text = "Siga à direita.";
    const good = manifest();
    good.audio[0]!.text = text;
    good.audio[0]!.text_hash = await sha256Hex(new TextEncoder().encode(text));
    await expect(parsePackageFile("m.json", asJson(good))).resolves.toBeTruthy();
    const bad = structuredClone(good);
    bad.audio[0]!.text = text + " ";
    await expect(parsePackageFile("m.json", asJson(bad))).rejects.toThrow(/text_hash/);
  });

  it("translates conditions and estimated distance methods", () => {
    expect(conditionLabel("entrance_graph_links", "documented")).toBe("Vínculos das entradas com a rede: Documentado");
    expect(conditionLabel("bidirectional_assumed_for_analysis", "unknown")).toBe("Sentidos de circulação a confirmar: Não informado");
    expect(conditionLabel("field_references_unverified", "unknown")).toBe("Referências de orientação a confirmar: Não informado");
    expect(conditionLabel("physical_accessibility", "registered_not_accessible")).toBe("Acessibilidade física: há segmento cadastrado como não acessível");
    const r = draftOnly().routes[0]!;
    expect(distanceLabel(r)).toBe("aproximadamente 15 metros");
    expect(distanceLabel({ ...r, distance_method: "estimated_polyline_excludes_unverified_entrance_gaps" })).toBe("aproximadamente 15 metros");
  });

  it("physical confirmation refuses confirmable:false instructions", () => {
    const m = manifest();
    m.instructions[0]!.confirmable = false;
    const steps = getRouteSteps(m, m.routes[0]!);
    let s = startSession(m, "r-ok");
    expect(confirmAt(s, steps, 0)).toEqual(s);
    s = confirmNext(s, steps);
    expect(s.confirmedIndex).toBe(1); // skips the non-location step
    m.instructions[1]!.confirmable = false;
    const s2 = startSession(m, "r-ok");
    expect(confirmNext(s2, getRouteSteps(m, m.routes[0]!)).confirmedIndex).toBe(-1);
  });
});


