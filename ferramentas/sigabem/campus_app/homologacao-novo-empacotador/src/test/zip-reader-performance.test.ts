// @vitest-environment node
import { afterEach, describe, expect, it, vi } from "vitest";
import { zipSync } from "fflate";
import { createImportBudget, inspectZip, readZip } from "../lib/package/zip-reader";

afterEach(() => vi.restoreAllMocks());
describe("budgeted ZIP processing", () => {
  it("schedules nothing below 12ms and resets the budget after yielding", async () => {
    let now = 0;
    vi.spyOn(performance, "now").mockImplementation(() => now);
    const timers = vi.spyOn(globalThis, "setTimeout");
    const checkpoint = createImportBudget();
    for (let i = 0; i < 1666; i++) expect(checkpoint()).toBeUndefined();
    expect(timers).not.toHaveBeenCalled();
    now = 12; await checkpoint();
    expect(timers).toHaveBeenCalledTimes(1);
    now = 23; expect(checkpoint()).toBeUndefined();
    now = 24; await checkpoint();
    expect(timers).toHaveBeenCalledTimes(2);
  });

  it.each([0, 6] as const)("lets a UI task cancel inside a large entry (ZIP level %i)", async level => {
    const data = new Uint8Array(2 * 1024 * 1024);
    // Deterministic incompressible-ish bytes exercise many compressed chunks too.
    let seed = 1;
    for (let i = 0; i < data.length; i++) { seed ^= seed << 13; seed ^= seed >>> 17; seed ^= seed << 5; data[i] = seed & 255; }
    const bytes = zipSync({ "large.bin": data }, { level });
    let now = 0;
    vi.spyOn(performance, "now").mockImplementation(() => (now += 1));
    const controller = new AbortController();
    let uiRan = false, completedEntries = 0;
    const uiTask = new Promise<void>(resolve => setTimeout(() => { uiRan = true; controller.abort(); resolve(); }, 0));
    await expect(readZip(bytes, inspectZip(bytes).entries, () => completedEntries++, controller.signal)).rejects.toMatchObject({ name: "AbortError" });
    await uiTask;
    expect(uiRan).toBe(true);
    expect(completedEntries).toBe(0);
  });

  it("does not schedule one timer per small or empty entry", async () => {
    const files: Record<string, Uint8Array> = {};
    for (let i = 0; i < 1666; i++) files[`f${i}`] = new Uint8Array(i % 2 ? 16 : 0);
    const bytes = zipSync(files, { level: 0 });
    vi.spyOn(performance, "now").mockReturnValue(0);
    const timers = vi.spyOn(globalThis, "setTimeout");
    const decoded = await readZip(bytes, inspectZip(bytes).entries);
    expect(Object.keys(decoded)).toHaveLength(1666);
    expect(decoded["f1"]).toEqual(files["f1"]);
    expect(timers).not.toHaveBeenCalled();
  });

  it("yields during CRC of highly compressed output, before completing the entry", async () => {
    const bytes = zipSync({ "zeros.bin": new Uint8Array(2 * 1024 * 1024) });
    let now = 0;
    vi.spyOn(performance, "now").mockImplementation(() => (now += 1));
    const controller = new AbortController();
    let completedEntries = 0;
    setTimeout(() => controller.abort(), 0);
    await expect(readZip(bytes, inspectZip(bytes).entries, () => completedEntries++, controller.signal)).rejects.toMatchObject({ name: "AbortError" });
    expect(completedEntries).toBe(0);
  });

  it.each([0, 6] as const)("still rejects CRC corruption (ZIP level %i)", async level => {
    const bytes = zipSync({ "crc.bin": new Uint8Array(65536) }, { level });
    const stats = inspectZip(bytes);
    const entry = stats.entries[0]; if (!entry) throw new Error("Missing fixture");
    await expect(readZip(bytes, [{ ...entry, crc: entry.crc ^ 1 }])).rejects.toThrow(/CRC/);
  });

  it("still rejects real inflated bytes beyond the declared size", async () => {
    const bytes = zipSync({ "bomb.bin": new Uint8Array(65536) });
    const entry = inspectZip(bytes).entries[0]; if (!entry) throw new Error("Missing fixture");
    await expect(readZip(bytes, [{ ...entry, size: 1 }])).rejects.toThrow(/ZIP bomb/);
  });
});
