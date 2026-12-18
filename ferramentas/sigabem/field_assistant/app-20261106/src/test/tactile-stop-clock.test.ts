// @vitest-environment node
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { Capture } from "../lib/tactile/capture";
import { SensorSession } from "../lib/tactile/sensors";

const db = vi.hoisted(() => ({ createMedia: vi.fn(), appendChunk: vi.fn(), finishMedia: vi.fn(), interruptMedia: vi.fn() }));
vi.mock("../lib/tactile/db", () => db);
class Recorder {
  static instances: Recorder[] = [];
  static isTypeSupported() { return true; }
  state = "inactive";
  ondataavailable?: (event: { data: Blob }) => void;
  onstop?: () => void;
  onerror?: (event: unknown) => void;
  constructor() { Recorder.instances.push(this); }
  start() { this.state = "recording"; }
  stop() { this.state = "inactive"; }
  stopped() { this.onstop?.(); }
  chunk() { this.ondataavailable?.({ data: new Blob(["original video bytes"]) }); }
}
let now = 0;
function deferred() {
  let resolve: () => void = () => {};
  const promise = new Promise<void>(r => { resolve = r; });
  return { promise, resolve };
}
function setup() {
  const sensors = new SensorSession("synthetic");
  const capture = new Capture("synthetic", sensors, vi.fn());
  capture.stream = { getVideoTracks: () => [{ getSettings: () => ({}) }] } as unknown as MediaStream;
  return { capture, sensors };
}
function recorder() {
  const value = Recorder.instances.at(-1);
  if (!value) throw Error("Missing recorder");
  return value;
}
const orientation = { beta: 10, gamma: 2, alpha: 90, absolute: true } as DeviceOrientationEvent;
beforeEach(() => {
  now = 0;
  Recorder.instances = [];
  vi.spyOn(performance, "now").mockImplementation(() => now);
  vi.stubGlobal("MediaRecorder", Recorder);
  vi.stubGlobal("navigator", {});
  vi.stubGlobal("document", { addEventListener: vi.fn(), removeEventListener: vi.fn() });
  db.createMedia.mockResolvedValue(undefined);
  db.appendChunk.mockResolvedValue(undefined);
  db.finishMedia.mockResolvedValue(undefined);
  db.interruptMedia.mockResolvedValue(undefined);
});
afterEach(() => { vi.restoreAllMocks(); vi.resetAllMocks(); vi.unstubAllGlobals(); });

it("explicit STOP freezes duration and sensor endpoint before delayed writes and delayed onstop", async () => {
  const delayed = deferred();
  db.appendChunk.mockReturnValue(delayed.promise);
  const { capture, sensors } = setup();
  now = 100; await capture.start();
  now = 350; sensors.ingestOrientation(orientation);
  recorder().chunk(); await Promise.resolve();
  now = 1100; const stopping = capture.stop();
  expect(sensors.data.events.find(e => e.type === "media_stop")).toMatchObject({ media_t_ms: 1000 });
  now = 2100; recorder().stopped();
  now = 8100; sensors.ingestOrientation(orientation); sensors.event("outside_clip");
  expect(sensors.data.streams[0]?.samples.map(s => s.t_ms)).toEqual([250]);
  expect(sensors.data.events.at(-1)?.media_id).toBeNull();
  expect(db.finishMedia).not.toHaveBeenCalled();
  delayed.resolve(); await stopping;
  expect(db.finishMedia).toHaveBeenCalledWith(capture.mediaId, { duration_s: 1 });
  expect(sensors.data.events.filter(e => e.type === "media_stop")).toHaveLength(1);
});

it("external onstop freezes the observed endpoint before delayed storage and concurrent stop awaits it", async () => {
  const delayed = deferred(); db.appendChunk.mockReturnValue(delayed.promise);
  const { capture, sensors } = setup();
  now = 200; await capture.start(); recorder().chunk(); await Promise.resolve();
  now = 700; recorder().stop(); recorder().stopped();
  const stopping = capture.stop();
  now = 4700; sensors.ingestOrientation(orientation);
  expect(sensors.data.streams[0]?.samples).toEqual([]);
  delayed.resolve(); await stopping;
  expect(db.finishMedia).toHaveBeenCalledWith(capture.mediaId, { duration_s: 0.5 });
  expect(sensors.data.events.filter(e => e.type === "media_stop").map(e => e.media_t_ms)).toEqual([500]);
});

it("concurrent STOP finalizes once, blocks retake during persistence, and next take resets sync and writes", async () => {
  const delayed = deferred(); db.finishMedia.mockReturnValueOnce(delayed.promise);
  const { capture, sensors } = setup();
  now = 100; await capture.start(); const firstId = capture.mediaId;
  recorder().chunk(); await Promise.resolve();
  now = 600; const firstStop = capture.stop(), duplicate = capture.stop(); recorder().stopped();
  await Promise.resolve();
  await expect(capture.start()).rejects.toThrow("ainda sendo guardada");
  now = 5000; delayed.resolve(); await Promise.all([firstStop, duplicate]);
  expect(db.finishMedia).toHaveBeenCalledTimes(1);
  now = 6000; await capture.start(); const secondId = capture.mediaId;
  expect(secondId).not.toBe(firstId);
  now = 6025; sensors.ingestOrientation(orientation); recorder().chunk();
  now = 6200; const secondStop = capture.stop(); recorder().stopped(); await secondStop;
  expect(sensors.data.streams.map(s => ({ id: s.media_id, sync: s.sync, times: s.samples.map(p => p.t_ms) }))).toEqual([
    { id: firstId, sync: "monotonic", times: [] }, { id: secondId, sync: "monotonic", times: [25] },
  ]);
  expect(db.appendChunk.mock.calls.map(call => call.slice(0, 2))).toEqual([[firstId, 0], [secondId, 0]]);
  expect(db.finishMedia.mock.calls).toEqual([[firstId, { duration_s: 0.5 }], [secondId, { duration_s: 0.2 }]]);
});

it("failed persistence keeps the frozen endpoint and cannot poison the next take", async () => {
  const delayed = deferred(); db.appendChunk.mockImplementationOnce(async () => { await delayed.promise; throw Error("quota"); });
  const { capture, sensors } = setup();
  now = 100; await capture.start(); const firstId = capture.mediaId;
  recorder().chunk(); await Promise.resolve();
  now = 400; const stopping = capture.stop(); recorder().stopped();
  now = 8000; delayed.resolve(); await expect(stopping).rejects.toThrow("interrompida");
  expect(db.interruptMedia).toHaveBeenCalledWith(firstId);
  expect(sensors.data.events.find(e => e.type === "media_stop")?.media_t_ms).toBe(300);
  now = 9000; await capture.start(); recorder().chunk();
  now = 9200; const retryStop = capture.stop(); recorder().stopped(); await retryStop;
  expect(db.finishMedia).toHaveBeenCalledOnce();
  expect(db.finishMedia).toHaveBeenCalledWith(capture.mediaId, { duration_s: 0.2 });
});
