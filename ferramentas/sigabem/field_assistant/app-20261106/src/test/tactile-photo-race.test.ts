// @vitest-environment node
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { Capture } from "../lib/tactile/capture";
import type { SensorSession } from "../lib/tactile/sensors";
const spies = vi.hoisted(() => ({ get: vi.fn(), create: vi.fn(), append: vi.fn(), finish: vi.fn(), interrupt: vi.fn() }));
vi.mock("../lib/tactile/db", () => ({ get: spies.get, createMedia: spies.create, appendChunk: spies.append, finishMedia: spies.finish, interruptMedia: spies.interrupt }));
const photo = new Blob([new Uint8Array([255, 216, 255])]);
class Recorder {
  static isTypeSupported() { return true; }
  state = "inactive";
  onstop?: () => void;
  start() { this.state = "recording"; }
  stop() { this.state = "inactive"; this.onstop?.(); }
}
function session() { return { event: vi.fn(), gap: vi.fn(), begin: vi.fn(), end: vi.fn() } as unknown as SensorSession; }
function capture() {
  const c = new Capture("execution", session(), vi.fn());
  c.stream = { active: true, getVideoTracks: () => [{ getSettings: () => ({}) }], getTracks: () => [] } as unknown as MediaStream;
  return c;
}
beforeEach(() => {
  vi.stubGlobal("MediaRecorder", Recorder);
  vi.stubGlobal("document", { addEventListener: vi.fn(), removeEventListener: vi.fn() });
  vi.stubGlobal("navigator", {});
  spies.get.mockResolvedValue({ state: "draft", execution: { direction: "B-A" } });
  spies.create.mockResolvedValue(undefined); spies.append.mockResolvedValue(undefined); spies.finish.mockResolvedValue(undefined);
  vi.stubGlobal("createImageBitmap", async () => ({ width: 2, height: 2, close() {} }));
  vi.stubGlobal("window", { ImageCapture: class { takePhoto() { return Promise.resolve(photo); } } });
});
afterEach(() => { vi.useRealTimers(); vi.clearAllMocks(); vi.unstubAllGlobals(); });
it("persists original simultaneous photo independently as detail_photo", async () => {
  const c = capture(); expect(c.simultaneousPhoto).toBe(true); const id = await c.photo(null, "occurrence");
  expect(spies.create).toHaveBeenCalledWith("execution", expect.objectContaining({ id, kind: "detail_photo", endpoint: null, origin: "app", legibility: "unconfirmed" }));
  expect(spies.append).toHaveBeenCalledWith(id, 0, expect.any(Blob)); expect(spies.finish).toHaveBeenCalledWith(id, {}, expect.stringMatching(/^[0-9a-f]{64}$/));
});
it("unsupported never fabricates a photo", async () => {
  vi.stubGlobal("window", {}); const c = capture(); expect(c.simultaneousPhoto).toBe(false);
  await expect(c.photo("A", "occurrence")).rejects.toThrow("indisponível"); expect(spies.create).not.toHaveBeenCalled();
});
it("rejection preserves recorder and creates no fake media", async () => {
  vi.stubGlobal("window", { ImageCapture: class { takePhoto() { return Promise.reject(Error("sensor refused")); } } });
  const c = capture(); const recorder = { state: "recording", stop: vi.fn() }; c.recorder = recorder as unknown as MediaRecorder;
  await expect(c.photo("A", "occurrence")).rejects.toThrow("sensor refused"); expect(recorder.stop).not.toHaveBeenCalled(); expect(spies.create).not.toHaveBeenCalled();
});
it("photo pending never prevents stop from persisting the clip", async () => {
  let resolvePhoto: ((b: Blob) => void) | undefined;
  vi.stubGlobal("window", { ImageCapture: class { takePhoto() { return new Promise<Blob>(resolve => { resolvePhoto = resolve; }); } } });
  const c = capture(); await c.start(); const clip = c.mediaId;
  const pending = c.photo("A", "occurrence"); await c.stop();
  expect(spies.finish).toHaveBeenCalledWith(clip, expect.objectContaining({ duration_s: expect.any(Number) }));
  resolvePhoto?.(photo); await pending; expect(spies.finish).toHaveBeenCalledTimes(2);
});
it("timeout ignores later photo and keeps originals unmodified", async () => {
  vi.useFakeTimers(); let resolvePhoto: ((b: Blob) => void) | undefined;
  vi.stubGlobal("window", { ImageCapture: class { takePhoto() { return new Promise<Blob>(resolve => { resolvePhoto = resolve; }); } } });
  const pending = capture().photo("A", "occurrence"); const rejected = expect(pending).rejects.toThrow("não respondeu");
  await vi.advanceTimersByTimeAsync(12000); await rejected; resolvePhoto?.(photo); await Promise.resolve(); expect(spies.create).not.toHaveBeenCalled();
});
it("late photo cannot write when execution freezes during capture", async () => {
  let resolvePhoto: ((b: Blob) => void) | undefined;
  vi.stubGlobal("window", { ImageCapture: class { takePhoto() { return new Promise<Blob>(resolve => { resolvePhoto = resolve; }); } } });
  const pending = capture().photo("A", "occurrence"); spies.get.mockResolvedValue({ state: "finalized" }); resolvePhoto?.(photo);
  await expect(pending).rejects.toThrow("congelada"); expect(spies.create).not.toHaveBeenCalled();
});
it("stop persistence rejection remains a failure and preserves interrupted clip", async () => {
  spies.finish.mockRejectedValueOnce(Error("storage rejected")); const c = capture(); await c.start(); const clip = c.mediaId;
  await expect(c.stop()).rejects.toThrow("storage rejected"); expect(spies.interrupt).toHaveBeenCalledWith(clip);
});
