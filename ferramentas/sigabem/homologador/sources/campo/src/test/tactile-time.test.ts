// @vitest-environment node
import { readFileSync } from "node:fs";
import { afterEach, describe, expect, it, vi } from "vitest";
import { parsePackage } from "../lib/tactile/contract";
import { SensorSession } from "../lib/tactile/sensors";
import { telemetryPayload, telemetrySchema } from "../lib/tactile/telemetry";
import { buildArchive } from "../lib/tactile/archive";
import { unzipSync, strFromU8 } from "fflate";
const mission = async () => {
  const m = (await parsePackage(new Uint8Array(readFileSync("tests/fixtures/tactile/missions-profile-2.zip")))).missions[0];
  if (!m) throw Error("fixture");
  return m;
};
afterEach(() => vi.restoreAllMocks());
describe("Execution and clip clocks", () => {
  it("two clips reset relative orientation time without resetting elapsed execution time; ZIP preserves both", async () => {
    let now = 0;
    vi.spyOn(performance, "now").mockImplementation(() => now);
    const session = new SensorSession("two-clips");
    const event = { beta: 10, gamma: 2, alpha: 90, absolute: true } as DeviceOrientationEvent;
    now = 100; session.begin("first");
    now = 150; session.ingestOrientation(event);
    now = 300; session.ingestOrientation(event); session.gap("hidden");
    now = 400; session.end();
    now = 500; session.begin("second");
    now = 525; session.ingestOrientation(event); session.gap("mute");
    now = 650; session.ingestOrientation(event); session.event("occurrence");
    const payload = telemetryPayload(session.data, await mission());
    expect(payload.samples.map((v) => v.media_t_ms)).toEqual([50, 200, 25, 150]);
    const elapsed = payload.samples.map((v) => v.elapsed_ms);
    expect(elapsed.map((v) => v - (elapsed[0] ?? 0))).toEqual([0, 150, 375, 500]);
    expect(session.data.streams.map((s) => s.samples.map((v) => v.t_ms))).toEqual([[50, 200], [25, 150]]);
    const occurrence = (payload["events"] as typeof session.data.events).find((v) => v.type === "occurrence");
    expect(occurrence?.media_t_ms).toBe(150);
    expect(occurrence?.elapsed_ms).toBe(elapsed[3]);
    expect(session.data.streams[1]?.gaps[0]).toMatchObject({ start_media_t_ms: 25, end_media_t_ms: 25,
      start_elapsed_ms: elapsed[2], end_elapsed_ms: elapsed[2] });
    const archive = await buildArchive([{ name: "sensors/two-clips.json", blob: new Blob([JSON.stringify(payload)]) }], { kind: "results" });
    const bytes = unzipSync(new Uint8Array(await archive.blob.arrayBuffer()))["sensors/two-clips.json"];
    const roundtrip = telemetrySchema.parse(JSON.parse(strFromU8(bytes ?? new Uint8Array())));
    expect(roundtrip.samples.map((v) => v.media_t_ms)).toEqual([50, 200, 25, 150]);
    expect(roundtrip.samples.map((v) => v.elapsed_ms)).toEqual(elapsed);
  });
  it("unknown or mixed synchronization never becomes monotonic or exports purported relative clocks", async () => {
    let now = 0; vi.spyOn(performance, "now").mockImplementation(() => now);
    const session = new SensorSession("unknown"); session.begin("clip");
    now = 50; session.ingestOrientation({ beta: 5, gamma: 2 } as DeviceOrientationEvent);
    session.gap("unknown_gap");
    const stream = session.data.streams[0]; if (!stream) throw Error("stream");
    stream.sync = "unknown";
    const payload = telemetryPayload(session.data, await mission());
    expect(payload["sync"]).toBe("unknown");
    expect(payload.samples[0]?.media_t_ms).toBeUndefined();
    expect((payload["events"] as Record<string, unknown>[])[0]?.["media_t_ms"]).toBeUndefined();
    const streams = payload["streams"] as typeof session.data.streams;
    expect(streams[0]?.sync).toBe("unknown");
    expect(streams[0]?.gaps[0]?.start_media_t_ms).toBeUndefined();
    session.end(); now = 100; session.begin("known");
    now = 130; session.ingestOrientation({ beta: 2, gamma: 1 } as DeviceOrientationEvent);
    const mixed = telemetryPayload(session.data, await mission());
    expect(mixed["sync"]).toBe("unknown");
    expect(mixed.samples[1]?.media_t_ms).toBe(30);
  });
});
