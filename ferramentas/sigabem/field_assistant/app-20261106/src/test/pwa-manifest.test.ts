// @vitest-environment node
import { describe, expect, it, vi } from "vitest";
vi.mock("@lovable.dev/vite-tanstack-config", () => ({ defineConfig: (config: unknown) => config }));
vi.mock("vite-plugin-pwa", () => ({ VitePWA: (config: unknown) => config }));
import config from "../../vite.config";

describe("PWA manifest and portable output", () => {
  const options = config as unknown as {
    nitro: { output: { publicDir: string } };
    vite: { plugins: { manifest: { orientation: string }; outDir: string; workbox: { globDirectory: string; globPatterns: string[] }; injectRegister: null; devOptions: { enabled: boolean } }[] };
  };
  const pwa = options.vite.plugins[0];
  it("allows installed filming in either orientation", () => {
    expect(pwa?.manifest.orientation).toBe("any");
  });
  it("pins local and Lovable client assets to the actual precache destination", () => {
    expect(options.nitro.output.publicDir).toBe("dist/client");
    expect(pwa?.outDir).toBe(options.nitro.output.publicDir);
    expect(pwa?.workbox.globDirectory).toBe(options.nitro.output.publicDir);
    expect(pwa?.workbox.globPatterns).toContain("**/*.{js,css,png,jpg,svg,woff,woff2,webmanifest,ico}");
  });
  it("preserves guarded registration with no automatic or development worker", () => {
    expect(pwa?.injectRegister).toBeNull();
    expect(pwa?.devOptions.enabled).toBe(false);
  });
});
