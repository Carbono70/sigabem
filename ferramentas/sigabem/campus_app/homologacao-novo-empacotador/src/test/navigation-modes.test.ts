import { describe, it, expect } from "vitest";
import { arrive, confirmAt, confirmNext, consultNext, consultPrev, getRouteGroups, getRouteSteps, nextConfirmableIndex, physicalBack, resume, setReadingMode, startability, startSession } from "../lib/navigation";
import { syntheticManifest } from "./navigation-fixture";

describe("reading granularity and physical checkpoints", () => {
  const m = syntheticManifest();
  const route = m.routes.find((r) => r.id === "grouped");
  if (!route) throw new Error("Missing fixture route");
  const groups = getRouteGroups(m, route);
  const steps = getRouteSteps(m, route);
  it("por trecho consults an entire section and confirms only its last physical landmark", () => {
    let s = setReadingMode(startSession(m, route.id), "trecho", groups);
    expect(groups[0]?.indices).toEqual([0, 1, 2]);
    expect(nextConfirmableIndex(s, steps, groups)).toBe(1);
    expect(confirmAt(s, steps, 0, groups)).toEqual(s);
    expect(confirmAt(s, steps, 2, groups)).toEqual(s);
    s = consultNext(s, 5, groups);
    expect(s.consultIndex).toBe(3);
    expect(consultNext(s, 5, groups)).toEqual(s);
    expect(s.confirmedIndex).toBe(-1);
    expect(consultPrev(s, 5, groups).consultIndex).toBe(0);
    s = confirmNext(s, steps, groups);
    expect(s.confirmedIndex).toBe(1);
    s = confirmNext(s, steps, groups);
    expect(s.confirmedIndex).toBe(3);
    expect(physicalBack(s, steps, groups).confirmedIndex).toBe(1);
  });
  it("detalhado consults one instruction and confirms each physical landmark in order", () => {
    let s = startSession(m, route.id);
    expect(consultNext(s, 5, groups).consultIndex).toBe(1);
    expect(confirmAt(s, steps, 3, groups)).toEqual(s);
    s = confirmNext(s, steps, groups);
    expect(s.confirmedIndex).toBe(0);
    s = confirmNext(s, steps, groups);
    expect(s.confirmedIndex).toBe(1);
    expect(confirmNext(s, steps, groups).confirmedIndex).toBe(3);
  });
  it("completo has no intermediate confirmations and requires manual arrival", () => {
    const s = setReadingMode(startSession(m, route.id), "completo", groups);
    expect(nextConfirmableIndex(s, steps, groups)).toBe(-1);
    expect(confirmAt(s, steps, 0, groups)).toEqual(s);
    expect(confirmNext(s, steps, groups)).toEqual(s);
    expect(physicalBack(s, steps, groups)).toEqual(s);
    expect(consultNext(s, 5, groups)).toEqual(s);
    expect(s.arrived).toBe(false);
    expect(arrive(s)).toMatchObject({ arrived: true, confirmedIndex: -1 });
  });
  it("without sections only detalhado/completo are available; no synthetic groups", () => {
    const r = m.routes.find((r) => r.id === "no-sections");
    if (!r) throw new Error("Missing fixture route");
    expect(getRouteGroups(m, r)).toEqual([]);
    expect(setReadingMode(startSession(m, r.id), "trecho", []).mode).toBe("detalhado");
    expect(setReadingMode(startSession(m, r.id), "completo", []).mode).toBe("completo");
  });
  it("reading mode persists in serialized sessions and exact-version resume", () => {
    const s = setReadingMode(startSession(m, route.id), "completo", groups);
    const restored = JSON.parse(JSON.stringify(s));
    expect(resume(restored, m)).toEqual({ ok: true, session: s });
  });
});

describe("start protection", () => {
  it("refuses active:false origin", () => {
    expect(() => startSession(syntheticManifest(), "inactive-origin")).toThrow(/Origem/);
  });
  it("refuses active:false destination", () => {
    expect(() => startSession(syntheticManifest(), "inactive-destination")).toThrow(/Destino/);
  });
  it("refuses destination:false while accepting null as unknown", () => {
    const m = syntheticManifest();
    expect(startSession(m, "grouped").routeId).toBe("grouped");
    const destination = m.pois.find((p) => p.id === "B");
    if (!destination) throw new Error("Missing fixture POI");
    destination.destination = false;
    expect(() => startSession(m, "grouped")).toThrow(/como destino/);
    destination.destination = null;
    destination.active = null;
    const r = m.routes.find((r) => r.id === "grouped");
    if (!r) throw new Error("Missing fixture route");
    expect(startability(m, r).ok).toBe(true);
  });
  it("does not replace an active or paused session; continuing preserves progress", () => {
    const m = syntheticManifest();
    const s = { ...startSession(m, "grouped"), paused: true, consultIndex: 3 };
    expect(() => startSession(m, "never-visited.deep", s)).toThrow(/Encerre/);
    expect(startSession(m, "grouped", s)).toBe(s);
    expect(startSession(m, "never-visited.deep", null).routeId).toBe("never-visited.deep");
  });
  it("continuing cannot bypass newly disallowed POIs", () => {
    const m = syntheticManifest();
    const s = startSession(m, "grouped");
    const p = m.pois.find((p) => p.id === "A");
    if (!p) throw new Error("Missing fixture POI");
    p.active = false;
    expect(() => startSession(m, "grouped", s)).toThrow(/Origem/);
  });
});

