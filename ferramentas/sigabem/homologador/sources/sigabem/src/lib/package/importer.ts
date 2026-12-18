import { unzipSync } from "fflate";
import { isSafeEntryPath, validateManifest, type Manifest } from "./schema";
import { validateReviewIndex, validateReviewResources, validateReviewScheme, type ReviewIndex, type ReviewResources, type ReviewScheme } from "../review/scheme";

export const LIMITS = {
  maxCompressedBytes: 50 * 1024 * 1024,
  maxExpandedBytes: 200 * 1024 * 1024,
  maxEntries: 2000,
};

export class ImportError extends Error {
  constructor(public errors: string[]) {
    super(errors.join(" "));
  }
}

/** Validated optional review resources, with original bytes preserved for snapshots/export. */
export interface StoredReviewResources {
  resources: ReviewResources;
  index: ReviewIndex;
  indexBytes: Uint8Array;
  /** Original scheme bytes keyed by their ZIP path; each scheme already validated + hash-verified. */
  schemes: Record<string, { bytes: Uint8Array; scheme: ReviewScheme }>;
}

export interface StoredPackage {
  manifest: Manifest;
  audio: Record<string, Blob>;
  source: "zip" | "json";
  fileName: string;
  importedAt: string;
  audioVerifiedCount: number;
  byteSize?: number;
  signed: false;
  /** SHA-256 of the exact imported/downloaded file, for annotation snapshots. */
  sourceSha256?: string;
  distribution?: { catalogUrl: string; sourceId?: string; release_sequence: number; sha256: string; bytes: number };
  /** Present only when manifest.review_resources validated end-to-end (hashes included). */
  review?: StoredReviewResources;
  /** Why the optional graphic review feature is off; navigation is never affected. */
  reviewError?: string;
}

export async function sha256Hex(bytes: Uint8Array): Promise<string> {
  const buf = await crypto.subtle.digest("SHA-256", bytes as unknown as ArrayBuffer);
  return Array.from(new Uint8Array(buf), (b) => b.toString(16).padStart(2, "0")).join("");
}

export function isWav(b: Uint8Array): boolean {
  const s = (o: number) => String.fromCharCode(b[o] ?? 0, b[o + 1] ?? 0, b[o + 2] ?? 0, b[o + 3] ?? 0);
  return b.length >= 12 && s(0) === "RIFF" && s(8) === "WAVE";
}

const isZip = (b: Uint8Array) => b.length >= 4 && b[0] === 0x50 && b[1] === 0x4b && b[2] === 0x03 && b[3] === 0x04;

function parseJson(bytes: Uint8Array): unknown {
  try {
    return JSON.parse(new TextDecoder("utf-8", { fatal: true }).decode(bytes));
  } catch {
    throw new ImportError(["Arquivo JSON ilegível."]);
  }
}

async function requireValid(raw: unknown): Promise<Manifest> {
  const r = validateManifest(raw);
  if (!r.ok) throw new ImportError(r.errors);
  const errs: string[] = [];
  for (const a of r.manifest.audio) {
    if (typeof a.text !== "string") continue;
    const h = await sha256Hex(new TextEncoder().encode(a.text));
    if (h !== a.text_hash.toLowerCase()) errs.push(`text_hash não confere com o texto do áudio "${a.id}".`);
  }
  if (errs.length) throw new ImportError(errs);
  return r.manifest;
}

/** Optional review resources: validate shapes + verify every hash against the real bytes.
 *  Any failure isolates the graphic feature with a warning; the package itself stays valid. */
async function parseReviewResources(manifest: Manifest, files: Record<string, Uint8Array>): Promise<{ review?: StoredReviewResources; reviewError?: string }> {
  const raw = (manifest as { review_resources?: unknown }).review_resources;
  if (raw === undefined) return {};
  const fail = (errors: string[]) => ({ reviewError: `Marcação no esquema indisponível neste mapa: ${errors.join(" ")}` });
  const resources = validateReviewResources(raw);
  if (!resources.ok) return fail(resources.errors);
  const indexBytes = files[resources.resources.index_path];
  if (!indexBytes) return fail([`Índice de esquemas ausente: ${resources.resources.index_path}.`]);
  if ((await sha256Hex(indexBytes)) !== resources.resources.index_sha256.toLowerCase()) return fail(["Checksum do índice de esquemas não confere."]);
  let indexJson: unknown;
  try {
    indexJson = JSON.parse(new TextDecoder("utf-8", { fatal: true }).decode(indexBytes));
  } catch {
    return fail(["Índice de esquemas ilegível."]);
  }
  const index = validateReviewIndex(indexJson, resources.resources);
  if (!index.ok) return fail(index.errors);
  const schemes: StoredReviewResources["schemes"] = {};
  for (const entry of index.index.schemes) {
    const bytes = files[entry.path];
    if (!bytes) return fail([`Esquema ausente: ${entry.path}.`]);
    if ((await sha256Hex(bytes)) !== entry.sha256.toLowerCase()) return fail([`Checksum do esquema não confere: ${entry.path}.`]);
    let json: unknown;
    try {
      json = JSON.parse(new TextDecoder("utf-8", { fatal: true }).decode(bytes));
    } catch {
      return fail([`Esquema ilegível: ${entry.path}.`]);
    }
    const scheme = validateReviewScheme(json, entry, manifest);
    if (!scheme.ok) return fail(scheme.errors);
    schemes[entry.path] = { bytes, scheme: scheme.scheme };
  }
  return { review: { resources: resources.resources, index: index.index, indexBytes, schemes } };
}

/** Parses + fully validates a file. Never writes anything. */
export async function parsePackageFile(fileName: string, bytes: Uint8Array): Promise<StoredPackage> {
  if (bytes.length > LIMITS.maxCompressedBytes) throw new ImportError(["Arquivo acima de 50 MB."]);
  const sourceSha256 = await sha256Hex(bytes);
  const base = { fileName, importedAt: new Date().toISOString(), signed: false as const, byteSize: bytes.length, sourceSha256 };
  if (!isZip(bytes)) {
    const manifest = await requireValid(parseJson(bytes));
    const review = (manifest as { review_resources?: unknown }).review_resources === undefined
      ? {}
      : { reviewError: "Marcação no esquema indisponível: recursos de revisão exigem o mapa em ZIP." };
    return { ...base, manifest, audio: {}, source: "json", audioVerifiedCount: 0, ...review };
  }

  const errors: string[] = [];
  const seen = new Set<string>();
  let count = 0;
  let declared = 0;
  let files: Record<string, Uint8Array>;
  try {
    files = unzipSync(bytes, {
      filter: (f) => {
        count++;
        if (count > LIMITS.maxEntries) throw new ImportError(["ZIP com mais de 2000 entradas."]);
        if (!isSafeEntryPath(f.name)) throw new ImportError([`Caminho perigoso no ZIP: "${f.name}".`]);
        if (seen.has(f.name)) throw new ImportError([`Entrada duplicada no ZIP: "${f.name}".`]);
        seen.add(f.name);
        declared += f.originalSize;
        if (declared > LIMITS.maxExpandedBytes) throw new ImportError(["Conteúdo descompactado acima de 200 MB."]);
        return !f.name.endsWith("/");
      },
    });
  } catch (err) {
    if (err instanceof ImportError) throw err;
    throw new ImportError(["ZIP corrompido ou não suportado."]);
  }
  const real = Object.values(files).reduce((n, f) => n + f.length, 0);
  if (real > LIMITS.maxExpandedBytes) throw new ImportError(["Conteúdo descompactado acima de 200 MB."]);
  if (!files["manifest.json"]) throw new ImportError(["manifest.json ausente na raiz do ZIP."]);

  const manifest = await requireValid(parseJson(files["manifest.json"]));
  const audio: Record<string, Blob> = {};
  for (const a of manifest.audio) {
    const data = files[a.path];
    if (!data) { errors.push(`Áudio ausente: ${a.path}.`); continue; }
    if (!isWav(data)) { errors.push(`Áudio não é WAV válido: ${a.path}.`); continue; }
    const hash = await sha256Hex(data);
    if (hash !== a.sha256.toLowerCase()) { errors.push(`Checksum SHA-256 não confere: ${a.path}.`); continue; }
    audio[a.id] = new Blob([data as unknown as ArrayBuffer], { type: "audio/wav" });
  }
  if (errors.length) throw new ImportError(errors);
  const review = await parseReviewResources(manifest, files);
  return { ...base, manifest, audio, source: "zip", audioVerifiedCount: Object.keys(audio).length, ...review };
}

export interface PackageStore {
  getActive(): Promise<StoredPackage | null>;
  getPrevious(): Promise<StoredPackage | null>;
  /** Atomically: previous := active, active := next. */
  commit(next: StoredPackage): Promise<void>;
  /** Atomically swap active and previous. */
  restorePrevious(): Promise<void>;
}

/** Recheck local stored content without fetching external files or changing active data. */
export async function verifyStoredPackage(p: StoredPackage): Promise<void> {
  if (!p || typeof p !== "object" || !["zip", "json"].includes(p.source)) throw new ImportError(["Mapa armazenado inválido. Escolha outro mapa ou restaure o anterior."]);
  const manifest = await requireValid(p.manifest);
  if (p.source !== "zip") return;
  if (!p.audio || typeof p.audio !== "object" || Array.isArray(p.audio)) throw new ImportError(["Áudios armazenados inválidos."]);
  for (const a of manifest.audio) {
    const blob = p.audio[a.id];
    if (!blob || typeof blob.arrayBuffer !== "function") throw new ImportError([`Áudio ausente ou inválido: ${a.path}.`]);
    const bytes = new Uint8Array(await blob.arrayBuffer());
    if (!isWav(bytes) || await sha256Hex(bytes) !== a.sha256.toLowerCase()) throw new ImportError([`Integridade inválida: ${a.path}.`]);
  }
  // Stored review resources are revalidated too: tampered bytes never reach the editor or an export.
  if (p.review) {
    const r = p.review;
    const again = validateReviewResources(r.resources);
    if (!again.ok) throw new ImportError(["Recursos de revisão armazenados inválidos."]);
    if (!r.indexBytes || (await sha256Hex(r.indexBytes)) !== r.resources.index_sha256.toLowerCase()) throw new ImportError(["Índice de esquemas armazenado foi alterado."]);
    const index = validateReviewIndex(JSON.parse(new TextDecoder().decode(r.indexBytes)), r.resources);
    if (!index.ok) throw new ImportError(["Índice de esquemas armazenado inválido."]);
    for (const entry of index.index.schemes) {
      const stored = r.schemes?.[entry.path];
      if (!stored?.bytes || (await sha256Hex(stored.bytes)) !== entry.sha256.toLowerCase()) throw new ImportError([`Esquema armazenado foi alterado: ${entry.path}.`]);
      const scheme = validateReviewScheme(JSON.parse(new TextDecoder().decode(stored.bytes)), entry, manifest);
      if (!scheme.ok) throw new ImportError([`Esquema armazenado inválido: ${entry.path}.`]);
    }
  }
}

export async function importPackage(
  store: PackageStore,
  fileName: string,
  bytes: Uint8Array,
  opts: { navigationActive: boolean },
): Promise<StoredPackage> {
  if (opts.navigationActive)
    throw new ImportError(["Há um trajeto em andamento. Encerre-o antes de substituir o mapa."]);
  const pkg = await parsePackageFile(fileName, bytes);
  await store.commit(pkg);
  return pkg;
}

export function createMemoryStore(): PackageStore {
  let active: StoredPackage | null = null;
  let previous: StoredPackage | null = null;
  return {
    getActive: async () => active,
    getPrevious: async () => previous,
    commit: async (n) => { previous = active; active = n; },
    restorePrevious: async () => { if (previous) [active, previous] = [previous, active]; },
  };
}
