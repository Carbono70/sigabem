import { describe, expect, it, vi } from "vitest";
import { createLocalMutationGuard, currentStage, mapName, migrateSession, validPair } from "../lib/prototype";
import { DEFAULT_PREFS, parsePrefs, recordedAudioAllowed } from "../lib/prefs";
import { createMemoryStore, parsePackageFile } from "../lib/package/importer";
import { validateManifest } from "../lib/package/schema";
import { confirmNext, confirmSectionEnd, consultPrev, getRouteGroups, getRouteSteps, startSession, suggestedRoute } from "../lib/navigation";
import { syntheticInterfaceTestManifest, syntheticManifest } from "./navigation-fixture";


function textManifest() { const m = syntheticManifest(); m.instructions.forEach(i => { delete i.audio_id; }); return m; }

describe("compatible local preferences and session migration", () => {
  it("first use has no chosen audio but defaults to section detail", () => {
    expect(parsePrefs(null)).toEqual(DEFAULT_PREFS);
    expect(parsePrefs(null).audioChoiceMade).toBe(false);
    expect(parsePrefs(null).detailMode).toBe("trecho");
  });
  it("legacy reader preference skips first question and refuses recordings", () => {
    const p = parsePrefs('{"screenReaderMode":true,"fontScale":200,"highContrast":true}');
    expect(p).toMatchObject({ outputMode: "screen_reader", audioChoiceMade: true, fontScale: 200, highContrast: true });
    expect(recordedAudioAllowed(p)).toBe(false);
  });
  it("new choice and detailed default survive local serialization", () => {
    const p = { ...DEFAULT_PREFS, outputMode: "screen_reader" as const, audioChoiceMade: true, detailMode: "detalhado" as const };
    expect(parsePrefs(JSON.stringify(p))).toEqual(p);
    expect(parsePrefs(JSON.stringify(DEFAULT_PREFS)).audioChoiceMade).toBe(false);
  });
  it("old sessions preserve IDs/progress and gain compatible defaults", () => {
    expect(migrateSession('{"packageId":"old","packageVersion":"0.3","routeId":"r","consultIndex":3,"confirmedIndex":1,"paused":true,"arrived":false}')).toMatchObject({ packageId: "old", packageVersion: "0.3", routeId: "r", consultIndex: 3, confirmedIndex: 1, paused: true, arrived: false, mode: "detalhado", purpose: "guidance" });
    expect(migrateSession("broken")).toBeNull();
  });
  it("legacy completo/finalized and pinned rehearsal survive reload", () => {
    const s = { ...startSession(syntheticManifest(), "grouped", null, "guidance", "completo"), arrived: true, finalized: true };
    expect(migrateSession(JSON.stringify(s))).toEqual(s);
    const rehearsal = startSession(syntheticInterfaceTestManifest(), "rehearsal", null, "interface_test");
    expect(migrateSession(JSON.stringify(rehearsal))).toMatchObject(rehearsal);
  });
});

describe("map compatibility and explicit route choice", () => {
  it("old 0.3 package and null description stay valid without invented description", async () => {
    const m = textManifest(); m.package_version = "0.3"; m.pois.forEach(p => p.description = null);
    const parsed = await parsePackageFile("old.json", new TextEncoder().encode(JSON.stringify(m)));
    expect(parsed.manifest.package_version).toBe("0.3");
    expect(parsed.manifest.pois.every(p => p.description === null)).toBe(true);
  });
  it("map identification uses imported name/title then readable campus id", () => {
    const m = syntheticManifest(); m.campus_id = "campus_test-id";
    expect(mapName(m)).toBe("campus test id");
    m.title = "Imported title"; expect(mapName(m)).toBe("Imported title");
    m.map_name = "Imported name"; expect(mapName(m)).toBe("Imported name");
    Object.assign(m, { map_name: 7 }); expect(validateManifest(m).ok).toBe(false);
  });
  it("same place/inactive/forbidden destination cannot pass selection", () => {
    const m = syntheticManifest();
    expect(validPair(m, "A", "A")).toBe(false);
    expect(validPair(m, "C", "B")).toBe(false);
    expect(validPair(m, "A", "B")).toBe(true);
    const p = m.pois.find(p => p.id === "B"); if (!p) throw new Error("fixture");
    p.destination = false; expect(validPair(m, "A", "B")).toBe(false);
  });
  it("length recommendation ignores legacy reasons and still requires explicit allowed start", () => {
    const m = syntheticInterfaceTestManifest();
    expect(suggestedRoute(m.routes.filter(r => r.origin === "A" && r.destination === "B"))?.id).toBe("rehearsal");
    m.routes.forEach(r => r.recommendation_reason = null);
    expect(suggestedRoute(m.routes.filter(r => r.origin === "A" && r.destination === "B"))?.id).toBe("rehearsal");
    expect(() => startSession(m,"draft-only")).toThrow();
  });
});

describe("physical stage versus review", () => {
  it("section review leaves current physical stage and checkpoint unchanged", () => {
    const m = syntheticInterfaceTestManifest(); const r = m.routes.find(r => r.id === "rehearsal"); if (!r) throw new Error("fixture");
    const steps = getRouteSteps(m,r); const groups = getRouteGroups(m,r);
    const s = confirmSectionEnd(startSession(m,r.id,null,"interface_test"),steps,groups);
    const review = consultPrev(s,steps.length,groups);
    expect(review.consultIndex).toBe(0); expect(review.confirmedIndex).toBe(0); expect(currentStage(review,steps,groups)).toBe(1);
  });
  it("detailed stage follows confirmation and includes nonconfirmable narration", () => {
    const m = syntheticManifest(); const r = m.routes.find(r => r.id === "grouped"); if (!r) throw new Error("fixture");
    const steps = getRouteSteps(m,r); const groups = getRouteGroups(m,r);
    const s = confirmNext(confirmNext(startSession(m,r.id,null,"guidance","detalhado"),steps,groups),steps,groups);
    expect(currentStage(s,steps,groups)).toBe(2);
    expect(steps[2]?.confirmable).toBe(false);
    expect(currentStage(consultPrev(s,steps.length,groups),steps,groups)).toBe(2);
  });
});

describe("validated guarded ending and local map mutation", () => {
  it("validates before consent; cancel preserves active, previous and session", async () => {
    const guard = createLocalMutationGuard(); const store = createMemoryStore();
    const m = textManifest(); const old = await parsePackageFile("old.json",new TextEncoder().encode(JSON.stringify(m))); await store.commit(old);
    let active = true; const order: string[] = [];
    const result = await guard.run(async () => {order.push("validate"); return {...old,manifest:{...m,package_version:"new"}};}, () => active, async () => {order.push("consent"); return false;}, () => {active=false;}, p => store.commit(p));
    expect(result).toBeNull(); expect(order).toEqual(["validate","consent"]); expect(active).toBe(true); expect(await store.getActive()).toBe(old); expect(await store.getPrevious()).toBeNull();
  });
  it("explicit consent ends session then atomically swaps active to previous", async () => {
    const guard = createLocalMutationGuard(); const store = createMemoryStore(); const m = textManifest();
    const old = await parsePackageFile("old.json",new TextEncoder().encode(JSON.stringify(m))); await store.commit(old);
    const next = {...old,manifest:{...m,package_version:"next"}}; let active = true;
    await guard.run(async () => next, () => active, async () => true, () => {active=false;}, async p => {expect(active).toBe(false); await store.commit(p);});
    expect(await store.getActive()).toBe(next); expect(await store.getPrevious()).toBe(old);
  });
  it("invalid package never asks consent or ends the session", async () => {
    const confirm = vi.fn(); const end = vi.fn(); const commit = vi.fn(); const guard = createLocalMutationGuard();
    await expect(guard.run(async () => parsePackageFile("bad.json",new TextEncoder().encode("{}")),() => true,confirm,end,commit)).rejects.toThrow();
    expect(confirm).not.toHaveBeenCalled(); expect(end).not.toHaveBeenCalled(); expect(commit).not.toHaveBeenCalled(); expect(guard.isBusy()).toBe(false);
  });
  it("lock rejects racing mutations and remains held through consent", async () => {
    const guard = createLocalMutationGuard(); let consent: ((v:boolean) => void) | undefined;
    const pending = guard.run(async () => 1,() => true,() => new Promise<boolean>(resolve => {consent=resolve;}),() => {},async () => {});
    await Promise.resolve(); expect(guard.isBusy()).toBe(true);
    await expect(guard.run(async () => 2,() => false,async () => true,() => {},async () => {})).rejects.toThrow();
    if(!consent) throw new Error("missing consent"); consent(false); await pending; expect(guard.isBusy()).toBe(false);
  });
  it("failed commit restores the explicitly ended session", async () => {
    const guard = createLocalMutationGuard(); let active = true;
    await expect(guard.run(async () => 1, () => active, async () => true, () => { active = false; return () => { active = true; }; }, async () => { throw new Error("storage failure"); })).rejects.toThrow("storage failure");
    expect(active).toBe(true); expect(guard.isBusy()).toBe(false);
  });
});

