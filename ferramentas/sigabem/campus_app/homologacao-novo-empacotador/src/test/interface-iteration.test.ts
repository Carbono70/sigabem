import { describe, expect, it } from "vitest";
import { validateManifest } from "../lib/package/schema";
import { arrive, confirmNext, confirmSectionEnd, consultNext, consultPrev, farewellText, finalizeSession, getRouteGroups, getRouteSteps, poiName, resume, startSession } from "../lib/navigation";
import { syntheticInterfaceTestManifest } from "./navigation-fixture";

function fixture() {
  const m = syntheticInterfaceTestManifest();
  m.audio = [{ id: "a1", path: "audio/test.wav", sha256: "0".repeat(64), text_hash: "0".repeat(64) }];
  const r = m.routes.find((x) => x.id === "rehearsal");
  const section = m.sections.find((x) => x.id === "ts1");
  const poi = m.pois.find((x) => x.id === "A");
  if (!r || !section || !poi) throw new Error("Missing fixture");
  return { m, r, section, poi };
}

describe("optional local narration contract", () => {
  it("preserves section text/audio, farewell and POI description with extra fields", () => {
    const { m, r, section, poi } = fixture();
    section.text = "Texto sintético curto."; section.audio_id = "a1";
    r.farewell_text = "Despedida sintética."; r.farewell_audio_id = "a1";
    poi.description = "Descrição sintética."; section["extra"] = { preserved: true };
    const result = validateManifest(m);
    expect(result.ok).toBe(true);
    if (!result.ok) throw new Error(result.errors.join(" "));
    expect(result.manifest).toBe(m);
    expect(getRouteGroups(m, r)[0]).toMatchObject({ text: "Texto sintético curto.", audio_id: "a1" });
    expect(poiName(m, "A")).toBe("Sintético A");
  });
  it("accepts old packages without any new optional fields", () => {
    expect(validateManifest(fixture().m).ok).toBe(true);
  });
  it("accepts and preserves null POI descriptions as unknown without inventing text", () => {
    const { m, poi } = fixture();
    poi.description = null;
    const result = validateManifest(m);
    expect(result.ok).toBe(true);
    if (!result.ok) throw new Error(result.errors.join(" "));
    expect(result.manifest.pois.find((p) => p.id === "A")?.description).toBeNull();
  });
  it.each(["section", "farewell"])("rejects missing %s audio reference", (kind) => {
    const { m, r, section } = fixture();
    if (kind === "section") section.audio_id = "missing"; else r.farewell_audio_id = "missing";
    expect(validateManifest(m).ok).toBe(false);
  });
  it.each(["section", "farewell", "description"])("rejects non-string %s text", (kind) => {
    const { m, r, section, poi } = fixture();
    if (kind === "section") Object.assign(section, { text: 3 });
    else if (kind === "farewell") Object.assign(r, { farewell_text: null });
    else Object.assign(poi, { description: false });
    expect(validateManifest(m).ok).toBe(false);
  });
});

describe("initial mode and explicit checkpoints", () => {
  it.each(["trecho", "detalhado", "completo"] as const)("starts and resumes the chosen %s mode without changing guards", (mode) => {
    const { m } = fixture();
    const s = startSession(m, "rehearsal", null, "interface_test", mode);
    expect(s.mode).toBe(mode);
    expect(resume(JSON.parse(JSON.stringify(s)), m)).toEqual({ ok: true, session: s });
    expect(startSession(m, "rehearsal", s, "interface_test", "completo")).toBe(s);
    expect(() => startSession(m, "rehearsal", null, "guidance", mode)).toThrow();
  });
  it("falls back to detailed without usable sections", () => {
    const { m, r } = fixture(); r.section_ids = [];
    expect(startSession(m, r.id, null, "interface_test", "trecho").mode).toBe("detalhado");
  });
  it("section confirmation advances consultation only on explicit action and never finalizes", () => {
    const { m, r } = fixture(); const groups = getRouteGroups(m, r); const steps = getRouteSteps(m, r);
    let s = startSession(m, r.id, null, "interface_test", "trecho");
    expect(consultNext(s, 5, groups).confirmedIndex).toBe(-1);
    for (let i = 0; i < 5; i++) s = confirmSectionEnd(s, steps, groups);
    expect(s).toMatchObject({ confirmedIndex: 4, arrived: false });
    expect(finalizeSession(s)).toBe(s);
    expect(consultPrev(s, 5, groups).confirmedIndex).toBe(4);
    expect(arrive(s).finalized).toBeUndefined();
    expect(finalizeSession(arrive(s))).toMatchObject({ arrived: true, finalized: true, confirmedIndex: 4 });
  });
  it("detailed checkpoints confirm individual imported instructions", () => {
    const { m } = fixture(); const r = m.routes.find((x) => x.id === "grouped");
    if (!r) throw new Error("Missing route");
    const steps = getRouteSteps(m, r); const groups = getRouteGroups(m, r);
    const s = startSession(m, r.id, null, "guidance", "detalhado");
    expect(confirmNext(s, steps, groups).confirmedIndex).toBe(0);
    expect(confirmNext(confirmNext(s, steps, groups), steps, groups).confirmedIndex).toBe(1);
  });
  it("farewell uses imported text or exact approved fallback", () => {
    const { r } = fixture();
    expect(farewellText(r)).toBe("Obrigado por caminhar com o SigaBem. Siga Bem.");
    r.farewell_text = "Texto sintético de despedida.";
    expect(farewellText(r)).toBe(r.farewell_text);
  });
});

