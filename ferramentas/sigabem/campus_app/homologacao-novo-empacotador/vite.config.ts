// @lovable.dev/vite-tanstack-config already includes the following — do NOT add them manually
// or the app will break with duplicate plugins:
//   - TanStack devtools (dev-only, first), tanstackStart, viteReact, tailwindcss, tsConfigPaths,
//     nitro (build-only using cloudflare as a default target), VITE_* env injection, @ path alias,
//     React/TanStack dedupe, error logger plugins, and sandbox detection (port/host/strictPort).
// You can pass additional config via defineConfig({ vite: { ... }, etc... }) if needed.
import { defineConfig } from "@lovable.dev/vite-tanstack-config";
import { VitePWA } from "vite-plugin-pwa";
import { mkdir, readFile, writeFile } from "node:fs/promises";
import { resolve, relative } from "node:path";
import type { Plugin } from "vite";
import { assertPrecache, clientPublicDirectory, requiredPrecacheFiles, verifyWorkerOutput } from "./scripts/pwa-output";
import { withEarliestHomologationCsp } from "./src/lib/homologation-html";

let publicDirectory: string | undefined;
let requiredFiles: string[] = [];
let precacheCount = 0;

const pwa = VitePWA({
        strategies: "generateSW",
        registerType: "autoUpdate",
        injectRegister: null,
        devOptions: { enabled: false },
        filename: "sw.js",
        manifest: false,
        integration: {
          configureOptions(config, options) {
            const client = config.environments['client'];
            options.outDir = clientPublicDirectory(config.root, client?.build.outDir ?? config.build.outDir);
          },
          beforeBuildServiceWorker(options) {
            if (!publicDirectory || !requiredFiles.length) throw new Error("PWA: final client output was not validated.");
            options.outDir = publicDirectory;
            options.workbox.globDirectory = publicDirectory;
            options.workbox.swDest = resolve(publicDirectory, "sw.js");
          },
        },
        workbox: {
          navigateFallback: null,
           globPatterns: ["**/*.{js,css,png,ico,webmanifest,svg,woff2,ttf,txt}", "_shell.html"],
          maximumFileSizeToCacheInBytes: 5 * 1024 * 1024,
          manifestTransforms: [async (entries) => {
            assertPrecache(entries, requiredFiles);
            precacheCount = entries.length;
            return { manifest: entries, warnings: [] };
          }],
          runtimeCaching: [
            {
               urlPattern: ({ request, url, sameOrigin }) => sameOrigin && request.mode === "navigate" && /^(?:\/(?:mapa|mapas\/selecionar|mapas\/carregar|mapas\/repositorio|preferencias|preferencias-trajeto|percurso|audio|orientacao|pontos|rotas|ajuda|homologacao\/candidatos|anotacoes|anotacoes\/editar|repositorio\/publicar)?\/?|\/rota\/[^/]+\/?|\/_shell\.html)$/.test(url.pathname),
              handler: "NetworkFirst",
               options: { cacheName: "pages", networkTimeoutSeconds: 4, expiration: { maxEntries: 50 }, precacheFallback: { fallbackURL: "/_shell.html" } },
            },
            {
               urlPattern: ({ url, sameOrigin }) => sameOrigin && /\/assets\/[^/]+-[\w-]+\.[^/]+$/.test(url.pathname),
              handler: "CacheFirst",
              options: { cacheName: "assets" },
            },
          ],
        },
});

// TanStack emits the SPA shell after environment closeBundle hooks.
const offlineShellWorker: Plugin = {
  name: "campus-offline-shell-worker",
  apply: "build",
  enforce: "post",
  configResolved() {
    const workerBuild = pwa.find((plugin) => plugin.name === "vite-plugin-pwa:build");
    if (!workerBuild) throw new Error("PWA build plugin unavailable");
    delete workerBuild.closeBundle;
  },
  buildApp: {
    order: "post",
    async handler(builder) {
      const client = builder.environments['client'];
      if (!client) throw new Error("PWA: client build environment missing.");
      publicDirectory = clientPublicDirectory(builder.config.root, client.config.build.outDir);
      const shellPath = resolve(publicDirectory, "_shell.html");
      await writeFile(shellPath, withEarliestHomologationCsp(await readFile(shellPath, "utf8")));
      requiredFiles = await requiredPrecacheFiles(publicDirectory, client.config.build.assetsDir);
      const staticFiles = ["manifest.webmanifest", "favicon.ico", "brand/sigabem-horizontal-inversa.svg", "brand/sigabem-horizontal.svg", "brand/sigabem-simbolo.svg", ...["icon-192.png", "icon-512.png", "icon-maskable-192.png", "icon-maskable-512.png", "apple-touch-icon.png", "favicon.svg", "favicon-16.png", "favicon-32.png", "favicon-48.png"].map(f => `icons/${f}`), "fonts/Atkinson-Hyperlegible-Next-LICENSE.txt", ...[400, 600, 700, 800].map(w => `fonts/Atkinson-Hyperlegible-Next-${w}.ttf`)];
      staticFiles.push("brand/sigabem-abertura.svg");
      const { stat } = await import("node:fs/promises");
      for (const file of staticFiles) {
        if (!(await stat(resolve(publicDirectory, file))).size) throw new Error(`PWA: required static asset empty: ${file}`);
      }
      requiredFiles.push(...staticFiles);
      const api = pwa.find((plugin) => plugin.name === "vite-plugin-pwa")?.api;
      if (!api) throw new Error("PWA generation API unavailable");
      await api.generateSW();
      if (!precacheCount) throw new Error("PWA: generation completed without a validated precache.");
      await verifyWorkerOutput(publicDirectory);
      await mkdir(resolve(builder.config.root, ".lovable"), { recursive: true });
      await writeFile(resolve(builder.config.root, ".lovable/pwa-output.json"), JSON.stringify({
        publicDir: relative(builder.config.root, publicDirectory).replaceAll("\\", "/"),
        shell: "_shell.html", precacheCount, requiredFiles,
      }, null, 2));
      console.info(`PWA: verified ${precacheCount} entries in ${publicDirectory}`);
    },
  },
};

export default defineConfig({
  tanstackStart: {
    server: { entry: "server" },
    spa: { enabled: true },
    prerender: { autoStaticPathsDiscovery: false, crawlLinks: false },
  },
  vite: { plugins: [pwa, offlineShellWorker] },
});

