// @vitest-environment node
import { mkdtemp, mkdir, writeFile, rm } from "node:fs/promises";
import { tmpdir } from "node:os";
import { resolve } from "node:path";
import { afterEach, describe, expect, it } from "vitest";
import { clientPublicDirectory, requiredPrecacheFiles, assertPrecache, verifyWorkerOutput } from "../../scripts/pwa-output";

const directories: string[] = [];
async function output(outDir = "dist/client") {
  const root = await mkdtemp(resolve(tmpdir(), "campus-pwa-test-"));
  directories.push(root);
  const directory = clientPublicDirectory(root, outDir);
  await mkdir(resolve(directory, "assets"), { recursive: true });
  await writeFile(resolve(directory, "_shell.html"), '<html><head><link rel="stylesheet" href="/assets/style-synthetic.css"></head><body><script type="module" src="/assets/entry-synthetic.js"></script></body></html>');
  await writeFile(resolve(directory, "assets/entry-synthetic.js"), 'console.log("synthetic test only")');
  await writeFile(resolve(directory, "assets/style-synthetic.css"), "body { margin: 0 }");
  return directory;
}
afterEach(async () => { await Promise.all(directories.splice(0).map((dir) => rm(dir, { recursive: true, force: true }))); });

describe("effective PWA production output", () => {
  it.each(["dist/client", ".output/public"])("generates shell/chunks/SW/Workbox together in %s", async (outDir) => {
    const directory = await output(outDir);
    const required = await requiredPrecacheFiles(directory, "assets");
    const { generateSW } = await import("workbox-build");
    const result = await generateSW({
      globDirectory: directory, swDest: resolve(directory, "sw.js"), globPatterns: ["_shell.html", "assets/*.{js,css}"],
      navigateFallback: null,
      runtimeCaching: [{ urlPattern: ({ request }) => request.mode === "navigate", handler: "NetworkFirst", options: { precacheFallback: { fallbackURL: "/_shell.html" } } }],
      manifestTransforms: [async (entries) => { assertPrecache(entries, required); return { manifest: entries, warnings: [] }; }],
    });
    expect(result.count).toBe(3);
    expect(result.warnings).toEqual([]);
    await verifyWorkerOutput(directory);
  }, 30000);
  it("refuses unresolved client output", () => {
    expect(() => clientPublicDirectory("/synthetic", undefined)).toThrow("build.outDir");
  });
  it("refuses missing shell", async () => {
    const directory = await output();
    await rm(resolve(directory, "_shell.html"));
    await expect(requiredPrecacheFiles(directory, "assets")).rejects.toThrow("shell missing");
  });
  it("refuses empty shell", async () => {
    const directory = await output();
    await writeFile(resolve(directory, "_shell.html"), "");
    await expect(requiredPrecacheFiles(directory, "assets")).rejects.toThrow("shell is empty");
  });
  it("refuses absent chunks", async () => {
    const directory = await output();
    await rm(resolve(directory, "assets"), { recursive: true });
    await expect(requiredPrecacheFiles(directory, "assets")).rejects.toThrow("assets missing");
  });
  it("refuses shell pointing at a missing entry", async () => {
    const directory = await output();
    await writeFile(resolve(directory, "_shell.html"), '<script src="/assets/deleted.js"></script>');
    await expect(requiredPrecacheFiles(directory, "assets")).rejects.toThrow("missing chunk");
  });
  it("refuses zero precache entries", () => {
    expect(() => assertPrecache([], ["_shell.html"])).toThrow("zero entries");
  });
  it("refuses shell excluded from precache", () => {
    expect(() => assertPrecache([{ url: "assets/entry.js" }], ["_shell.html", "assets/entry.js"])).toThrow("_shell.html");
  });
  it("refuses any client chunk excluded from precache", () => {
    expect(() => assertPrecache([{ url: "_shell.html" }], ["_shell.html", "assets/entry.js"])).toThrow("assets/entry.js");
  });
  it("includes local fonts, license and approved icons in a real Workbox precache", async () => {
    const directory = await output();
    await mkdir(resolve(directory,"fonts")); await mkdir(resolve(directory,"icons")); await mkdir(resolve(directory,"brand"));
    const extra = ["fonts/Atkinson-Hyperlegible-Next-400.ttf","fonts/Atkinson-Hyperlegible-Next-600.ttf","fonts/Atkinson-Hyperlegible-Next-700.ttf","fonts/Atkinson-Hyperlegible-Next-800.ttf","fonts/Atkinson-Hyperlegible-Next-LICENSE.txt","icons/icon-192.png","icons/icon-512.png","icons/icon-maskable-192.png","icons/icon-maskable-512.png","brand/sigabem-horizontal-inversa.svg"];
    for(const file of extra) await writeFile(resolve(directory,file),"synthetic binary placeholder for cache test");
    const required = [...await requiredPrecacheFiles(directory,"assets"),...extra];
    const { generateSW } = await import("workbox-build");
    const result = await generateSW({ globDirectory: directory, swDest: resolve(directory,"sw.js"), globPatterns: ["_shell.html","**/*.{js,css,woff2,ttf,txt,png,svg}"], manifestTransforms: [async entries => { assertPrecache(entries,required); return {manifest:entries,warnings:[]}; }] });
    expect(result.count).toBe(13);
  },30000);
});
