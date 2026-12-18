// @vitest-environment node
import "fake-indexeddb/auto";
import { readFileSync } from "node:fs";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import * as db from "../lib/tactile/db";
import { parsePackage, payloadForVersion, type Media } from "../lib/tactile/contract";
import { completeStage } from "../lib/tactile/flow";
import { prepare } from "../lib/tactile/export";
import { buildArchive } from "../lib/tactile/archive";
import { unzipSync, strFromU8 } from "fflate";
import { readResults } from "../lib/tactile/results";
beforeEach(async () => {
  await db.closeDb(); await new Promise<void>(resolve => { const r = indexedDB.deleteDatabase(db.DB_NAME); r.onsuccess = () => resolve(); });
  vi.stubGlobal("Worker", class {
    onmessage?: (e: { data: unknown }) => void; terminate() {}
    postMessage(v: { files: Parameters<typeof buildArchive>[0]; manifest: Parameters<typeof buildArchive>[1] }) { void buildArchive(v.files, v.manifest).then(data => this.onmessage?.({ data })); }
  });
});
afterEach(async () => { vi.restoreAllMocks(); vi.unstubAllGlobals(); await db.closeDb(); });
async function seed() {
  await db.importParsed(await parsePackage(new Uint8Array(readFileSync("tests/fixtures/tactile/missions-profile-2.zip"))));
  const s = (await db.all<db.Snapshot>("snapshots"))[0], seg = s?.mission.segments[0];
  if (!s || !seg) throw Error("fixture");
  let w = await db.start(s, seg.id);
  w.execution.answers = { start_alert: "absent", end_alert: "absent", context_confirmed: "yes", wetness: "unknown", condition: "unknown", cleanliness: "unknown", interruptions: "unknown", alert_colour: "unknown", directional_colour: "unknown", joints: "unknown", tile_size_source: "unknown" };
  for (const [id, endpoint, purpose] of [["a", "A", "context"], ["b", "B", "context"], ["clip", null, "video"]] as const) {
    const record: Media = { id, endpoint, purpose, kind: purpose === "video" ? "video" : endpoint === "A" ? "start_photo" : "end_photo", file: `media/${id}.webm`, origin: "file", media_sync: "unknown", legibility: "unconfirmed" };
    await db.createMedia(w.id, record); await db.appendChunk(id, 0, new Blob([id])); await db.finishMedia(id); await db.confirmMedia(id);
  }
  w.evidence_choices = { version: 1, selected: { video: "clip", "A:context": "a", "B:context": "b" } };
  await db.saveWork(w);
  return { w, s };
}
it("last screen access and forged full do not complete an interrupted draft", async () => {
  const { w } = await seed(); w.stage = 5; w.execution.coverage = "full";
  await db.saveWork(w); await expect(db.finalize(w.id)).rejects.toThrow("Conclua");
  const stored = await db.get<db.Work>("executions", w.id);
  expect(stored?.state).toBe("draft"); expect(stored?.execution.coverage).toBe("unknown");
  await expect(prepare(w.id)).rejects.toThrow("Finalize");
});
it("sets full only on successful finalization and exports it without local markers or changing hashes", async () => {
  let { w } = await seed(); for (let i = 0; i < 5; i++) w = completeStage(w, i);
  w.stage = 5; await db.saveWork(w);
  expect((await db.get<db.Work>("executions", w.id))?.execution.coverage).toBe("unknown");
  const originals = await db.all("media"); await db.finalize(w.id);
  expect((await db.get<db.Work>("executions", w.id))?.execution.coverage).toBe("full");
  const p = await prepare(w.id), files = unzipSync(new Uint8Array(await p.blob.arrayBuffer()));
  const result = JSON.parse(strFromU8(files["results.json"] ?? new Uint8Array())).executions[0];
  expect(result.coverage).toBe("full"); expect(result.complete_flow).toBeUndefined(); expect(await db.all("media")).toEqual(originals);
});
it.each(["partial", "unknown"] as const)("preserves unmarked and frozen/prepared historical %s literally", async coverage => {
  const { w } = await seed(); delete w.complete_flow; w.execution.coverage = coverage;
  await db.write("executions", w); await db.finalize(w.id);
  const frozen = await db.get<db.Work>("executions", w.id); if (!frozen) throw Error("fixture");
  expect(completeStage(frozen, 4)).toBe(frozen); await db.finalize(w.id);
  const p = await prepare(w.id); expect((await prepare(w.id)).hash).toBe(p.hash);
  const stored = await db.get<db.Work>("executions", w.id);
  expect(stored?.execution.coverage).toBe(coverage); expect(payloadForVersion(frozen.execution, 2).coverage).toBe(coverage);
});
it("fresh acceptance and valid dimensions remain mandatory even with all stages marked", async () => {
  let { w } = await seed(); for (let i = 0; i < 5; i++) w = completeStage(w, i);
  w.execution.answers = { ...w.execution.answers, tile_size_source: "measured", tile_size_cm: "2" };
  await db.saveWork(w); await expect(db.finalize(w.id)).rejects.toThrow("Dimensão");
  w.execution.answers["tile_size_cm"] = "25.5"; w.evidence_choices = { version: 1, selected: { video: null } };
  await db.saveWork(w); await expect(db.finalize(w.id)).rejects.toThrow("aceite");
  expect((await db.get<db.Work>("executions", w.id))?.state).toBe("draft");
});
it("failed finalization commit rolls back to draft unknown", async () => {
  let { w } = await seed(); for (let i = 0; i < 5; i++) w = completeStage(w, i); await db.saveWork(w);
  const put = IDBObjectStore.prototype.put;
  vi.spyOn(IDBObjectStore.prototype, "put").mockImplementation(function(this: IDBObjectStore, value, key) {
    if (this.name === "executions" && value.state === "finalized") { this.transaction.abort(); throw Error("synthetic failure"); }
    return key === undefined ? put.call(this, value) : put.call(this, value, key);
  });
  await expect(db.finalize(w.id)).rejects.toThrow();
  expect((await db.get<db.Work>("executions", w.id))?.execution.coverage).toBe("unknown");
  expect((await db.get<db.Work>("executions", w.id))?.state).toBe("draft");
});
it("failed stage save cannot finalize the older incomplete version", async () => {
  let { w } = await seed(); for (let i = 0; i < 5; i++) w = completeStage(w, i);
  const put = IDBObjectStore.prototype.put;
  const fault = vi.spyOn(IDBObjectStore.prototype, "put").mockImplementation(function(this: IDBObjectStore, value, key) {
    if (this.name === "executions") { this.transaction.abort(); throw Error("synthetic save failure"); }
    return key === undefined ? put.call(this, value) : put.call(this, value, key);
  });
  await expect(db.saveWork(w)).rejects.toThrow(); fault.mockRestore();
  await expect(db.finalize(w.id)).rejects.toThrow("Conclua");
  expect((await db.get<db.Work>("executions", w.id))?.execution.coverage).toBe("unknown");
});
it.each([
  { alert_colour: "misturados", directional_colour: "Azul especial" },
  { alert_colour: "vermelho", directional_colour: "misturados" },
])("persists and roundtrips distinct block colours through ZIP without changing generic history: %j", async colours => {
  let { w } = await seed(); for (let i = 0; i < 5; i++) w = completeStage(w, i);
  w.execution.answers = { ...w.execution.answers, colour: "Cor genérica literal", ...colours };
  await db.saveWork(w); await db.closeDb();
  const reloaded = await db.get<db.Work>("executions", w.id);
  expect(reloaded?.execution.answers).toMatchObject({ colour: "Cor genérica literal", ...colours });
  await db.finalize(w.id); const zip = await prepare(w.id);
  const imported = readResults(new Uint8Array(await zip.blob.arrayBuffer())).results.executions[0];
  expect(imported?.answers).toMatchObject({ colour: "Cor genérica literal", ...colours });
  expect((await prepare(w.id)).hash).toBe(zip.hash);
});
it("DB finalize rejects missing explicit conditions despite completed stages, reload preserves missing", async () => {
  let { w } = await seed(); for (let i=0;i<5;i++) w=completeStage(w,i);
  delete w.execution.answers["wetness"]; w.execution.answers["alert_colour"]="   ";
  await db.saveWork(w); await db.closeDb();
  await expect(db.finalize(w.id)).rejects.toThrow("Umidade");
  const old=await db.get<db.Work>("executions",w.id);
  expect(old?.execution.answers["wetness"]).toBeUndefined(); expect(old?.execution.coverage).toBe("unknown");
});
