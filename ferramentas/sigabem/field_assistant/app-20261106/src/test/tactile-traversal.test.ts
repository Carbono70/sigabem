// @vitest-environment node
import "fake-indexeddb/auto";
import { readFileSync } from "node:fs";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import * as db from "../lib/tactile/db";
import { parsePackage } from "../lib/tactile/contract";
import { createTraversal, readTraversal, updateTraversal } from "../lib/tactile/traversal-store";
import { TraversalController, type TraversalPersistence } from "../lib/tactile/traversal-controller";
import { intervals, navigationIssues, reviewIssues, screens, validatePlan, type TraversalPlan } from "../lib/tactile/traversal-model";
import { CONDITION_FIELDS } from "../lib/tactile/condition-validation";
import { evidencePatch } from "../lib/tactile/evidence-patch3";
const plan = (captureMode: "express" | "full" = "express", count = 2): TraversalPlan => ({ version: 1, captureMode, traversalMode: count === 1 ? "single" : "sequence", segments: Array.from({ length: count }, (_, i) => ({ id: `segment-${i}`, label: `Segmento ${i + 1}`, revision: 1, direction: i % 2 ? "B-A" : "A-B" })) });
beforeEach(async () => { await db.closeDb(); await new Promise<void>(resolve => { const r = indexedDB.deleteDatabase(db.DB_NAME); r.onsuccess = () => resolve(); }); });
afterEach(async () => { vi.restoreAllMocks(); await db.closeDb(); });
async function fixture(captureMode: "express" | "full" = "express", count = 2, persistence?: TraversalPersistence) {
  const parsed = await parsePackage(new Uint8Array(readFileSync("tests/fixtures/tactile/missions-profile-2.zip")));
  await db.importParsed(parsed); const snapshot = (await db.all<db.Snapshot>("snapshots"))[0];
  const segment = snapshot?.mission.segments[0]; if (!snapshot || !segment) throw Error("fixture");
  const work = await db.start(snapshot, segment.id);
  const draft = await createTraversal(work.id, plan(captureMode, count));
  let media_id = "", time = 0, active = false;
  const stop = vi.fn(async () => { active = false; await db.finishMedia(media_id); });
  const controller = new TraversalController(draft, { observe: () => active ? { media_id, media_t_ms: time, observed_at: "2026-11-07T22:30:00Z" } : null, stop }, () => {}, persistence);
  async function start() {
    media_id = crypto.randomUUID(); time = 0; active = true;
    await db.createMedia(work.id, { id: media_id, kind: "video", file: `media/${media_id}.webm`, endpoint: null, purpose: "video", origin: "app", legibility: "unconfirmed", media_sync: "monotonic" });
    await db.appendChunk(media_id, 0, new Blob(["synthetic-original-video"]));
    await controller.begin();
  }
  async function accept() { await db.confirmMedia(media_id); const take = controller.draft.takes.at(-1); if (!take) throw Error("take"); await controller.accept(take.id); }
  return { controller, start, accept, stop, work, snapshot, tick: (n: number) => { time = n; } };
}
it("validates both axes, 2..100 unique oriented segments and express three-screen navigation", () => {
  validatePlan(plan("express", 2)); validatePlan(plan("full", 100));
  expect(screens(plan()).map(s => s.kind)).toEqual(["locate", "film", "review"]);
  expect(screens(plan("full", 2)).map(s => s.kind)).toEqual(["locate", "film", "start", "end", "conditions", "start", "end", "conditions", "review"]);
  for (const count of [0, 1, 101]) expect(() => validatePlan({ ...plan("express", count), traversalMode: "sequence" })).toThrow();
  const duplicate = plan(); duplicate.segments[1] = { ...duplicate.segments[0], id: "segment-0", label: "Duplicate", revision: 1, direction: "A-B" }; expect(() => validatePlan(duplicate)).toThrow("únicos");
});
it("optimistic conditions and dimension survive delayed IDB, failure, more edits and explicit retry", async () => {
  let release:()=>void=()=>{}, delay=false,fail=false;
  const wait=new Promise<void>(r=>release=r);
  const f=await fixture('full',2,{read:readTraversal,update:async(...args)=>{if(delay){delay=false;await wait;}if(fail){fail=false;throw Error('delayed DB failure');}return updateTraversal(...args);}});
  const before=f.controller.evidence('segment-0');delay=true;fail=true;
  const first=f.controller.patchEvidence('segment-0',evidencePatch(before,{answers:{wetness:'wet'}}));
  const second=f.controller.patchEvidence('segment-0',evidencePatch(before,{answers:{condition:'regular'}}));
  const dimension=f.controller.patchEvidence('segment-0',evidencePatch(before,{dimensionText:'25,5'}));
  const settled=Promise.allSettled([first,second,dimension]);
  expect(f.controller.evidence('segment-0')).toMatchObject({answers:{wetness:'wet',condition:'regular'},dimensionText:'25,5'});
  release();expect((await settled).every(r=>r.status==='rejected')).toBe(true);
  await expect(f.controller.patchEvidence('segment-0',evidencePatch(f.controller.evidence('segment-0'),{answers:{...f.controller.evidence('segment-0').answers,joints:'unknown'}}))).rejects.toThrow('retidas');
  expect(f.controller.saveFailed).toBe(true);await f.controller.retry();
  const stored=await readTraversal(f.work.id);
  expect(stored?.evidence['segment-0']).toMatchObject({answers:{wetness:'wet',condition:'regular',joints:'unknown'},dimensionText:'25,5'});
  expect(stored?.evidence['segment-1']).toBeUndefined();expect(f.controller.saveFailed).toBe(false);
});
it("occurrence is observed before await and fenced against same-ms transition and passage races", async () => {
  const f=await fixture();await f.controller.confirmLocation();await f.start();
  f.tick(2000);const mark=f.controller.markOccurrence();
  await f.controller.pass();await mark;
  expect(f.controller.draft.takes[0]?.position).toBe(0);
  await expect(f.controller.pass()).rejects.toThrow('após a ocorrência');
  expect(f.controller.evidence('segment-0').occurrences?.[0]?.seconds).toBe(2);
  f.tick(2001);const passage=f.controller.pass();await expect(f.controller.markOccurrence()).rejects.toThrow('passagem');await passage;
  f.tick(2100);await f.controller.markOccurrence();
  expect(f.controller.evidence('segment-1').occurrences?.[0]?.seconds).toBe(2.1);
});
it("express requires location and a saved accepted full video, not photos/conditions; local readiness leaves Work and snapshot literal", async () => {
  const f = await fixture(); const before = await db.get("executions", f.work.id), snapshot = await db.get("snapshots", f.snapshot.key);
  await expect(f.controller.navigate({ kind: "review" })).rejects.toThrow("localização");
  await f.controller.confirmLocation(); await f.controller.navigate({ kind: "film" }); await f.start();
  f.tick(1200); await f.controller.pass(); f.tick(2300); await f.controller.pass();
  expect(f.stop).toHaveBeenCalledOnce();
  await expect(f.controller.ready()).rejects.toThrow("aceite"); await f.accept();
  expect(reviewIssues(f.controller.draft)).toEqual([]);
  await f.controller.navigate({ kind: "review" }); await f.controller.ready();
  const persisted = await readTraversal(f.work.id);
  expect(persisted?.state).toBe("ready"); expect(persisted?.evidence).toEqual({});
  const first = f.controller.draft.takes[0]; if (!first) throw Error("take");
  expect(intervals(first)).toEqual([{ position: 0, media_id: first.media_id, start_ms: 0, end_ms: 1200 }, { position: 1, media_id: first.media_id, start_ms: 1200, end_ms: 2300 }]);
  expect(await db.get("snapshots", f.snapshot.key)).toEqual(snapshot);
  const after = await db.get<db.Work>("executions", f.work.id); expect(after?.state).toBe("draft"); expect(after?.execution.answers).toEqual((before as db.Work).execution.answers);
  await expect(db.finalize(f.work.id)).rejects.toThrow(); // Existing full gates were not weakened.
});
it("delayed transaction and double gesture advance once only after commit with the original observed instant", async () => {
  let release: () => void = () => {}; const wait = new Promise<void>(r => { release = r; }); let delay = false;
  const update: typeof updateTraversal = async (...args) => { if (delay) { delay = false; await wait; } return updateTraversal(...args); };
  const f = await fixture("express", 2, { update, read: readTraversal }); await f.controller.confirmLocation(); await f.start();
  delay = true; f.tick(1250); const pass = f.controller.pass(), duplicate = f.controller.pass();
  f.tick(9000); expect(f.controller.draft.takes[0]?.position).toBe(0); release(); await Promise.all([pass, duplicate]);
  const take = (await readTraversal(f.work.id))?.takes[0]; expect(take?.position).toBe(1); expect(take?.events.map(e => e.media_t_ms)).toEqual([0, 1250]);
});
it("rollback retains pending instant for explicit retry, blocks finalize and persists the same event identity", async () => {
  const f = await fixture(); await f.controller.confirmLocation(); await f.start();
  const original = IDBObjectStore.prototype.put; let puts = 0;
  const fault = vi.spyOn(IDBObjectStore.prototype, "put").mockImplementation(function(this: IDBObjectStore, row, key) {
    if (this.name === "traversal_drafts" && ++puts === 2) { this.transaction.abort(); throw Error("synthetic ledger rollback"); }
    return original.call(this, row, key);
  });
  f.tick(777); await expect(f.controller.pass()).rejects.toThrow("rollback"); fault.mockRestore();
  const pending = (await readTraversal(f.work.id))?.takes[0]?.pending;
  expect(pending?.media_t_ms).toBe(777); expect(f.controller.draft.takes[0]?.position).toBe(0);
  await expect(f.controller.ready()).rejects.toThrow(); f.tick(9999); await f.controller.retry();
  expect(f.controller.draft.takes[0]?.events.at(-1)).toEqual(pending); expect(f.controller.draft.takes[0]?.pending).toBeUndefined();
});
it("STOP concurrent with an in-flight passage preserves that passage but interrupts the take; retake starts a fresh ledger", async () => {
  let release: () => void = () => {}; const wait = new Promise<void>(r => { release = r; }); let delay = false;
  const f = await fixture("express", 2, { read: readTraversal, update: async (...args) => { if (delay) { delay = false; await wait; } return updateTraversal(...args); } });
  await f.controller.confirmLocation(); await f.start(); const firstMedia = f.controller.draft.takes[0]?.media_id;
  delay = true; f.tick(400); const pass = f.controller.pass(); const stop = f.controller.stop();
  release(); await Promise.all([pass, stop]); expect(f.controller.draft.takes[0]?.state).toBe("interrupted");
  const original = structuredClone(f.controller.draft.takes[0]); await f.start();
  expect(f.controller.draft.takes[0]).toEqual(original); expect(f.controller.draft.takes[1]?.events.map(e => e.media_t_ms)).toEqual([0]);
  expect(f.controller.draft.takes[1]?.position).toBe(0); expect(f.controller.draft.takes[1]?.media_id).not.toBe(firstMedia);
});
it("reload interrupts recording, retains transitions, never resurrects clock, and requires a new complete take", async () => {
  const f = await fixture(); await f.controller.confirmLocation(); await f.start(); f.tick(500); await f.controller.pass();
  await db.closeDb(); const row = await readTraversal(f.work.id); if (!row) throw Error("row");
  const restored = new TraversalController(row, { observe: () => null, stop: async () => {} }); await restored.resume();
  expect(restored.draft.takes[0]?.state).toBe("interrupted"); expect(restored.draft.takes[0]?.events.at(-1)?.media_t_ms).toBe(500);
  await expect(restored.pass()).rejects.toThrow(); await expect(restored.ready()).rejects.toThrow();
  expect(await db.mediaBlob(row.takes[0]?.media_id ?? "").then(b => b.text())).toBe("synthetic-original-video");
});
it("full sequence requires every segment's photos and explicit conditions after continuous film, with backward correction free", async () => {
  const f = await fixture("full"); await f.controller.confirmLocation(); await f.start(); f.tick(100); await f.controller.pass(); f.tick(200); await f.controller.pass(); await f.accept();
  expect(reviewIssues(f.controller.draft).some(i => i.startsWith("Segmento 2:"))).toBe(true);
  expect(navigationIssues(f.controller.draft, { kind: "start", segment: 0 })).toEqual([]);
  await f.controller.navigate({ kind: "start", segment: 0 }); await expect(f.controller.navigate({ kind: "review" })).rejects.toThrow();
  await f.controller.navigate({ kind: "locate" });
  for (const s of f.controller.draft.plan.segments) {
    const photo = crypto.randomUUID(); await db.createMedia(f.work.id, { id: photo, kind: "detail_photo", file: `media/${photo}.png`, endpoint: null, purpose: "context", origin: "app", legibility: "unconfirmed", media_sync: "unknown" });
    await db.appendChunk(photo, 0, new Blob(["synthetic-photo"])); await db.finishMedia(photo); await db.confirmMedia(photo);
    await f.controller.saveEvidence(s.id, { startBlock: "directional", endBlock: "directional", startContext: photo, endContext: photo, answers: Object.fromEntries(Object.keys(CONDITION_FIELDS).map(k => [k, "unknown"])) });
  }
  expect(reviewIssues(f.controller.draft)).toEqual([]); await f.controller.ready();
});
it("stale revisions and deletion fence ledger writes without recreating data", async () => {
  const f = await fixture(); const stale = f.controller.draft.revision; await f.controller.confirmLocation();
  await expect(updateTraversal(f.work.id, stale, r => r)).rejects.toThrow("Outra aba");
  await db.deleteExecution(f.work.id); expect(await readTraversal(f.work.id)).toBeUndefined();
  await expect(f.controller.confirmLocation()).rejects.toThrow("excluída");
  expect(await readTraversal(f.work.id)).toBeUndefined();
});
it("local finalization cannot bypass validation through the persistence API", async () => {
  const f = await fixture();
  await expect(updateTraversal(f.work.id, 0, row => ({ ...row, state: "ready" }))).rejects.toThrow("localização");
  expect((await readTraversal(f.work.id))?.state).toBe("draft");
});
it("failed form autosave retains the edit for retry without changing confirmed screen", async () => {
  let fail = false;
  const f = await fixture("full", 2, { read: readTraversal, update: async (...args) => { if (fail) { fail = false; throw Error("synthetic autosave"); } return updateTraversal(...args); } });
  fail = true; await expect(f.controller.saveEvidence("segment-0", { answers: { condition: "unknown" } })).rejects.toThrow("autosave");
  expect(f.controller.draft.evidence).toEqual({}); expect(f.controller.saveFailed).toBe(true);
  await f.controller.retry(); expect((await readTraversal(f.work.id))?.evidence["segment-0"]?.answers).toEqual({ condition: "unknown" });
  expect(f.controller.saveFailed).toBe(false); expect(f.controller.draft.screen).toEqual({ kind: "locate" });
});
it("retakes cannot erase or rewrite previous ledger events", async () => {
  const f = await fixture(); await f.controller.confirmLocation(); await f.start(); f.tick(500); await f.controller.pass(); await f.controller.stop();
  const row = f.controller.draft;
  await expect(updateTraversal(row.id, row.revision, r => ({ ...r, takes: [] }))).rejects.toThrow("preservadas");
  await expect(updateTraversal(row.id, row.revision, r => ({ ...r, takes: r.takes.map(t => ({ ...t, events: [] })) }))).rejects.toThrow("imutáveis");
  expect((await readTraversal(row.id))?.takes).toEqual(row.takes);
});
it("last-segment STOP failure preserves its observed pending event without claiming completion", async () => {
  const f = await fixture("express", 1); await f.controller.confirmLocation(); await f.start();
  f.stop.mockImplementationOnce(async () => { throw Error("synthetic stop failure"); });
  f.tick(321); await expect(f.controller.pass()).rejects.toThrow("stop failure");
  const take = (await readTraversal(f.work.id))?.takes[0];
  expect(take?.state).toBe("interrupted"); expect(take?.pending).toMatchObject({ kind: "finish", media_t_ms: 321 });
  expect(take?.events).toHaveLength(1); await expect(f.controller.ready()).rejects.toThrow();
});
it("begin write failure retry never resurrects a recording that was already stopped", async () => {
  let fail = false;
  const f = await fixture("express", 2, { read: readTraversal, update: async (...args) => { if (fail) { fail = false; throw Error("begin DB failure"); } return updateTraversal(...args); } });
  await f.controller.confirmLocation(); fail = true;
  await expect(f.start()).rejects.toThrow("begin DB failure"); expect(f.stop).toHaveBeenCalledOnce();
  await f.controller.retry(); expect(f.controller.draft.takes[0]?.state).toBe("interrupted");
  expect(f.controller.draft.takes[0]?.accepted).toBe(false);
  await f.start(); expect(f.controller.draft.takes[1]?.state).toBe("recording");
});
it("instant and same-millisecond passages are rejected without fabricated timestamps", async () => {
  const f = await fixture(); await f.controller.confirmLocation(); await f.start();
  f.tick(0); await expect(f.controller.pass()).rejects.toThrow("relógio avançar");
  expect(f.controller.draft.takes[0]?.events).toHaveLength(1);
  f.tick(1.9); await f.controller.pass(); expect(f.controller.draft.takes[0]?.events.at(-1)?.media_t_ms).toBe(1);
  f.tick(1.99); await expect(f.controller.pass()).rejects.toThrow("relógio avançar"); expect(f.stop).not.toHaveBeenCalled();
});
