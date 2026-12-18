import { describe, it, expect } from "vitest";
import {
  completeInterfaceTest, confirmSectionEnd, consultNext, consultPrev, getRouteGroups, getRouteSteps,
  interfaceTestability, pause, resume, startability, startSession, suggestedRoute, sortedAlternatives,
} from "../lib/navigation";
import { validateManifest } from "../lib/package/schema";
import { parsePrefs, recordedAudioAllowed } from "../lib/prefs";
import { syntheticInterfaceTestManifest } from "./navigation-fixture";

const route = (m: ReturnType<typeof syntheticInterfaceTestManifest>, id: string) => {
  const r = m.routes.find((x) => x.id === id);
  if (!r) throw new Error("missing fixture route");
  return r;
};

describe("draft and interface-test gates", () => {
  it("draft stays blocked for guidance even when marked interface_test", () => {
    const m = syntheticInterfaceTestManifest();
    expect(startability(m, route(m, "rehearsal")).ok).toBe(false);
    expect(() => startSession(m, "rehearsal")).toThrow();
  });
  it("starts a rehearsal only when both package and route flags match", () => {
    const m = syntheticInterfaceTestManifest();
    const s = startSession(m, "rehearsal", null, "interface_test");
    expect(s.purpose).toBe("interface_test");
    expect(s.mode).toBe("trecho");
    expect(route(m, "rehearsal").status).toBe("draft");
    expect(route(m, "rehearsal").eligible).toBe(false);
    expect(() => startSession(m, "draft-only", null, "interface_test")).toThrow();
    m.publication_status = "lab";
    expect(interfaceTestability(m, route(m, "rehearsal")).ok).toBe(false);
  });
  it("flag cannot bypass inactive POIs or active-session replacement", () => {
    const m = syntheticInterfaceTestManifest();
    expect(() => startSession(m, "rehearsal-inactive", null, "interface_test")).toThrow();
    const active = startSession(m, "rehearsal", null, "interface_test");
    expect(() => startSession(m, "grouped", active)).toThrow();
    expect(() => startSession(m, "rehearsal", active, "guidance")).toThrow();
    expect(startSession(m, "rehearsal", active, "interface_test")).toBe(active);
  });
  it("rejects a broken overview_audio_id and non-boolean interface_test", () => {
    const m = syntheticInterfaceTestManifest();
    route(m, "rehearsal").overview_audio_id = "missing";
    route(m, "draft-only").interface_test = "yes" as unknown as boolean;
    const v = validateManifest(m);
    expect(v.ok).toBe(false);
    if (!v.ok) {
      expect(v.errors.some((e) => e.includes("overview_audio_id"))).toBe(true);
      expect(v.errors.some((e) => e.includes("interface_test"))).toBe(true);
    }
  });
});

describe("rehearsal section checkpoints and completion", () => {
  const m = syntheticInterfaceTestManifest();
  const r = route(m, "rehearsal");
  const steps = getRouteSteps(m, r);
  const groups = getRouteGroups(m, r);
  it("confirms each section end, then shows the next section; previous never changes confirmed progress", () => {
    let s = startSession(m, "rehearsal", null, "interface_test");
    s = confirmSectionEnd(s, steps, groups);
    expect(s.confirmedIndex).toBe(0);
    expect(s.consultIndex).toBe(1);
    const back = consultPrev(s, steps.length, groups);
    expect(back.consultIndex).toBe(0);
    expect(back.confirmedIndex).toBe(0);
    expect(consultNext(consultNext(back, 5, groups), 5, groups).confirmedIndex).toBe(0);
  });
  it("final completion only after the last checkpoint; resume stays pinned", () => {
    let s = startSession(m, "rehearsal", null, "interface_test");
    expect(completeInterfaceTest(s, steps, groups).arrived).toBe(false);
    for (let i = 0; i < 4; i++) s = confirmSectionEnd(s, steps, groups);
    expect(completeInterfaceTest(s, steps, groups).arrived).toBe(false);
    const paused = pause(s);
    expect(resume(paused, { ...m, package_version: "8" }).ok).toBe(false);
    const res = resume(paused, m);
    expect(res.ok).toBe(true);
    s = confirmSectionEnd(s, steps, groups);
    expect(s.confirmedIndex).toBe(4);
    expect(completeInterfaceTest(s, steps, groups).arrived).toBe(true);
  });
});

describe("suggestion and reader preference", () => {
  it("suggests by informed length independently of a legacy recommendation_reason", () => {
    const m = syntheticInterfaceTestManifest();
    expect(suggestedRoute(sortedAlternatives(m, "A", "B"))?.id).toBe("rehearsal");
    m.routes.forEach((r) => { r.recommendation_reason = null; });
    expect(suggestedRoute(sortedAlternatives(m, "A", "B"))?.id).toBe("rehearsal");
    m.routes.forEach((r) => { r.distance_m = null; });
    expect(suggestedRoute(sortedAlternatives(m, "A", "B"))).toBeNull();
  });
  it("persists 'Meu leitor de tela' and then refuses recorded playback", () => {
    const p = parsePrefs(JSON.stringify({ fontScale: 150, highContrast: true, outputMode: "screen_reader" }));
    expect(p).toMatchObject({ fontScale: 150, highContrast: true, outputMode: "screen_reader", audioChoiceMade: true, detailMode: "trecho", routePreferencesCompleted: false });
    expect(recordedAudioAllowed(p)).toBe(false);
    expect(parsePrefs(JSON.stringify({ screenReaderMode: true })).outputMode).toBe("screen_reader");
    expect(recordedAudioAllowed(parsePrefs(null))).toBe(true);
  });
});

import { playableOverview } from "../lib/prefs";
describe("overview description playback", () => {
  const blob = new Blob(["x"]);
  const audio = { o1: blob };
  it("offers the imported overview only in app-audio mode", () => {
    expect(playableOverview(parsePrefs(null), { overview_audio_id: "o1" }, audio)).toBe(blob);
    expect(playableOverview(parsePrefs(JSON.stringify({ outputMode: "screen_reader" })), { overview_audio_id: "o1" }, audio)).toBeUndefined();
    expect(playableOverview(parsePrefs(null), { overview_audio_id: null }, audio)).toBeUndefined();
    expect(playableOverview(parsePrefs(null), { overview_audio_id: "missing" }, audio)).toBeUndefined();
  });
});


