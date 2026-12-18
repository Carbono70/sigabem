// @vitest-environment node
import "fake-indexeddb/auto";
import { readFileSync } from "node:fs";
import { beforeEach, afterEach, describe, it, expect, vi } from "vitest";
import * as db from "../lib/tactile/db";
import {
  compactWork,
  nominalAnswers,
  markedOccurrence,
  withoutExcludedClips,
  knownPace,
} from "../lib/tactile/flow";
import { readDevice, saveDevice, sensorPolicy } from "../lib/tactile/device";
import { SensorSession } from "../lib/tactile/sensors";
import {
  parsePackage,
  payloadForVersion,
  pendingEvidence,
  type Execution,
} from "../lib/tactile/contract";
import { executionSchema, readResults } from "../lib/tactile/results";
import { buildArchive } from "../lib/tactile/archive";
async function setup() {
  await db.importParsed(
    await parsePackage(
      new Uint8Array(readFileSync("tests/fixtures/tactile/missions-profile-2.zip")),
    ),
  );
  const s = (await db.all<db.Snapshot>("snapshots"))[0];
  if (!s || !s.mission.segments[0]) throw Error("fixture");
  return { s, w: await db.start(s, s.mission.segments[0].id) };
}
beforeEach(async () => {
  await db.closeDb();
  await new Promise<void>((resolve) => {
    const r = indexedDB.deleteDatabase(db.DB_NAME);
    r.onsuccess = () => resolve();
  });
});
afterEach(() => db.closeDb());
describe("Compact presentation and optional complement", () => {
  it("preference off suppresses collected GPS track even when altitude needs the same source", async () => {
    const { s } = await setup();
    const p = { ...await readDevice(), altitude: true };
    const policy = sensorPolicy(s.mission, p);
    expect(policy?.sensors.gps_track).toBe(false);
    expect(policy?.sensors.gps_endpoints).toBe(false);
    expect(policy?.sensors.compass).toBe(false);
    const session = new SensorSession("prefs", undefined, undefined, policy);
    session.begin("clip");
    session.ingestGPS({ timestamp: Date.now(), coords: { longitude: 1, latitude: 1, accuracy: 2, speed: 1, altitude: 5, altitudeAccuracy: 1, heading: null } } as GeolocationPosition);
    expect(session.data.streams[0]?.samples[0]).not.toHaveProperty("longitude");
    expect(session.data.endpoints).toBeUndefined();
  });
  it("stopped GPS ignores queued old callbacks and denied permission remains nonblocking", async () => {
    let success: PositionCallback | undefined, failure: PositionErrorCallback | null | undefined;
    vi.stubGlobal("isSecureContext", true);
    vi.stubGlobal("navigator", { geolocation: { watchPosition: (a: PositionCallback, b: PositionErrorCallback | null) => { success = a; failure = b; return 1; }, clearWatch: vi.fn() } });
    const session = new SensorSession("revoked");
    await session.requestGPS();
    failure?.({ code: 1, message: "Permissão negada" } as GeolocationPositionError);
    expect(session.data.availability.gps.status).toBe("denied");
    session.stopGPS();
    success?.({ timestamp: Date.now(), coords: { longitude: 1, latitude: 1, accuracy: 2 } } as GeolocationPosition);
    expect(session.gpsLast).toBeNull();
    vi.unstubAllGlobals();
  });
  it("maps all six legacy stages while preserving draft evidence and immutable identity", () => {
    for (const [old, next] of [
      [0, 0],
      [1, 4],
      [2, 1],
      [3, 2],
      [4, 3],
      [5, 5],
    ]) {
      const w = {
        stage: old,
        execution: { id: "unchanged", media: [{ id: "photo" }], answers: { wetness: "mixed" } },
        state: "draft",
      } as unknown as db.Work;
      const mapped = compactWork(w);
      expect(mapped.stage).toBe(next);
      expect(mapped.execution).toBe(w.execution);
      expect(compactWork(mapped)).toBe(mapped);
    }
  });
  it("persists device choices once across separate missions, never permissions", async () => {
    expect((await readDevice()).configured).toBe(false);
    await saveDevice({ ...(await readDevice()), configured: true, gps: true });
    const { s, w } = await setup();
    const next = await db.start(s, w.execution.segment_id);
    expect(next.id).not.toBe(w.id);
    expect(await readDevice()).toMatchObject({ configured: true, gps: true });
    expect(await readDevice()).not.toHaveProperty("permission");
  });
  it.each(["5", "30.5", "100"])("keeps positive nominal dimension %s as a string", (v) => {
    expect(nominalAnswers({}, "measured", v)).toEqual({
      tile_size_source: "measured",
      tile_size_cm: v,
    });
  });
  it.each(["4.99", "100.01", "0", "-5", "NaN"])("omits invalid dimension %s", (v) =>
    expect(nominalAnswers({}, "reported", v)).not.toHaveProperty("tile_size_cm"),
  );
  it("unknown origin omits even a prior known dimension", () =>
    expect(nominalAnswers({ tile_size_cm: "30" }, "unknown", "30")).toEqual({
      tile_size_source: "unknown",
    }));
  it("marks clip-relative time without inferred blocks", () => {
    expect(markedOccurrence("clip2", 2.5)).toEqual({
      description: "Ocorrência marcada durante a filmagem",
      media_id: "clip2",
      seconds: 2.5,
    });
    expect(markedOccurrence("clip", -3).seconds).toBe(0);
  });
  it("excluded clip loses dangling time/reference but preserves descriptive provenance and photo links", () => {
    const e = {
      media: [],
      occurrences: [{ description: "Ralo", media_id: "broken", seconds: 4, photo_ids: ["photo"] }],
    } as unknown as Execution;
    const out = withoutExcludedClips(e, [{ id: "broken", excluded_reason: "Quota" }]);
    expect(out.occurrences[0]).not.toHaveProperty("media_id");
    expect(out.occurrences[0]).not.toHaveProperty("seconds");
    expect(out.occurrences[0]?.description).toContain("broken; instante 4 s; motivo: Quota");
    expect(out.occurrences[0]?.photo_ids).toEqual(["photo"]);
  });
  it("absence, inaccurate or stale GPS cannot invent pace", () => {
    expect(knownPace(null)).toBe(false);
    expect(knownPace({ speed_m_s: 3, accuracy_m: 11, timestamp: new Date().toISOString() })).toBe(
      false,
    );
    expect(
      knownPace({
        speed_m_s: 3,
        accuracy_m: 2,
        timestamp: new Date(Date.now() - 15001).toISOString(),
      }),
    ).toBe(false);
    expect(knownPace({ speed_m_s: 1, accuracy_m: 2, timestamp: new Date().toISOString() })).toBe(
      true,
    );
  });
  it("validates max30 distinct photo links while keeping future categories and text answers", async () => {
    const { w } = await setup();
    const e = {
      ...w.execution,
      answers: { colour: "vermelha", cleanliness: "clean" },
      occurrences: [{ description: "Teste", category: "future", photo_ids: ["p"] }],
    };
    expect(executionSchema.parse(e).occurrences?.[0]?.category).toBe("future");
    expect(() =>
      executionSchema.parse({ ...e, occurrences: [{ description: "x", photo_ids: ["p", "p"] }] }),
    ).toThrow();
    expect(() =>
      executionSchema.parse({
        ...e,
        occurrences: [
          { description: "x", photo_ids: Array.from({ length: 31 }, (_, i) => String(i)) },
        ],
      }),
    ).toThrow();
    expect(() => executionSchema.parse({ ...e, answers: { colour: 7 } })).toThrow();
  });
  it("exports new fields with real TS archive and validates same-execution photo references", async () => {
    const { s, w } = await setup();
    const e = {
      ...w.execution,
      answers: {
        colour: "amarela",
        cleanliness: "partly_dirty",
        joints: "good",
        interruptions: "no",
        tile_size_source: "mission",
        tile_size_cm: "30",
      },
      media: [
        {
          id: "photo",
          kind: "detail_photo" as const,
          file: "media/p.png",
          endpoint: null,
          purpose: "occurrence" as const,
          origin: "file" as const,
          legibility: "confirmed" as const,
          media_sync: "unknown" as const,
        },
        {
          id: "clip",
          kind: "video" as const,
          file: "media/clip.webm",
          endpoint: null,
          purpose: "video" as const,
          origin: "app" as const,
          legibility: "confirmed" as const,
          media_sync: "monotonic" as const,
          duration_s: 10,
        },
      ],
      occurrences: [{ description: "Ralo", category: "drain", photo_ids: ["photo"], media_id: "clip", seconds: 2.5 }],
    };
    expect(pendingEvidence(s.mission, e).some((v) => v.request === "occurrence_photo_0")).toBe(
      false,
    );
    const create = async (ex: Execution) => {
      const r = await buildArchive(
        [
          {
            name: "results.json",
            blob: new Blob([JSON.stringify({ executions: [payloadForVersion(ex, 2)] })]),
          },
          { name: "media/p.png", blob: new Blob(["png-synthetic"]) },
          { name: "media/clip.webm", blob: new Blob(["video-synthetic"]) },
        ],
        { ...s.manifest, kind: "results", package_id: "result" },
      );
      return new Uint8Array(await r.blob.arrayBuffer());
    };
    const read = readResults(await create(e));
    expect(read.results.executions[0]?.answers?.["tile_size_cm"]).toBe("30");
    expect(read.results.executions[0]?.occurrences?.[0]?.photo_ids).toEqual(["photo"]);
    expect(read.results.executions[0]?.media?.find(item => item.id === "photo")?.["endpoint"]).toBeNull();
    expect(read.results.executions[0]?.occurrences?.[0]).toMatchObject({ media_id: "clip", seconds: 2.5 });
    await expect(
      create({ ...e, occurrences: [{ description: "x", photo_ids: ["absent"] }] }).then(
        readResults,
      ),
    ).rejects.toThrow("foto referenciada");
  });
});

