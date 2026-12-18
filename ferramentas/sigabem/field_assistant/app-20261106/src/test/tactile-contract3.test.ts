// @vitest-environment node
import "fake-indexeddb/auto";
import { readFileSync } from "node:fs";
import { beforeEach, afterEach, expect, it } from "vitest";
import { parsePackage, type Execution } from "../lib/tactile/contract";
import { validateMission3, validateResult3 } from "../lib/tactile/contract3";
import * as db from "../lib/tactile/db";
import { createTraversal, updateTraversal, readTraversal } from "../lib/tactile/traversal-store";
import { plan3, execution3, sensors3 } from "../lib/tactile/serialization3";
import { CONDITION_FIELDS } from "../lib/tactile/condition-validation";
import { buildArchive } from "../lib/tactile/archive";
import { readResults } from "../lib/tactile/results";
import { attach } from "../lib/tactile/capture";
import { vi } from "vitest";
import { SensorSession } from "../lib/tactile/sensors";
beforeEach(async () => { await db.closeDb(); await new Promise<void>(resolve => { const r = indexedDB.deleteDatabase(db.DB_NAME); r.onsuccess = () => resolve(); }); });
afterEach(() => { vi.unstubAllGlobals(); return db.closeDb(); });
const fixture = () => parsePackage(new Uint8Array(readFileSync("tests/fixtures/tactile/missions-profile-3.zip")));
it("imports four modes with mixed directions and exact snapshots; rejects invalid connectivity, guides and downgrade", async () => {
  const parsed = await fixture(); expect(parsed.missions).toHaveLength(4);
  for (const mission of parsed.missions) expect(validateMission3(mission).module_version).toBe(3);
  const m = validateMission3(parsed.missions[1]); expect(m.traversal.map(t => t.direction)).toEqual(["A-B", "B-A", "A-B"]);
  for (const mutate of [(r: typeof m) => { const t = r.traversal[1]; if (t) t.start_node_id = "bad"; }, (r: typeof m) => { const l = r.locators[0]; if (l) l.detail_file = "guides/wrong.png"; }, (r: typeof m) => { r.module_version = 2 as never; }]) { const copy = structuredClone(m); mutate(copy); expect(() => validateMission3(copy)).toThrow(); }
  await db.importParsed(parsed); expect((await db.all("snapshots"))).toHaveLength(4);
});
it("stage photo direction overrides root anchor without changing prior originals", async () => {
  const parsed = await fixture(); await db.importParsed(parsed); const snapshot = (await db.all<db.Snapshot>("snapshots"))[0]; if (!snapshot?.mission.segments[0]) throw Error("fixture");
  const work = await db.start(snapshot, snapshot.mission.segments[0].id);
  vi.stubGlobal("createImageBitmap", async () => ({ width: 640, height: 360, close() {} }));
  const original = new Blob([parsed.files[validateMission3(snapshot.mission).locator.detail_file] as BlobPart]);
  const a = await attach(work.id, original, { endpoint: "A", purpose: "context", origin: "file", stageDirection: "A-B" });
  const before = await db.get("media", a);
  const b = await attach(work.id, original, { endpoint: "B", purpose: "context", origin: "file", stageDirection: "B-A" });
  expect((await db.get<db.MediaItem>("media", b))?.record.kind).toBe("start_photo");
  expect(await db.get("media", a)).toEqual(before);
});
it("sensor export drops refused take samples and never emits an unpaired or out-of-duration video clock", async () => {
  const parsed = await fixture(), mission = validateMission3(parsed.missions[0]);
  const session = new SensorSession("original");
  session.begin("refused"); session.ingestOrientation({ beta: 10, gamma: 5 } as DeviceOrientationEvent); session.end();
  session.begin("accepted"); session.ingestOrientation({ beta: 20, gamma: 10 } as DeviceOrientationEvent);
  const stream = session.data.streams.at(-1); if (!stream) throw Error("stream");
  stream.samples.push({ ...stream.samples[0], t_ms: 7000, elapsed_ms: 8000, timestamp: "2026-11-07T22:00:00Z", altitude_m: null, altitude_accuracy_m: null, altitude_reference: "unknown", altitude_source: "unknown" });
  const e = { id: "original", recordings: [{ media_id: "accepted", duration_ms: 6000 }] } as Execution;
  const payload = sensors3({ sensors: session.data } as import("../lib/tactile/traversal-model").TraversalDraft, mission, e);
  expect(payload.samples).toHaveLength(2);
  for (const sample of payload.samples) expect(("media_id" in sample)).toBe("media_t_ms" in sample);
  expect(payload.samples[1]?.["media_t_ms"]).toBeUndefined();
  expect(JSON.stringify(payload)).not.toContain('"media_id":"refused"');
});
it.each([0, 1, 2, 3])("mode %i freezes fresh evidence and roundtrips one accepted video with exact oracle intervals", async index => {
  const parsed = await fixture(); await db.importParsed(parsed); const snapshot = (await db.all<db.Snapshot>("snapshots")).find(s => s.mission.id === parsed.missions[index]?.id); if (!snapshot) throw Error("snapshot");
  const mission = validateMission3(snapshot.mission), first = mission.segments[0]; if (!first) throw Error("first");
  const work = await db.start(snapshot, first.id); let draft = await createTraversal(work.id, plan3(snapshot.mission));
  const id = "video"; await db.createMedia(work.id, { id, kind: "video", endpoint: null, purpose: "video", origin: "app", media_sync: "monotonic", legibility: "unconfirmed", file: "media/video.webm", captured_at: work.execution.captured_at });
  await db.appendChunk(id, 0, new Blob(["synthetic-video-original"])); await db.finishMedia(id, { duration_s: mission.segments.length * 2 }); await db.confirmMedia(id);
  const photo = "photo";
  if (mission.capture_mode === "full") { await db.createMedia(work.id, { id: photo, kind: "start_photo", endpoint: "A", purpose: "context", origin: "file", media_sync: "unknown", legibility: "unconfirmed", file: "media/photo.png" }); await db.appendChunk(photo, 0, new Blob([parsed.files[mission.locator.detail_file] as BlobPart])); await db.finishMedia(photo); await db.confirmMedia(photo); }
  draft = await updateTraversal(work.id, draft.revision, row => ({ ...row, located: true, selectedTake: "take", takes: [{ id: "take", media_id: id, state: "stopped", accepted: true, position: mission.segments.length - 1, events: [{ id: "start", kind: "begin", position: 0, media_id: id, media_t_ms: 0, observed_at: work.execution.captured_at }, ...mission.segments.slice(1).map((_, i) => ({ id: `next-${i}`, kind: "next" as const, position: i, media_id: id, media_t_ms: (i + 1) * 2000, observed_at: work.execution.captured_at })), { id: "stop", kind: "finish", position: mission.segments.length - 1, media_id: id, media_t_ms: mission.segments.length * 2000, observed_at: work.execution.captured_at }] }], evidence: mission.capture_mode === "full" ? Object.fromEntries(mission.segments.map(s => [s.id, { startContext: photo, endContext: photo, startBlock: "directional", endBlock: "directional", answers: Object.fromEntries(Object.keys(CONDITION_FIELDS).map(k => [k, "unknown"])) }])) : {}, state: "ready" }));
  await db.finalize(work.id); const frozen = await db.get<db.Work>("executions", work.id); if (!frozen) throw Error("work");
  validateResult3(frozen.execution, mission);
  expect(frozen.execution.segment_results?.[0]?.location_check?.manual_confirmed).toBe(true);
  for (const result of frozen.execution.segment_results?.slice(1) ?? []) expect(result.location_check).toBeUndefined();
  const e = { ...frozen.execution, sensors_file: `sensors/${work.id}.json` };
  const files = [{ name: "results.json", blob: new Blob([JSON.stringify({ executions: [e] })]) }, { name: e.sensors_file, blob: new Blob([JSON.stringify(sensors3(draft, mission, e))]) }];
  for (const item of e.media) files.push({ name: item.file, blob: await db.mediaBlob(item.id) });
  const zip = await buildArchive(files, { ...parsed.manifest, kind: "results", package_id: "result-fixture" });
  const roundtrip = readResults(new Uint8Array(await zip.blob.arrayBuffer())); expect(roundtrip.manifest.module_version).toBe(3);
  expect(e.answers).toEqual({}); expect(e.recordings).toHaveLength(1); expect(e.segment_results?.map(s => s.video_intervals[0])).toEqual(mission.segments.map((_, i) => ({ take_id: "take", media_id: id, start_ms: i * 2000, end_ms: (i + 1) * 2000 })));
  const invalid = structuredClone(e); if (invalid.recordings?.[0]?.events[1]) invalid.recordings[0].events[1].elapsed_ms = 0; expect(() => validateResult3(invalid)).toThrow();
  const gap = structuredClone(e); if (gap.segment_results?.[0]?.video_intervals[0]) gap.segment_results[0].video_intervals[0].end_ms--; expect(() => validateResult3(gap)).toThrow();
  expect(await readTraversal(work.id)).toEqual(draft);
});
