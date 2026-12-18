import { createServer } from "node:http";
import { readFile, stat } from "node:fs/promises";
import { resolve, relative, isAbsolute } from "node:path";

// Static-only production validation: no Nitro execution, Cloud or publication.
const report = JSON.parse(await readFile(".lovable/pwa-output.json", "utf8"));
if (!report.precacheCount || !report.publicDir) throw new Error("Run a successful production build first: PWA output report is missing/incomplete.");
const root = resolve(report.publicDir);
for (const name of ["sw.js", ...report.requiredFiles]) await stat(resolve(root, name));
const mime = { ".js": "text/javascript", ".css": "text/css", ".html": "text/html; charset=utf-8", ".png": "image/png", ".ico": "image/x-icon", ".svg": "image/svg+xml", ".woff2": "font/woff2", ".ttf": "font/ttf", ".txt": "text/plain; charset=utf-8", ".webmanifest": "application/manifest+json" };
const localRoute = /^(?:\/(?:mapa|mapas\/selecionar|mapas\/carregar|mapas\/repositorio|preferencias|percurso|audio|orientacao|pontos|rotas|ajuda|anotacoes|anotacoes\/editar)?\/?|\/rota\/[^/]+\/?|\/repositorio\/publicar\/?|\/_shell\.html)$/;
const server = createServer(async (req, res) => {
  try {
    const path = decodeURIComponent(new URL(req.url ?? "/", "http://localhost").pathname);
    const file = resolve(root, localRoute.test(path) ? report.shell : path.replace(/^\//, ""));
    const rel = relative(root, file);
    if (rel.startsWith("..") || isAbsolute(rel)) { res.writeHead(403); res.end(); return; }
    const data = await readFile(file);
    const extension = file.slice(file.lastIndexOf("."));
    res.writeHead(200, { "Content-Type": mime[extension] ?? "application/octet-stream", "Cache-Control": "no-cache", ...(path === "/sw.js" ? { "Service-Worker-Allowed": "/" } : {}) });
    res.end(data);
  } catch { res.writeHead(404); res.end("Not found"); }
});
server.listen(4173, "127.0.0.1", () => console.log(`Static production validation: http://localhost:4173 — ${root}, ${report.precacheCount} precache entries`));