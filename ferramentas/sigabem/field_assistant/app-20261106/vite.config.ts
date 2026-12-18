// @lovable.dev/vite-tanstack-config already includes the following — do NOT add them manually
// or the app will break with duplicate plugins:
//   - TanStack devtools (dev-only, first), tanstackStart, viteReact, tailwindcss, tsConfigPaths,
//     nitro (build-only using cloudflare as a default target), VITE_* env injection, @ path alias,
//     React/TanStack dedupe, error logger plugins, and sandbox detection (port/host/strictPort).
// You can pass additional config via defineConfig({ vite: { ... }, etc... }) if needed.
import { defineConfig } from "@lovable.dev/vite-tanstack-config";
import { VitePWA } from "vite-plugin-pwa";
import { buildInfoPlugin } from "./build-info.config";

export default defineConfig({
  // Pin local Nitro output to the same client directory used by Lovable and Workbox.
  nitro: {
    output: { dir: "dist", serverDir: "dist/server", publicDir: "dist/client" },
  },
  tanstackStart: {
    // Redirect TanStack Start's bundled server entry to src/server.ts (our SSR error wrapper).
    // nitro/vite builds from this
    server: { entry: "server" },
  },
  vite: {
    plugins: [
      VitePWA({
        strategies: "generateSW",
        registerType: "autoUpdate",
        injectRegister: null,
        filename: "sw.js",
        outDir: "dist/client",
        manifestFilename: "manifest.webmanifest",
        devOptions: { enabled: false },
        includeAssets: ["favicon.png", "icons/*.png"],
        manifest: {
          name: "Assistente de Campo — Gragoatá",
          short_name: "Assistente",
          description: "Coleta de campo offline para o mapa de acessibilidade da UFF.",
          lang: "pt-BR",
          start_url: "/",
          scope: "/",
          display: "standalone",
          orientation: "any",
          background_color: "#f6f0e1",
          theme_color: "#1f5c63",
          icons: [
            { src: "/icons/icon-192.png", sizes: "192x192", type: "image/png" },
            { src: "/icons/icon-512.png", sizes: "512x512", type: "image/png" },
            { src: "/icons/maskable-512.png", sizes: "512x512", type: "image/png", purpose: "maskable" },
          ],
        },
        workbox: {
          globDirectory: "dist/client",
          globPatterns: ["**/*.{js,css,png,jpg,svg,woff,woff2,webmanifest,ico}"],
          maximumFileSizeToCacheInBytes: 8 * 1024 * 1024,
          navigateFallback: null,
          cleanupOutdatedCaches: true,
          clientsClaim: true,
          skipWaiting: true,
          runtimeCaching: [
            {
              urlPattern: ({ request, url }) => request.mode === "navigate" && !url.pathname.startsWith("/~oauth"),
              handler: "NetworkFirst",
              options: { cacheName: "gc-pages", networkTimeoutSeconds: 4 },
            },
          ],
        },
      }),
      buildInfoPlugin(),
    ],
  },
});

