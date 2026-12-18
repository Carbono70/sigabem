import { parseMapMedia, type MapMedia } from "./map-media";
import {transitionIntegrityErrors} from './guidance-transitions';
import { validateManifest, type Manifest } from "./schema";
import { hasModernFeature, isScreenReaderText } from "./compatibility";
import { LEGACY_LIMITS, LIMITS } from "./limits";
import { audioMime, validAudioBytes } from "./audio-format";
import { createImportBudget, inspectZip, readZip, yieldImport } from "./zip-reader";
export { LIMITS, LEGACY_LIMITS } from "./limits";
export { isWav, isMp3 } from "./audio-format";
import { validateReviewIndex, validateReviewResources, validateReviewScheme, type ReviewIndex, type ReviewResources, type ReviewScheme } from "../review/scheme";

export interface ImportProgress { phase: "preflight" | "unzip" | "validate" | "audio"; done: number; total: number }
export interface ImportOptions { onProgress?: (progress: ImportProgress) => void; signal?: AbortSignal }

/** Check the real local File/Blob size before any full-buffer read. */
export function preflightPackageFileSize(size: number): void {
  if (!Number.isSafeInteger(size) || size < 0) throw new ImportError(["Tamanho do arquivo inválido."]);
  if (size > LIMITS.maxCompressedBytes) throw new ImportError(["Arquivo acima de 256 MiB."]);
}

export function requirePackageLimits(manifest: Manifest, compressed: number, expanded: number, entries: number): void {
  if (![compressed, expanded, entries].every(n => Number.isSafeInteger(n) && n >= 0)) throw new ImportError(["Tamanhos do mapa inválidos."]);
  if (compressed > LIMITS.maxCompressedBytes || expanded > LIMITS.maxExpandedBytes || entries > LIMITS.maxEntries) throw new ImportError(["Mapa excede limites: 256 MiB ZIP, 512 MiB expandidos, 5000 entradas."]);
  if ((compressed > LEGACY_LIMITS.maxCompressedBytes || expanded > LEGACY_LIMITS.maxExpandedBytes || entries > LEGACY_LIMITS.maxEntries) && !hasModernFeature(manifest, "large-package-v1")) throw new ImportError(["Mapa grande exige large-package-v1 e min_app_version >= 0.10.0."]);
}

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
  media?: MapMedia;
  mediaError?: string;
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
  /** Local validated ZIP evidence, never inferred from manifest or remote metadata. */
  zipStats?: { expandedBytes: number; entries: number };
  distribution?: { catalogUrl: string; sourceId?: string; release_sequence: number; sha256: string; bytes: number; index_sha256?: string; index_bytes?: number };
  /** Present only when manifest.review_resources validated end-to-end (hashes included). */
  review?: StoredReviewResources;
  /** Why the optional graphic review feature is off; navigation is never affected. */
  reviewError?: string;
}

export async function sha256Hex(bytes: Uint8Array): Promise<string> {
  const buf = await crypto.subtle.digest("SHA-256", bytes as unknown as ArrayBuffer);
  return Array.from(new Uint8Array(buf), (b) => b.toString(16).padStart(2, "0")).join("");
}

const isZip = (b: Uint8Array) => b.length >= 4 && b[0] === 0x50 && b[1] === 0x4b && b[2] === 0x03 && b[3] === 0x04;

function parseJson(bytes: Uint8Array): unknown {
  try {
    return JSON.parse(new TextDecoder("utf-8", { fatal: true }).decode(bytes));
  } catch {
    throw new ImportError(["Arquivo JSON ilegível."]);
  }
}

async function requireValid(raw: unknown, signal?: AbortSignal): Promise<Manifest> {
  const checkpoint = createImportBudget(signal);
  const r = validateManifest(raw);
  if (!r.ok) throw new ImportError(r.errors);
  const errs: string[] = [];
  errs.push(...await transitionIntegrityErrors(r.manifest));
  for(const e of r.manifest.navigation_texts?.entries??[]){
    const pause=checkpoint();if(pause)await pause;
    if(await sha256Hex(new TextEncoder().encode(e.text))!==e.text_hash)errs.push('Hash do texto de navegação divergente: '+e.id);
  }
  for (const a of r.manifest.audio) {
    const pause = checkpoint(); if (pause) await pause;
    if (typeof a.text !== "string") continue;
    const h = await sha256Hex(new TextEncoder().encode(a.text));
    if (h !== a.text_hash.toLowerCase()) errs.push(`text_hash não confere com o texto do áudio "${a.id}".`);
  }
  for (const playlist of r.manifest.audio_playlists?.entries ?? []) {
    const pause = checkpoint(); if (pause) await pause;
    const h = await sha256Hex(new TextEncoder().encode(playlist.text));
    if (h !== playlist.text_hash.toLowerCase()) errs.push(`text_hash não confere com o texto da playlist "${playlist.id}".`);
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
export async function parsePackageFile(fileName: string, bytes: Uint8Array, opts: ImportOptions = {}): Promise<StoredPackage> {
  const checkpoint = createImportBudget(opts.signal);
  opts.signal?.throwIfAborted();
  preflightPackageFileSize(bytes.length);
  opts.onProgress?.({ phase: "preflight", done: 0, total: 1 }); await yieldImport();
  const sourceSha256 = await sha256Hex(bytes);
  opts.signal?.throwIfAborted();
  const base = { fileName, importedAt: new Date().toISOString(), signed: false as const, byteSize: bytes.length, sourceSha256 };
  if (!isZip(bytes)) {
    const manifest = await requireValid(parseJson(bytes), opts.signal);
    if (manifest.audio_playlists?.entries.length) throw new ImportError(["Playlists exigem os clipes físicos verificados em um mapa ZIP."]);
    requirePackageLimits(manifest, bytes.length, bytes.length, 1);
    const review = (manifest as { review_resources?: unknown }).review_resources === undefined
      ? {}
      : { reviewError: "Marcação no esquema indisponível: recursos de revisão exigem o mapa em ZIP." };
    return { ...base, manifest, audio: {}, source: "json", audioVerifiedCount: 0, ...await parseMapMedia(manifest["map_media"], {}), ...review };
  }

  const errors: string[] = [];
  let files: Record<string, Uint8Array>;
  let stats: ReturnType<typeof inspectZip>;
  try {
    stats = inspectZip(bytes);
    files = await readZip(bytes, stats.entries, (done,total) => { opts.signal?.throwIfAborted(); opts.onProgress?.({ phase: "unzip", done, total }); },opts.signal);
  } catch (err) {
    if (err instanceof ImportError) throw err;
    throw new ImportError([err instanceof Error ? err.message : "ZIP corrompido ou não suportado."]);
  }
  const real = Object.values(files).reduce((n, f) => n + f.length, 0);
  if (!files["manifest.json"]) throw new ImportError(["manifest.json ausente na raiz do ZIP."]);
  opts.onProgress?.({ phase: "validate", done: 0, total: 1 }); await yieldImport();
  const manifest = await requireValid(parseJson(files["manifest.json"]), opts.signal);
  requirePackageLimits(manifest, bytes.length, Math.max(real, stats.expanded), stats.entries.length);
  if (isScreenReaderText(manifest) && Object.keys(files).some(name => /\.(wav|mp3|ogg|m4a|aac|flac)$/i.test(name) || name.startsWith("audio/"))) throw new ImportError(["Pacote textual contém arquivo de áudio não permitido."]);
  const audio: Record<string, Blob> = {};
  let checked = 0;
  for (const a of manifest.audio) {
    const pause = checkpoint(); if (pause) await pause;
    const data = files[a.path];
    if (!data) { errors.push(`Áudio ausente: ${a.path}.`); continue; }
    if (!validAudioBytes(a.path, data)) { errors.push(`Formato de áudio inválido: ${a.path}.`); continue; }
    const hash = await sha256Hex(data);
    opts.signal?.throwIfAborted();
    if (hash !== a.sha256.toLowerCase()) { errors.push(`Checksum SHA-256 não confere: ${a.path}.`); continue; }
    audio[a.id] = new Blob([data as unknown as ArrayBuffer], { type: audioMime(a.path) });
    delete files[a.path];
    opts.onProgress?.({ phase: "audio", done: ++checked, total: manifest.audio.length });
  }
  if (errors.length) throw new ImportError(errors);
  const media = await parseMapMedia(manifest["map_media"], files);
  const review = await parseReviewResources(manifest, files);
  opts.signal?.throwIfAborted();
  return { ...base, manifest, audio, source: "zip", audioVerifiedCount: Object.keys(audio).length, zipStats: { expandedBytes: stats.expanded, entries: stats.entries.length }, ...media, ...review };
}

export interface PackageStore {
  listInstalled?(): Promise<import("./library").InstalledMap[]>;
  getInstalled?(key: string): Promise<StoredPackage | null>;
  deleteInstalled?(key: string): Promise<void>;
  getActive(): Promise<StoredPackage | null>;
  getPrevious(): Promise<StoredPackage | null>;
  /** Atomically: previous := active, active := next. */
  commit(next: StoredPackage): Promise<void>;
  /** Atomically swap active and previous. */
  restorePrevious(): Promise<void>;
}

/** Recheck local stored content without fetching external files or changing active data. */
export async function verifyStoredPackage(p: StoredPackage): Promise<void> {
  const checkpoint = createImportBudget();
  if (!p || typeof p !== "object" || !["zip", "json"].includes(p.source)) throw new ImportError(["Mapa armazenado inválido. Escolha outro mapa ou restaure o anterior."]);
  const manifest = await requireValid(p.manifest);
  requirePackageLimits(manifest, p.byteSize ?? 0, p.zipStats?.expandedBytes ?? 0, p.zipStats?.entries ?? 0);
  const mediaFiles: Record<string, Uint8Array> = {};
  for (const kind of ["icon", "photo"] as const) { const item = p.media?.[kind]; if (item?.bytes && item.descriptor) mediaFiles[item.descriptor.path] = item.bytes; }
  const checkedMedia = await parseMapMedia(manifest["map_media"], mediaFiles);
  if (checkedMedia.media) p.media = checkedMedia.media; else delete p.media;
  if (checkedMedia.mediaError) p.mediaError = checkedMedia.mediaError; else delete p.mediaError;
  if (isScreenReaderText(manifest) && (!p.audio || Object.keys(p.audio).length)) throw new ImportError(["Mapa textual armazenado contém áudio inesperado."]);
  if (p.source !== "zip") {
    if (manifest.audio_playlists?.entries.length) throw new ImportError(["Playlists armazenadas exigem os clipes físicos verificados em ZIP."]);
    return;
  }
  if (!p.audio || typeof p.audio !== "object" || Array.isArray(p.audio)) throw new ImportError(["Áudios armazenados inválidos."]);
  const physicalIds = new Set(manifest.audio.map(a => a.id));
  if (Object.keys(p.audio).some(key => !physicalIds.has(key))) throw new ImportError(["O armazenamento de áudio deve conter somente clipes físicos."]);
  if (p.audioVerifiedCount !== manifest.audio.length) throw new ImportError(["Contagem de clipes físicos verificados não confere."]);
  let audioBytes = 0;
  for (const a of manifest.audio) {
    const blob = p.audio[a.id];
    if (!blob || typeof blob.arrayBuffer !== "function") throw new ImportError([`Áudio ausente ou inválido: ${a.path}.`]);
    if (blob.size > LIMITS.maxExpandedBytes) throw new ImportError([`Áudio armazenado acima do limite: ${a.path}.`]);
    audioBytes += blob.size;
    requirePackageLimits(manifest, p.byteSize ?? 0, Math.max(audioBytes, p.zipStats?.expandedBytes ?? 0), p.zipStats?.entries ?? manifest.audio.length);
    if (blob.type && blob.type !== audioMime(a.path)) throw new ImportError([`MIME armazenado incoerente: ${a.path}.`]);
    const bytes = new Uint8Array(await blob.arrayBuffer());
    if (!validAudioBytes(a.path, bytes) || await sha256Hex(bytes) !== a.sha256.toLowerCase()) throw new ImportError([`Integridade inválida: ${a.path}.`]);
    const pause = checkpoint(); if (pause) await pause;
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

