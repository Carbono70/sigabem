// @vitest-environment node
import { describe, expect, it, vi } from "vitest";
import { assertCatalogSuccessor, downloadRelease, fetchCatalog, releaseAvailability, validateCatalog, type MapRelease } from "../lib/package/repository";
import { LEGACY_LIMITS as LIMITS, createMemoryStore, parsePackageFile, sha256Hex, verifyStoredPackage } from "../lib/package/importer";
import { createLocalMutationGuard } from "../lib/prototype";
import { syntheticZip } from "./navigation-fixture";

const catalogUrl = "https://distribution.example.test/catalog/v1.json";
async function fixture() {
  const bytes = await syntheticZip();
  const release: MapRelease = { package_id: "synthetic-regression", map_name: "synthetic", package_version: "7", release_sequence: 1, url: "https://distribution.example.test/packages/one.zip", sha256: await sha256Hex(bytes), bytes: bytes.length, publication_status: "lab", description: "" };
  const fetcher = vi.fn<typeof fetch>(async () => new Response(bytes));
  return { bytes, release, fetcher };
}
describe("verified repository transfer", () => {
  it("downloads only on request, checks hash/audio and stores receipt without sending credentials", async () => {
    const { release, fetcher } = await fixture();
    expect(fetcher).not.toHaveBeenCalled();
    const p = await downloadRelease(release, catalogUrl, { fetcher });
    expect(p.audioVerifiedCount).toBe(1); expect(p.distribution).toMatchObject({ release_sequence: 1, sha256: release.sha256, bytes: release.bytes });
    expect(fetcher.mock.calls[0]?.[1]).toMatchObject({ cache: "no-store", credentials: "omit", referrerPolicy: "no-referrer" });
    await verifyStoredPackage(p);
  });
  it("checks complete hash before ZIP parser", async () => {
    const { release, fetcher } = await fixture();
    await expect(downloadRelease({ ...release, sha256: "0".repeat(64) }, catalogUrl, { fetcher })).rejects.toThrow("SHA-256");
  });
  it("rejects fewer bytes than the declared count", async () => {
    const { release, fetcher } = await fixture();
    await expect(downloadRelease({ ...release, bytes: release.bytes + 1 }, catalogUrl, { fetcher })).rejects.toThrow("Tamanho");
  });
  it("enforces 50MB catalog cap", async () => {
    const { release } = await fixture();
    expect(() => validateCatalog({ schema_version: 1, maps: [{ ...release, bytes: 50 * 1024 * 1024 + 1 }] })).toThrow();
    expect(LIMITS.maxCompressedBytes).toBe(50 * 1024 * 1024);
  });
  it("enforces stream cap with no Content-Length", async () => {
    const { release, bytes } = await fixture();
    const fetcher = vi.fn<typeof fetch>(async () => new Response(new ReadableStream({ start(c) { c.enqueue(bytes); c.enqueue(new Uint8Array(1)); c.close(); } })));
    await expect(downloadRelease(release, catalogUrl, { fetcher })).rejects.toThrow("limite");
  });
  it.each(["package_id", "package_version", "publication_status", "map_name"] as const)("rejects different manifest %s", async key => {
    const { release, fetcher } = await fixture();
    await expect(downloadRelease({ ...release, [key]: "different" }, catalogUrl, { fetcher })).rejects.toThrow("Identidade");
  });
  it("rejects a corrupt ZIP even with matching outer hash", async () => {
    const bytes = new Uint8Array([0x50, 0x4b, 3, 4, 0, 0]); const { release } = await fixture();
    await expect(downloadRelease({ ...release, bytes: bytes.length, sha256: await sha256Hex(bytes) }, catalogUrl, { fetcher: async () => new Response(bytes) })).rejects.toThrow(/ZIP|manifest/);
  });
  it("fails on timeout including a stalled body", async () => {
    const { release } = await fixture();
    await expect(downloadRelease(release, catalogUrl, { timeoutMs: 10, fetcher: async () => new Response(new ReadableStream({ start() {} })) })).rejects.toThrow("Tempo");
  });
  it("offline never asks to end a session", async () => {
    const { release } = await fixture(); const confirm = vi.fn(); const commit = vi.fn();
    await expect(createLocalMutationGuard().run(() => downloadRelease(release, catalogUrl, { fetcher: async () => { throw new TypeError("offline"); } }), () => true, confirm, () => {}, commit)).rejects.toThrow("Sem conexão");
    expect(confirm).not.toHaveBeenCalled(); expect(commit).not.toHaveBeenCalled();
  });
  it("cancellation keeps map and session before consent", async () => {
    const { release, bytes } = await fixture(); const store = createMemoryStore(); const old = await parsePackageFile("old.zip", bytes); await store.commit(old);
    const controller = new AbortController(); const confirm = vi.fn(); let active = true;
    const pending = createLocalMutationGuard().run(() => downloadRelease(release, catalogUrl, { signal: controller.signal, fetcher: async () => new Response(new ReadableStream({ start() {} })) }), () => active, confirm, () => { active = false; }, p => store.commit(p));
    controller.abort(); await expect(pending).rejects.toThrow("cancelado");
    expect(confirm).not.toHaveBeenCalled(); expect(active).toBe(true); expect(await store.getActive()).toBe(old);
  });
  it("cancel consent keeps both slots; accept keeps backup and can restore offline", async () => {
    const { release, bytes, fetcher } = await fixture(); const store = createMemoryStore(); const old = await parsePackageFile("old.zip", bytes); await store.commit(old);
    const guard = createLocalMutationGuard(); let active = true;
    const prepare = () => downloadRelease(release, catalogUrl, { fetcher });
    expect(await guard.run(prepare, () => active, async () => false, () => { active = false; }, p => store.commit(p))).toBeNull();
    expect(active).toBe(true); expect(await store.getActive()).toBe(old); expect(await store.getPrevious()).toBeNull();
    await guard.run(prepare, () => active, async () => true, () => { active = false; }, p => store.commit(p));
    expect(active).toBe(false); expect((await store.getActive())?.distribution?.release_sequence).toBe(1); expect(await store.getPrevious()).toBe(old);
    await store.restorePrevious(); expect(await store.getActive()).toBe(old);
    const backup = await store.getPrevious(); if (!backup) throw new Error("backup missing"); await verifyStoredPackage(backup);
  });
  it("reads catalog fresh and never accepts invalid HTTPS or duplicates", async () => {
    const { release } = await fixture(); const fetcher = vi.fn<typeof fetch>(async () => Response.json({ schema_version: 1, maps: [release] }));
    expect((await fetchCatalog(catalogUrl, { fetcher })).maps).toHaveLength(1);
    expect(fetcher.mock.calls[0]?.[1]).toMatchObject({ cache: "no-store", credentials: "omit" });
    expect(() => validateCatalog({ schema_version: 1, maps: [{ ...release, url: "http://localhost/file.zip" }] })).toThrow();
    expect(() => validateCatalog({ schema_version: 1, maps: [release, release] })).toThrow("duplicado");
  });
});
describe("honest update comparisons", () => {
  it("rejects catalog rollback and same-version changed hash/status/bytes", async () => {
    const { release } = await fixture(); const previous = { schema_version: 1 as const, maps: [{ ...release, release_sequence: 2 }] };
    expect(() => assertCatalogSuccessor(previous, { schema_version: 1, maps: [release] })).toThrow();
    for (const change of [{ sha256: "a".repeat(64) }, { bytes: release.bytes + 1 }, { publication_status: "approved" }]) {
      expect(() => assertCatalogSuccessor(previous, { schema_version: 1, maps: [{ ...previous.maps[0], ...release, release_sequence: 3, ...change }] })).toThrow();
    }
    expect(() => assertCatalogSuccessor(previous, { schema_version: 1, maps: [{ ...release, package_version: "next", sha256: "a".repeat(64), release_sequence: 3 }] })).not.toThrow();
  });
  it("same version has no new version; unknown suffix isn't newer; numeric 10 beats 9", async () => {
    const { release, bytes } = await fixture(); const p = await parsePackageFile("local.zip", bytes);
    expect(releaseAvailability(p, release, catalogUrl)).toBe("same");
    expect(releaseAvailability(p, { ...release, package_version: "0.4.2237-1" }, catalogUrl)).toBe("unknown");
    p.manifest.package_version = "0.9";
    expect(releaseAvailability(p, { ...release, package_version: "0.10" }, catalogUrl)).toBe("newer");
    expect(releaseAvailability(p, { ...release, package_version: "0.8" }, catalogUrl)).toBe("older");
  });
  it("monotonic saved sequence, not lexical version, decides updates and conflicts", async () => {
    const { release, fetcher } = await fixture(); const p = await downloadRelease(release, catalogUrl, { fetcher });
    expect(releaseAvailability(p, { ...release, package_version: "1", sha256: "a".repeat(64), release_sequence: 2 }, catalogUrl)).toBe("newer");
    expect(releaseAvailability(p, { ...release, sha256: "a".repeat(64) }, catalogUrl)).toBe("conflict");
    expect(releaseAvailability(p, { ...release, package_version: "8", sha256: "a".repeat(64) }, catalogUrl)).toBe("conflict");
    expect(releaseAvailability(p, { ...release, package_id: "other" }, catalogUrl)).toBe("different");
  });
});
