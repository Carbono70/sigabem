// @vitest-environment node
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { Capture } from "../lib/tactile/capture";
import type { SensorSession } from "../lib/tactile/sensors";
const getUserMedia = vi.fn();
function stream() {
  const stop = vi.fn();
  const track = { stop, addEventListener: vi.fn(), removeEventListener: vi.fn() };
  return { stop, value: { active: true, getTracks: () => [track] } as unknown as MediaStream };
}
const video = () => ({ srcObject: null, play: vi.fn(async () => {}) }) as unknown as HTMLVideoElement;
const capture = () => new Capture("synthetic", { gap: vi.fn() } as unknown as SensorSession, vi.fn());
beforeEach(() => { vi.stubGlobal("isSecureContext", true); vi.stubGlobal("navigator", { mediaDevices: { getUserMedia } }); });
afterEach(() => { vi.resetAllMocks(); vi.unstubAllGlobals(); });
it.each(["close", "dispose"])("stops late permission stream after %s without attaching", async action => {
  let resolve: ((s: MediaStream) => void) | undefined;
  getUserMedia.mockImplementation(() => new Promise<MediaStream>(r => { resolve = r; }));
  const c = capture(), v = video(), s = stream();
  const request = c.preview(v);
  if (action === "close") c.closePreview(); else c.dispose();
  resolve?.(s.value); await request;
  expect(s.stop).toHaveBeenCalledOnce(); expect(v.srcObject).toBeNull(); expect(c.stream).toBeNull();
});
it("serializes reopen while old permission is pending and shares one current stream", async () => {
  let resolve: ((s: MediaStream) => void) | undefined;
  const old = stream(), fresh = stream();
  getUserMedia.mockImplementationOnce(() => new Promise<MediaStream>(r => { resolve = r; })).mockResolvedValue(fresh.value);
  const c = capture(), first = c.preview(video()); c.closePreview();
  const v = video(), a = c.preview(v), b = c.preview(v);
  expect(getUserMedia).toHaveBeenCalledOnce(); resolve?.(old.value);
  await Promise.all([first, a, b]);
  expect(old.stop).toHaveBeenCalledOnce(); expect(getUserMedia).toHaveBeenCalledTimes(2);
  expect(c.stream).toBe(fresh.value); expect(v.srcObject).toBe(fresh.value);
  c.closePreview(); expect(fresh.stop).toHaveBeenCalledOnce();
});
it("permission rejection does not loop and can explicitly retry", async () => {
  getUserMedia.mockRejectedValueOnce(Error("Permission denied")).mockResolvedValue(stream().value);
  const c = capture(); await expect(c.preview(video())).rejects.toThrow("Permission denied");
  expect(getUserMedia).toHaveBeenCalledOnce(); await c.preview(video()); expect(getUserMedia).toHaveBeenCalledTimes(2);
});
it("failed playback releases stream and recording cannot be closed by toggle", async () => {
  const s = stream(); getUserMedia.mockResolvedValue(s.value);
  const c = capture(), v = video(); v.play = vi.fn(async () => { throw Error("gesture required"); });
  await expect(c.preview(v)).rejects.toThrow("gesture required"); expect(s.stop).toHaveBeenCalledOnce(); expect(c.stream).toBeNull();
  c.stream = s.value; c.recorder = { state: "recording" } as MediaRecorder; c.closePreview();
  expect(c.stream).toBe(s.value); expect(s.stop).toHaveBeenCalledOnce();
});
