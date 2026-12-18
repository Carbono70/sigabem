// @vitest-environment node
import "fake-indexeddb/auto";
import { describe, it, expect, beforeEach, afterEach, vi } from "vitest";
import { readFileSync } from "node:fs";
import { zipSync, strToU8, strFromU8, unzipSync } from "fflate";
import {
  parsePackage,
  readJson,
  detectEnvelope,
  hash,
  hashBlob,
  requests,
  endpoints,
  pendingEvidence,
  payloadForVersion,
  LIMITS,
} from "../lib/tactile/contract";
import { stableStringify } from "../lib/contract";
import * as db from "../lib/tactile/db";
import {
  initialSensors,
  gpsSample,
  orientationSample,
  proximity,
  manualSteps,
  SensorSession,
} from "../lib/tactile/sensors";
import { downloadRelease, Repository, repositoryConfig } from "../lib/tactile/repository";
import { buildArchive } from "../lib/tactile/archive";
import { readResults } from "../lib/tactile/results";
import { telemetrySchema, telemetryPayload } from "../lib/tactile/telemetry";
import { mailto, safeLink, prepare } from "../lib/tactile/export";
const fixture = (v = 2) =>
  new Uint8Array(readFileSync(`tests/fixtures/tactile/missions-profile-${v}.zip`));
async function rewrite(change: (files: Record<string, Uint8Array>) => void) {
  const { files } = detectEnvelope(fixture());
  change(files);
  const manifest = JSON.parse(strFromU8(files["manifest.json"] ?? new Uint8Array()));
  manifest.checksums = Object.fromEntries(
    Object.entries(files)
      .filter(([n]) => n !== "manifest.json")
      .map(([n, b]) => [n, hash(b)]),
  );
  files["manifest.json"] = strToU8(JSON.stringify(manifest));
  return zipSync(files, { level: 0 });
}
beforeEach(async () => {
  await db.closeDb();
  await new Promise<void>((res, rej) => {
    const r = indexedDB.deleteDatabase(db.DB_NAME);
    r.onsuccess = () => res();
    r.onerror = () => rej(r.error);
  });
});
afterEach(async () => {
  await db.closeDb();
  vi.unstubAllGlobals();
});
describe("Tactile exchange and isolated persistence", () => {
  it("real collection, bundle/base, locator and issued provenance accept no draft fields", async () => {
    const p = await parsePackage(fixture()),
      m = p.missions[0];
    if (!m) throw Error("fixture");
    expect(m.collection?.media.start_alert_photo).toBe(true);
    expect(m.collection_requests).toBeUndefined();
    expect(m.segment_guides).toBeUndefined();
    expect(m.locator?.start).toEqual(m.locator?.b);
    expect(requests(m).start_context_photo).toBe(true);
    const updated = await rewrite((files) => {
      const rows = readJson(files["missions.json"] ?? new Uint8Array()) as Record<
        string,
        unknown
      >[];
      if (rows[0]) rows[0]["package_id"] = "original-issued-package";
      files["missions.json"] = strToU8(JSON.stringify(rows));
    });
    const imported = await parsePackage(updated);
    await db.importParsed(imported);
    const snapshot = (await db.all<db.Snapshot>("snapshots"))[0];
    if (!snapshot || !snapshot.mission.segments[0]) throw Error("fixture");
    const work = await legacyStart(snapshot, snapshot.mission.segments[0].id);
    expect(work.execution.source_package_id).toBe("original-issued-package");
    expect(snapshot.manifest.package_id).toBe("synthetic-package-v2");
  });
  it("rejects divergent bundle, base, locator, recipient, incomplete collection and extra members", async () => {
    for (const change of [
      (f: Record<string, Uint8Array>) => {
        const b = readJson(f["bundle.json"] ?? new Uint8Array()) as Record<string, unknown>;
        b["mission_revisions"] = {};
        f["bundle.json"] = strToU8(JSON.stringify(b));
      },
      (f: Record<string, Uint8Array>) => {
        const b = readJson(f["base.json"] ?? new Uint8Array()) as Record<string, unknown>;
        b["map_revision"] = 99;
        f["base.json"] = strToU8(JSON.stringify(b));
      },
      (f: Record<string, Uint8Array>) => {
        const m = JSON.parse(strFromU8(f["missions.json"] ?? new Uint8Array()));
        m[0].locator.start = m[0].locator.a;
        f["missions.json"] = strToU8(JSON.stringify(m));
      },
      (f: Record<string, Uint8Array>) => {
        const m = JSON.parse(strFromU8(f["missions.json"] ?? new Uint8Array()));
        m[1].operator.id = "other-agent";
        f["missions.json"] = strToU8(JSON.stringify(m));
      },
      (f: Record<string, Uint8Array>) => {
        const m = JSON.parse(strFromU8(f["missions.json"] ?? new Uint8Array()));
        delete m[0].collection.sensors.altitude;
        f["missions.json"] = strToU8(JSON.stringify(m));
      },
      (f: Record<string, Uint8Array>) => {
        f["unlinked.json"] = strToU8("{}");
      },
    ])
      await expect(parsePackage(await rewrite(change))).rejects.toThrow();
  });
  it("real telemetry nests samples and preserves quality/manual steps across multiple clips", async () => {
    const m = (await parsePackage(fixture())).missions[0];
    if (!m) throw Error("fixture");
    let s = initialSensors("execution");
    s.availability.gps = { status: "unreliable", reason: "accuracy insufficient" };
    const sample = {
      t_ms: 20,
      timestamp: "2026-11-05T12:00:00Z",
      longitude: -43,
      latitude: -22,
      accuracy_m: 100,
      altitude_m: -3,
      altitude_accuracy_m: 4,
      altitude_source: "web_geolocation" as const,
      altitude_reference: "wgs84_ellipsoid" as const,
      heading_deg: 90,
      heading_reference: "magnetic" as const,
      pitch_deg: 10,
      roll_deg: -5,
      screen_orientation: "portrait-primary",
      speed_m_s: 1,
    };
    s.streams = [
      { media_id: "one", time_origin: null, sync: "monotonic", samples: [sample], gaps: [] },
      {
        media_id: "two",
        time_origin: null,
        sync: "monotonic",
        samples: [{ ...sample, t_ms: 0 }],
        gaps: [],
      },
    ];
    s = manualSteps(s, 7, s.time_origin, s.time_origin);
    const result = telemetryPayload(s, m);
    expect(result.capabilities["gps_endpoints"]?.status).toBe("not_collected");
    expect(result.capabilities["gps_endpoints"]?.["quality"]).toBe("insufficient");
    expect(result.capabilities["gps_track"]?.status).toBe("not_requested");
    expect(result.samples[0]?.altitude?.source).toBe("geolocation");
    expect(result.samples[0]?.altitude?.meters).toBe(-3);
    expect(result.samples[0]?.compass?.reference).toBe("magnetic");
    expect(result.steps?.count).toBe(7);
    expect(result.steps?.source).toBe("manual");
    expect(result.samples[1]?.elapsed_ms).toBeGreaterThanOrEqual(
      result.samples[0]?.elapsed_ms ?? 0,
    );
    expect(() =>
      telemetrySchema.parse({ ...result, samples: [{ elapsed_ms: 2 }, { elapsed_ms: 1 }] }),
    ).toThrow();
    expect(() =>
      telemetrySchema.parse({
        ...result,
        capabilities: {
          gps_endpoints: {
            requested: true,
            available: true,
            permission: "granted",
            status: "unreliable",
          },
        },
      }),
    ).toThrow();
    expect(() =>
      telemetrySchema.parse({ ...result, steps: { ...result.steps, count: -1 } }),
    ).toThrow();
  });
  it("B-A returns start/end alerts and distinct alert photo kinds without relabeling A/B", async () => {
    const m = (await parsePackage(fixture())).missions[0];
    if (!m || !m.segments[0]) throw Error("fixture");
    await db.importParsed(await parsePackage(fixture()));
    const snapshot = (await db.all<db.Snapshot>("snapshots"))[0];
    if (!snapshot) throw Error("fixture");
    const w = await legacyStart(snapshot, m.segments[0].id);
    w.execution.answers = { start_alert: "absent", end_alert: "present", wetness: "mixed" };
    expect(pendingEvidence(m, w.execution).some((v) => v.request === "start_alert_photo")).toBe(
      false,
    );
    expect(pendingEvidence(m, w.execution).some((v) => v.request === "end_alert_photo")).toBe(true);
    expect(pendingEvidence(m, w.execution).some((v) => v.request === "start_context_photo")).toBe(
      true,
    );
    const payload = payloadForVersion(
      {
        ...w.execution,
        answers: { alert_A: "present", alert_B: "absent", wetness: "mixed" },
        media: [
          {
            id: "photo",
            kind: "detail_photo",
            endpoint: "A",
            purpose: "alert",
            file: "media/photo.png",
            origin: "file",
            media_sync: "unknown",
            legibility: "confirmed",
          },
        ],
      },
      2,
    );
    expect(payload.answers["start_alert"]).toBe("absent");
    expect(payload.answers["end_alert"]).toBe("present");
    expect(payload.media[0]?.kind).toBe("end_alert_photo");
    expect(payload.answers["alert_A"]).toBeUndefined();
  });
  it("preserves profile 1 and opaque IDs, profile 2 requires one segment", async () => {
    const one = await parsePackage(fixture(1));
    expect(one.manifest.module_version).toBe(1);
    expect(one.missions[0]?.segments[0]?.id).toBe("mapa/segmento/1");
    const bytes = await rewrite((files) => {
      const m = JSON.parse(strFromU8(files["missions.json"] ?? new Uint8Array()));
      m[0].segments.push({ ...m[0].segments[0], id: "other" });
      files["missions.json"] = strToU8(JSON.stringify(m));
    });
    await expect(parsePackage(bytes)).rejects.toThrow();
  });
  it("rejects unknown module version", async () => {
    const b = await rewrite((files) => {
      const m = JSON.parse(strFromU8(files["manifest.json"] ?? new Uint8Array()));
      m.module_version = 3;
      files["manifest.json"] = strToU8(JSON.stringify(m));
    });
    await expect(parsePackage(b)).rejects.toThrow();
  });
  it("rejects hash, invalid file, duplicate JSON keys and unsafe ZIP member", async () => {
    const { files } = detectEnvelope(fixture());
    files["missions.json"] = strToU8("[]");
    await expect(parsePackage(zipSync(files))).rejects.toThrow("Hash inválido");
    await expect(parsePackage(new Uint8Array([1, 2, 3]))).rejects.toThrow();
    expect(() => readJson(strToU8('{"id":1,"id":2}'))).toThrow("chave repetida");
    expect(() => detectEnvelope(zipSync({ "../bad": strToU8("x") }))).toThrow("inseguro");
  });
  it("20 missions / 5 executions / 5 independent ZIP payloads / 15 intact", async () => {
    const p = await parsePackage(fixture());
    expect(await db.importParsed(p)).toBe(20);
    const before = await db.all<db.Snapshot>("snapshots");
    const outputs = [];
    class TestWorker {
      onmessage: ((event: { data: unknown }) => void) | null = null;
      onerror: (() => void) | null = null;
      terminate() {}
      postMessage(v: { files: { name: string; blob: Blob }[]; manifest: Record<string, unknown> }) {
        void buildArchive(v.files, v.manifest)
          .then((data) => this.onmessage?.({ data }))
          .catch(() => this.onerror?.());
      }
    }
    vi.stubGlobal("Worker", TestWorker);
    for (const s of before.slice(0, 5)) {
      const seg = s.mission.segments[0];
      if (!seg) throw Error("fixture");
      const w = await legacyStart(s, seg.id);
      w.execution.coverage = "full";
      w.execution.answers = { wetness: "mixed", alert_A: "absent", alert_B: "absent" };
      await db.saveWork(w);
      await db.finalize(w.id);
      const exported = await prepare(w.id);
      outputs.push(new Uint8Array(await exported.blob.arrayBuffer()));
    }
    expect(outputs).toHaveLength(5);
    for (const out of outputs) {
      const { files } = detectEnvelope(out);
      const sensorsFile = Object.keys(files).find((name) => name.startsWith("sensors/"));
      if (!sensorsFile) throw Error("Telemetria ausente");
      const telemetry = telemetrySchema.parse(readJson(files[sensorsFile] ?? new Uint8Array()));
      expect(telemetry.steps).toBeNull();
    }
    const executionIds = new Set<string>();
    for (const out of outputs) {
      const { results, manifest } = readResults(out);
      expect(results.executions).toHaveLength(1);
      expect(results.executions[0]?.coverage).toBe("full");
      expect(manifest.module_version).toBe(2);
      expect(before.some((s) => s.mission.id === results.executions[0]?.mission_id)).toBe(true);
      executionIds.add(results.executions[0]?.id ?? "");
    }
    expect(executionIds.size).toBe(5);
    const ws = await db.all<db.Work>("executions");
    expect(ws).toHaveLength(5);
    expect(before.slice(5).filter((s) => !ws.some((w) => w.snapshot_key === s.key))).toHaveLength(
      15,
    );
    expect(stableStringify(await db.all("snapshots"))).toBe(stableStringify(before));
    expect(await db.importParsed(p)).toBe(0);
    await db.closeDb();
    expect(await db.all("executions")).toHaveLength(5);
  });
  it("base identity conflict rolls back and damaged guide PNG is rejected", async () => {
    const p = await parsePackage(fixture());
    await db.importParsed(p);
    const before = await db.all("snapshots");
    const next = await rewrite((files) => {
      const b = JSON.parse(strFromU8(files["bundle.json"] ?? new Uint8Array())),
        a = JSON.parse(strFromU8(files["base.json"] ?? new Uint8Array())),
        manifest = JSON.parse(strFromU8(files["manifest.json"] ?? new Uint8Array()));
      b.id = "next-bundle";
      manifest.package_id = b.id;
      a.project_name = "Conflicting base";
      files["bundle.json"] = strToU8(JSON.stringify(b));
      files["base.json"] = strToU8(JSON.stringify(a));
      files["manifest.json"] = strToU8(JSON.stringify(manifest));
    });
    await expect(db.importParsed(await parsePackage(next))).rejects.toThrow("base");
    expect(await db.all("snapshots")).toEqual(before);
    const damaged = await rewrite((files) => {
      const name = Object.keys(files).find((n) => n.endsWith(".png"));
      if (!name || !files[name]) throw Error("fixture");
      files[name] = files[name].slice(0, 30);
    });
    await expect(parsePackage(damaged)).rejects.toThrow("PNG");
  });
  it("conflicts rollback complete import and cancellation does not modify evidence", async () => {
    const p = await parsePackage(fixture());
    await db.importParsed(p);
    const before = await db.all("snapshots");
    const altered = structuredClone(p);
    const m = altered.missions[19];
    if (!m) throw Error("fixture");
    m.title = "conflict";
    await expect(db.importParsed(altered)).rejects.toThrow("Conflito");
    expect(await db.all("snapshots")).toEqual(before);
    const c = new AbortController();
    c.abort();
    await expect(db.importParsed(p, "local", c.signal)).rejects.toThrow();
    expect(await db.all("snapshots")).toEqual(before);
  });
  it("new revisions coexist and old execution remains bound to old snapshot", async () => {
    const p = await parsePackage(fixture());
    await db.importParsed(p);
    const old = (await db.all<db.Snapshot>("snapshots"))[0];
    if (!old) throw Error("fixture");
    const seg = old.mission.segments[0];
    if (!seg) throw Error("fixture");
    const w = await legacyStart(old, seg.id);
    const next = structuredClone(p);
    next.manifest.package_id = "synthetic-new-package";
    next.digest = "a".repeat(64);
    next.missions = next.missions.map((m) => ({
      ...m,
      revision: 2,
      package_id: next.manifest.package_id,
    }));
    expect(await db.importParsed(next)).toBe(20);
    expect((await db.get<db.Work>("executions", w.id))?.snapshot_key).toBe(old.key);
    expect(await db.all("snapshots")).toHaveLength(40);
  });
  it("chunks seq immutable, reopen recover, finalization waits for media; freeze requires new ID", async () => {
    const p = await parsePackage(fixture());
    await db.importParsed(p);
    const s = (await db.all<db.Snapshot>("snapshots"))[0];
    if (!s || !s.mission.segments[0]) throw Error("fixture");
    const w = await legacyStart(s, s.mission.segments[0].id);
    const record = {
      id: "synthetic-video",
      kind: "video" as const,
      file: "media/synthetic-video.webm",
      endpoint: null,
      purpose: "video" as const,
      origin: "app" as const,
      legibility: "unconfirmed" as const,
      media_sync: "monotonic" as const,
    };
    await db.createMedia(w.id, record);
    await db.appendChunk(record.id, 0, new Blob(["abc"]));
    await expect(db.appendChunk(record.id, 0, new Blob(["bad"]))).rejects.toThrow("Sequência");
    await expect(db.finalize(w.id)).rejects.toThrow("gravando");
    await db.closeDb();
    expect(await (await db.mediaBlob(record.id)).text()).toBe("abc");
    await db.interruptMedia(record.id);
    await db.finishMedia(record.id);
    await db.finalize(w.id);
    await expect(db.saveWork(w)).rejects.toThrow("congelada");
    const correction = await legacyStart(s, w.execution.segment_id, w.id);
    expect(correction.id).not.toBe(w.id);
    expect(correction.execution.supersedes_id).toBe(w.id);
  });
  it("B-A starts B, absence exempts alert close-up but not context; mixed preserved in v1 extension", async () => {
    const p = await parsePackage(fixture());
    await db.importParsed(p);
    const s = (await db.all<db.Snapshot>("snapshots"))[0];
    if (!s || !s.mission.segments[0]) throw Error("fixture");
    expect(endpoints(s.mission, s.mission.segments[0]).start).toBe("B");
    const w = await legacyStart(s, s.mission.segments[0].id);
    w.execution.answers = { alert_A: "absent", alert_B: "absent", wetness: "mixed" };
    const pending = pendingEvidence(s.mission, w.execution);
    expect(pending.some((p) => p.request.includes("alert_photo"))).toBe(false);
    expect(pending.find((p) => p.request === "start_context_photo")?.endpoint).toBe("B");
    expect(payloadForVersion(w.execution, 1).answers["wetness"]).toBe("unknown");
    expect(payloadForVersion(w.execution, 1).answers["wetness_detail"]).toBe("mixed");
  });
});
describe("Optional sensors and local transport", () => {
  it("negative altitude retained, absent altitude null, GPS course separate, relative alpha not north", () => {
    const p = {
      timestamp: Date.now(),
      coords: {
        latitude: -22.902,
        longitude: -43.1308,
        accuracy: 3,
        altitude: -12,
        altitudeAccuracy: null,
        heading: 45,
        speed: null,
      },
    } as GeolocationPosition;
    const s = gpsSample(p, 12);
    expect(s.altitude_m).toBe(-12);
    expect(s.altitude_accuracy_m).toBeNull();
    expect(s.gps_heading_deg).toBe(45);
    expect(s.heading_deg).toBeUndefined();
    expect(
      orientationSample(
        { alpha: 15, beta: 80, gamma: 4, absolute: false } as DeviceOrientationEvent,
        0,
      ).heading_deg,
    ).toBeUndefined();
  });
  it("GPS absent or inaccurate never confirms, steps manual distinct and bounded", async () => {
    const p = await parsePackage(fixture());
    const m = p.missions[0],
      s = m?.segments[0];
    if (!m || !s) throw Error("fixture");
    expect(proximity(null, m, s, true)).toBe("sem GPS");
    const sample = gpsSample(
      {
        timestamp: Date.now(),
        coords: {
          latitude: -22.902,
          longitude: -43.1308,
          accuracy: 80,
          altitude: null,
          altitudeAccuracy: null,
          heading: null,
          speed: null,
        },
      } as GeolocationPosition,
      0,
    );
    expect(proximity(sample, m, s, true)).toBe("precisão insuficiente");
    expect(sample.altitude_m).toBeNull();
    const manual = manualSteps(
      initialSensors("test"),
      50,
      "2026-11-05T10:00:00Z",
      "2026-11-05T10:01:00Z",
    );
    expect(manual.steps).toMatchObject({ total: 50, source: "manual", quality: "reported" });
    expect(() => manualSteps(manual, -1, "", "")).toThrow();
  });
  it("all absent or denied sensors do not block execution", async () => {
    vi.stubGlobal("isSecureContext", true);
    vi.stubGlobal("navigator", {
      geolocation: {
        watchPosition: (_ok: unknown, fail: (e: { code: number; message: string }) => void) => {
          fail({ code: 1, message: "denied" });
          return 1;
        },
      },
    });
    const session = new SensorSession("test");
    await session.requestGPS();
    await session.requestOrientation();
    await session.requestMotion();
    expect(session.data.availability.gps.status).toBe("denied");
    expect(session.data.availability.compass.status).toBe("unavailable");
    expect(session.data.availability.steps.status).toBe("unavailable");
    const p = await parsePackage(fixture());
    await db.importParsed(p);
    const s = (await db.all<db.Snapshot>("snapshots"))[0];
    if (!s || !s.mission.segments[0]) throw Error("fixture");
    const w = await legacyStart(s, s.mission.segments[0].id);
    w.sensors = session.data;
    await db.saveWork(w);
    await db.finalize(w.id);
    expect((await db.get<db.Work>("executions", w.id))?.state).toBe("finalized");
  });
  it("mailto uses encoded fields, no implicit attachment and rejects private/blob links", () => {
    const uri = mailto("contact@example.invalid", "A/B", "execution:123", "Resumo & revisão");
    expect(uri).toContain("ricardo.c.carrano%40gmail.com");
    expect(decodeURIComponent(uri)).toContain("Anexarei o ZIP salvo manualmente");
    expect(uri).not.toMatch(/(?:attach|attachment)=/);
    for (const link of [
      "blob:https://example.com/id",
      "https://127.0.0.1/x",
      "https://user:secret@example.com",
    ])
      expect(() => safeLink(link)).toThrow();
    expect(safeLink("https://example.com/result.zip")).toBe("https://example.com/result.zip");
  });
  it("repository disabled makes no requests and signed download GET has no JWT, validates identity/hash/cancel", async () => {
    const fetcher = vi.fn();
    await expect(new Repository(repositoryConfig, fetcher).list()).rejects.toThrow("indisponível");
    expect(fetcher).not.toHaveBeenCalled();
    const bytes = fixture(),
      release = {
        id: "test",
        project_id: "synthetic-tactile-tests",
        team_id: "t",
        package_id: "synthetic-package-v2",
        module_version: 2 as const,
        sha256: hash(bytes),
        bytes: bytes.length,
        mission_count: 20,
        bucket: "tactile-missions-private" as const,
        created_at: "2026-11-05T00:00:00Z",
        title: "Pacote sintético",
        object_path:
          "packages/11111111-1111-4111-8111-111111111111/22222222-2222-4222-8222-222222222222.zip",
      };
    const mock = vi.fn(async (_url: unknown, init?: RequestInit) => {
      expect(init?.headers).toBeUndefined();
      expect(init?.redirect).toBe("error");
      return new Response(bytes);
    }) as typeof fetch;
    expect(
      (
        await downloadRelease(
          release,
          "https://test-project.supabase.co/storage/v1/object/sign/tactile-missions-private/packages/11111111-1111-4111-8111-111111111111/22222222-2222-4222-8222-222222222222.zip",
          "https://test-project.supabase.co",
          new AbortController().signal,
          () => {},
          mock,
        )
      ).missions,
    ).toHaveLength(20);
    await expect(
      downloadRelease(
        { ...release, sha256: "0".repeat(64) },
        "https://test-project.supabase.co/storage/v1/object/sign/tactile-missions-private/packages/11111111-1111-4111-8111-111111111111/22222222-2222-4222-8222-222222222222.zip",
        "https://test-project.supabase.co",
        new AbortController().signal,
        () => {},
        mock,
      ),
    ).rejects.toThrow("Hash");
    await expect(
      downloadRelease(
        release,
        "https://evil.example/storage/v1/object/sign/tactile-missions-private/test.zip",
        "https://test-project.supabase.co",
        new AbortController().signal,
        () => {},
        mock,
      ),
    ).rejects.toThrow("confiável");
  });
});

/** These exchange/integrity scenarios predate the complete-only presentation flow. */
async function legacyStart(...args: Parameters<typeof db.start>) {
  const w = await db.start(...args);
  delete w.complete_flow;
  await db.write("executions", w);
  return w;
}

