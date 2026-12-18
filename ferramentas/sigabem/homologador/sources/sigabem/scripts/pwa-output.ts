import { readdir, readFile, stat } from "node:fs/promises";
import { resolve, relative, isAbsolute } from "node:path";

/** Build-time only. Use the resolved client environment, never probe guessed folders. */
export function clientPublicDirectory(root: string, outDir: string | undefined): string {
  if (!outDir) throw new Error("PWA: resolved client build.outDir is missing.");
  return resolve(root, outDir);
}

async function filesBelow(directory: string): Promise<string[]> {
  const entries = await readdir(directory, { withFileTypes: true });
  const results = await Promise.all(entries.map(async (entry) => {
    const path = resolve(directory, entry.name);
    return entry.isDirectory() ? filesBelow(path) : [path];
  }));
  return results.flat();
}

export async function requiredPrecacheFiles(publicDir: string, assetsDir: string): Promise<string[]> {
  const shellPath = resolve(publicDir, "_shell.html");
  let shell: string;
  try { shell = await readFile(shellPath, "utf8"); }
  catch { throw new Error(`PWA: static shell missing at ${shellPath}. Worker generation refused.`); }
  if (!shell.trim()) throw new Error("PWA: static shell is empty.");
  let assets: string[];
  try { assets = (await filesBelow(resolve(publicDir, assetsDir))).filter((file) => /\.(?:js|css)$/.test(file)); }
  catch { throw new Error(`PWA: client assets missing in ${publicDir}.`); }
  if (!assets.some((file) => file.endsWith(".js")) || !assets.some((file) => file.endsWith(".css")))
    throw new Error("PWA: client JavaScript/CSS chunks are missing. Worker generation refused.");
  // Also refuse a shell referencing deleted chunks, not just an unrelated assets folder.
  const references = [...shell.matchAll(/(?:src|href)=["']([^"']+\.(?:js|css)(?:\?[^"']*)?)["']/g)];
  if (!references.some((match) => match[1]?.split("?")[0]?.endsWith(".js")))
    throw new Error("PWA: shell has no client JavaScript entry.");
  for (const match of references) {
    const url = match[1];
    if (!url || /^(?:https?:)?\/\//.test(url)) throw new Error("PWA: shell must reference local assets only.");
    const file = resolve(publicDir, decodeURIComponent(url.split("?")[0] ?? "").replace(/^\//, ""));
    const inside = relative(publicDir, file);
    if (inside.startsWith("..") || isAbsolute(inside)) throw new Error("PWA: shell asset escapes public output.");
    try { if (!(await stat(file)).isFile()) throw new Error("not a file"); }
    catch { throw new Error(`PWA: shell references missing chunk ${url}.`); }
  }
  return ["_shell.html", ...assets.map((file) => relative(publicDir, file).replaceAll("\\", "/"))];
}

export function assertPrecache(entries: Array<{ url: string }>, required: string[]): void {
  if (!entries.length) throw new Error("PWA: precache has zero entries. Build refused.");
  const urls = new Set(entries.map((entry) => entry.url.replace(/^\//, "")));
  const missing = required.filter((file) => !urls.has(file));
  if (missing.length) throw new Error(`PWA: required files excluded from precache: ${missing.join(", ")}`);
}

export async function verifyWorkerOutput(publicDir: string): Promise<void> {
  const worker = await readFile(resolve(publicDir, "sw.js"), "utf8");
  if (!worker.includes("_shell.html") || !worker.includes("precacheAndRoute"))
    throw new Error("PWA: generated worker lacks shell/precache.");
  const workbox = (await readdir(publicDir)).filter((name) => /^workbox-[^/]+\.js$/.test(name));
  if (!workbox.length || !workbox.some((name) => worker.includes(name.replace(/\.js$/, ""))))
    throw new Error("PWA: Workbox runtime missing from served public directory.");
}
