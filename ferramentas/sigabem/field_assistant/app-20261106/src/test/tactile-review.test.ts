// @vitest-environment node
import "fake-indexeddb/auto";
import { readFileSync } from "node:fs";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import * as db from "../lib/tactile/db";
import { parsePackage, type Media } from "../lib/tactile/contract";
import { attach } from "../lib/tactile/capture";
import { SensorSession, gpsSample, proximity } from "../lib/tactile/sensors";
import { telemetryPayload } from "../lib/tactile/telemetry";
import { buildArchive } from "../lib/tactile/archive";
import { unzipSync, strFromU8, strToU8, zipSync } from "fflate";
import { initialSensors, manualSteps } from "../lib/tactile/sensors";
import { telemetrySchema } from "../lib/tactile/telemetry";
import { detectEnvelope, hash, readJson } from "../lib/tactile/contract";
import { CHECKS, PROFILE_VERSION } from "../lib/tactile/inspection-profile";

const fixture = () => parsePackage(new Uint8Array(readFileSync("tests/fixtures/tactile/missions-profile-2.zip")));
async function setup() {
  await db.importParsed(await fixture());
  const snapshot = (await db.all<db.Snapshot>("snapshots"))[0];
  const segment = snapshot?.mission.segments[0];
  if (!snapshot || !segment) throw Error("fixture");
  return { snapshot, segment, work: await legacyStart(snapshot, segment.id) };
}
function position(speed: number | null = 3, accuracy = 2, timestamp = Date.now()) {
  return { timestamp, coords: { latitude: 0, longitude: 0, accuracy, speed,
    heading: null, altitude: null, altitudeAccuracy: null } } as GeolocationPosition;
}
beforeEach(async () => {
  await db.closeDb();
  await new Promise<void>((resolve, reject) => {
    const r = indexedDB.deleteDatabase(db.DB_NAME); r.onsuccess = () => resolve(); r.onerror = () => reject(r.error);
  });
});
afterEach(async () => { vi.restoreAllMocks(); vi.unstubAllGlobals(); await db.closeDb(); });

describe("Review: partial evidence, independent sensors and lease fencing", () => {
  it("recording blocks finalization even with an exclusion reason", async () => {
    const { work } = await setup();
    const media: Media = { id: "recording", kind: "video", file: "media/recording.webm", endpoint: null,
      purpose: "video", origin: "app", legibility: "unconfirmed", media_sync: "unknown" };
    await db.createMedia(work.id, media);
    await expect(db.excludeInterrupted(media.id, "Erro de armazenamento")).rejects.toThrow("Só mídia interrompida");
    await expect(db.finalize(work.id)).rejects.toThrow("gravando");
  });
  it("interrupted requires explicit reason; excludes bytes from return, preserves chunks and missing evidence", async () => {
    const { work } = await setup();
    const media: Media = { id: "broken", kind: "video", file: "media/broken.webm", endpoint: null,
      purpose: "video", origin: "app", legibility: "unconfirmed", media_sync: "unknown" };
    await db.createMedia(work.id, media);
    await db.appendChunk(media.id, 0, new Blob(["unreadable-original"]));
    await db.interruptMedia(media.id);
    await expect(db.finalize(work.id)).rejects.toThrow("explicitamente");
    await expect(db.excludeInterrupted(media.id, "  ")).rejects.toThrow("motivo");
    await db.excludeInterrupted(media.id, "Chunk ilegível");
    await db.finalize(work.id);
    const saved = await db.get<db.Work>("executions", work.id);
    expect(saved?.execution.media).toEqual([]);
    expect(saved?.execution.missing_evidence).toContainEqual({ request: "excluded_media:broken", endpoint: null, reason: "Chunk ilegível" });
    expect(saved?.execution.missing_evidence.some((v) => v.request === "video")).toBe(true);
    expect(await (await db.mediaBlob(media.id)).text()).toBe("unreadable-original");
    expect((await db.get<db.MediaItem>("media", media.id))?.record.legibility).toBe("unconfirmed");
    if (!saved) throw Error("missing work");
    const archive = await buildArchive([{ name: "results.json", blob: new Blob([JSON.stringify({ executions: [saved.execution] })]) }],
      { format: "gragoata-field", schema_version: 2, module_id: "tactile", module_version: 2,
        kind: "results", package_id: "partial-result", project_id: saved.execution.project_id, created_at: new Date().toISOString(), checksums: {} });
    const files = unzipSync(new Uint8Array(await archive.blob.arrayBuffer()));
    expect(Object.keys(files).some((v) => v.startsWith("media/"))).toBe(false);
    expect(JSON.parse(strFromU8(files["results.json"] ?? new Uint8Array())).executions[0].missing_evidence)
      .toContainEqual({ request: "excluded_media:broken", endpoint: null, reason: "Chunk ilegível" });
  });
  it.each(["A-B", "B-A"] as const)("attach uses snapshot walking direction %s for context and alert kinds", async (direction) => {
    const { work } = await setup();
    await db.saveWork({ ...work, execution: { ...work.execution, direction } });
    vi.stubGlobal("createImageBitmap", async () => ({ width: 1, height: 1, close() {} }));
    for (const endpoint of ["A", "B"] as const) for (const purpose of ["context", "alert"] as const) {
      const id = await attach(work.id, new Blob([new Uint8Array([255, 216, 255])]), { endpoint, purpose, origin: "file" });
      const start = endpoint === (direction === "B-A" ? "B" : "A");
      expect((await db.get<db.MediaItem>("media", id))?.record.kind)
        .toBe(`${start ? "start" : "end"}_${purpose === "alert" ? "alert_photo" : "photo"}`);
    }
  });
  it("proximity uses full accuracy envelope and rejects old or invalid timestamps", async () => {
    const { snapshot, segment } = await setup();
    const mission = { ...snapshot.mission, locator: undefined, capture_parameters: { gps_tolerance_m: 25, gps_max_accuracy_m: 30, gps_max_age_ms: 15000 } };
    const line = { ...segment, geometry: { ...segment.geometry, coordinates: [[0, 0], [0, 0.001]] as [number, number][] } };
    const point = (meters: number, accuracy: number) => gpsSample({ ...position(null, accuracy), coords: { ...position().coords, latitude: meters / 6371000 * 180 / Math.PI, accuracy } }, 0);
    // Use the endpoint, not distance to the line, for the outside-envelope cases.
    mission.contexts = { [line.id]: { direction: "A-B", start_description: "A", end_description: "B", context: "test" } };
    expect(proximity(point(19, 5), mission, line, true)).toBe("parece próximo");
    expect(proximity(point(20, 10), mission, line, true)).toBe("precisão insuficiente");
    expect(proximity(point(40, 10), mission, line, true)).toBe("aparentemente afastado");
    expect(proximity({ ...point(0, 2), timestamp: new Date(Date.now() - 15001).toISOString() }, mission, line, true)).toBe("precisão insuficiente");
    expect(proximity({ ...point(0, 2), timestamp: "invalid" }, mission, line, true)).toBe("precisão insuficiente");
  });
  it("orientation cannot freshen old GPS or sustain a stale speed warning", async () => {
    const mission = (await fixture()).missions[0]; if (!mission) throw Error("fixture");
    const session = new SensorSession("sources");
    session.ingestGPS(position(3, 2, Date.now() - 20000));
    session.ingestOrientation({ beta: 80, gamma: 4, alpha: 10, absolute: false } as DeviceOrientationEvent);
    expect(session.last?.timestamp).toBe(session.gpsLast?.timestamp);
    expect(session.paceAdvice(mission)).toBeNull();
    session.ingestGPS(position(3));
    session.ingestGPS(position(null, 80));
    expect(session.gpsLast?.speed_m_s).toBeUndefined();
    expect(session.paceAdvice(mission)).toBeNull();
  });
  it("20000 samples is an execution budget across clips, elapsed_ms stays monotonic", () => {
    const session = new SensorSession("budget");
    session.begin("one");
    for (let i = 0; i < 12000; i++) session.ingestGPS(position());
    session.end(); session.begin("two");
    for (let i = 0; i < 12000; i++) session.ingestGPS(position());
    const rows = session.data.streams.flatMap((v) => v.samples);
    expect(rows).toHaveLength(20000);
    expect(session.data.streams[1]?.samples).toHaveLength(8000);
    expect(rows.every((v, i) => i === 0 || (v.elapsed_ms ?? 0) >= (rows[i - 1]?.elapsed_ms ?? 0))).toBe(true);
    expect(session.data.events.filter((v) => v.type === "sample_limit")).toHaveLength(1);
  });
  it("GPS endpoints survive outside recording; gps_track=false stores no continuous coordinates", async () => {
    const { work, snapshot } = await setup();
    const collection = snapshot.mission.collection; if (!collection) throw Error("fixture");
    const policy = { ...collection, sensors: { ...collection.sensors, gps_endpoints: true, gps_track: false } };
    const session = new SensorSession(work.id, undefined, undefined, policy);
    session.ingestGPS(position());
    session.begin("clip");
    for (let i = 0; i < 5; i++) session.ingestGPS(position());
    session.end(); session.ingestGPS(position(null));
    await db.saveWork({ ...work, sensors: session.data }); await db.closeDb();
    const stored = await db.get<db.Work>("executions", work.id);
    const data = stored?.sensors as typeof session.data;
    expect(data.streams.flatMap((v) => v.samples).every((v) => v.latitude === undefined && v.longitude === undefined)).toBe(true);
    const telemetry = telemetryPayload(data, { ...snapshot.mission, collection: policy });
    expect(telemetry.samples.filter((v) => v.gps)).toHaveLength(2);
    expect(telemetry.samples.filter((v) => v.gps).map((v) => v["endpoint"])).toEqual(["start", "end"]);
  });
  it("lease renewal/removal cannot touch another owner or revive expiry", async () => {
    await db.write("locks", { id: "write", owner: "other", expires: Date.now() + 600000 });
    expect(await db.maintainLease("old")).toBe(false);
    expect(await db.maintainLease("old", true)).toBe(false);
    expect((await db.get<{ owner: string }>("locks", "write"))?.owner).toBe("other");
    await db.write("locks", { id: "write", owner: "expired", expires: Date.now() - 1 });
    expect(await db.maintainLease("expired")).toBe(false);
  });
  it("expired operation cannot write or delete replacement owner's lease", async () => {
    vi.stubGlobal("navigator", {});
    await expect(db.locked(async () => {
      const database = await db.openDb();
      await new Promise<void>((resolve) => {
        const tx = database.transaction("locks", "readwrite");
        tx.objectStore("locks").put({ id: "write", owner: "replacement", expires: Date.now() + 600000 });
        tx.oncomplete = () => resolve();
      });
      await db.write("transport", { id: "must-not-exist" });
    })).rejects.toThrow("expirada");
    expect(await db.get("transport", "must-not-exist")).toBeUndefined();
    expect((await db.get<{ owner: string }>("locks", "write"))?.owner).toBe("replacement");
  });
  it("accepts exact textual PROFILE_VERSION and catalog checks without rewriting them", async () => {
    const parsed = await fixture();
    expect(PROFILE_VERSION).toBe("tactile-inspection-1.0");
    expect(CHECKS.map((v) => v.id)).toEqual(["inventory", "condition", "width", "obstacles", "lrv", "special"]);
    expect(parsed.missions).toHaveLength(20);
    expect(parsed.missions.every((m) => m.profile_version === "tactile-inspection-1.0")).toBe(true);
    await db.importParsed(parsed);
    const snapshot = (await db.all<db.Snapshot>("snapshots"))[0];
    expect(snapshot?.mission.profile_version).toBe("tactile-inspection-1.0");
    expect(snapshot?.mission.id).toBe("synthetic-mission-1");
  });
  it.each([1, "tactile-inspection-1", "unknown"])("rejects non-catalog profile_version %s", async (version) => {
    const { files } = detectEnvelope(new Uint8Array(readFileSync("tests/fixtures/tactile/missions-profile-2.zip")));
    const rows = readJson(files["missions.json"] ?? new Uint8Array()) as Record<string, unknown>[];
    if (rows[0]) rows[0]["profile_version"] = version;
    files["missions.json"] = strToU8(JSON.stringify(rows));
    const manifest = readJson(files["manifest.json"] ?? new Uint8Array()) as Record<string, unknown>;
    manifest["checksums"] = Object.fromEntries(Object.entries(files).filter(([n]) => n !== "manifest.json").map(([n, b]) => [n, hash(b)]));
    files["manifest.json"] = strToU8(JSON.stringify(manifest));
    await expect(parsePackage(zipSync(files, { level: 0 }))).rejects.toThrow();
  });
  it("missing steps telemetry is null, while manual steps remain an object", async () => {
    const mission = (await fixture()).missions[0]; if (!mission) throw Error("fixture");
    const empty = telemetryPayload(initialSensors("no-steps"), mission);
    expect(empty.steps).toBeNull();
    expect(telemetrySchema.parse({ ...empty, steps: null }).steps).toBeNull();
    const sensors = initialSensors("manual");
    const collected = telemetryPayload(manualSteps(sensors, 7, sensors.time_origin, sensors.time_origin), mission);
    expect(collected.steps).toMatchObject({ count: 7, source: "manual", quality: "reported" });
  });
});

/** These exchange/integrity scenarios predate the complete-only presentation flow. */
async function legacyStart(...args: Parameters<typeof db.start>) {
  const w = await db.start(...args);
  delete w.complete_flow;
  await db.write("executions", w);
  return w;
}

