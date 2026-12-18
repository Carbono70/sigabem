// @vitest-environment node
import { readFileSync } from "node:fs";
import { describe, expect, it, vi } from "vitest";
import { DraftPersistence } from "../lib/tactile/draft-persistence";
import { walkingAlert } from "../lib/tactile/presentation";
import { parsePackage, type Execution } from "../lib/tactile/contract";
import { distanceToSegment, gpsSample, proximity } from "../lib/tactile/sensors";
const fixture = () => parsePackage(new Uint8Array(readFileSync("tests/fixtures/tactile/missions-profile-2.zip")));
describe("Tactile UI state rules", () => {
  it.each(["A-B", "B-A"] as const)("alerts follow walking endpoints %s instead of stale geometric answers", async (direction) => {
    const mission = (await fixture()).missions[0]; if (!mission) throw Error("fixture");
    const execution = { direction, answers: { start_alert: "absent", end_alert: "unknown", alert_A: "present", alert_B: "present" } } as unknown as Execution;
    expect(walkingAlert(mission, execution, direction === "B-A" ? "B" : "A")).toBe("absent");
    expect(walkingAlert(mission, execution, direction === "B-A" ? "A" : "B")).toBe("unknown");
    expect(walkingAlert(mission, { ...execution, answers: {} }, "A")).toBe("unknown");
  });
  it("a failed save blocks finalization until explicit retry and preserves latest edits", async () => {
    const write = vi.fn().mockRejectedValueOnce(Error("Quota cheia")).mockResolvedValue(undefined);
    const changed = vi.fn(), freeze = vi.fn();
    const queue = new DraftPersistence(write, changed);
    expect(await queue.save({ note: "primeira alteração" })).toBe(false);
    expect(await queue.save({ note: "mais recente" })).toBe(false);
    await expect((async () => { await queue.requireSaved(); freeze(); })()).rejects.toThrow("não salvas");
    expect(freeze).not.toHaveBeenCalled();
    expect(write).toHaveBeenCalledTimes(1);
    expect(changed).toHaveBeenCalledWith("Quota cheia");
    expect(await queue.retry({ note: "mais recente" })).toBe(true);
    await queue.requireSaved(); freeze();
    expect(write).toHaveBeenLastCalledWith({ note: "mais recente" });
    expect(freeze).toHaveBeenCalledOnce();
  });
  it("a failure in the final save cannot freeze previous stored data", async () => {
    const queue = new DraftPersistence(vi.fn().mockResolvedValueOnce(undefined).mockRejectedValueOnce(Error("Erro disco")), () => {});
    expect(await queue.save("old")).toBe(true);
    const finalize = vi.fn();
    const saved = await queue.save("new");
    if (saved) { await queue.requireSaved(); finalize(); }
    expect(finalize).not.toHaveBeenCalled();
    await expect(queue.requireSaved()).rejects.toThrow("não salvas");
  });
  it("during recording distance targets the line, not the starting endpoint", async () => {
    const mission = (await fixture()).missions[0], segment = mission?.segments[0];
    if (!mission || !segment) throw Error("fixture");
    const line = { ...segment, geometry: { ...segment.geometry, coordinates: [[0,0],[0.01,0]] as [number,number][] } };
    const sample = gpsSample({ timestamp: Date.now(), coords: { latitude: 0, longitude: 0.005, accuracy: 2,
      altitude: null, altitudeAccuracy: null, heading: null, speed: null } } as GeolocationPosition, 0);
    expect(distanceToSegment(sample, mission, line, false)).toBe(0);
    expect(distanceToSegment(sample, mission, line, true)).toBeGreaterThan(500);
    expect(proximity(sample, mission, line, false)).toBe("parece próximo");
    expect(distanceToSegment(null, mission, line, false)).toBeNull();
  });
});
