import { LIMITS } from "./limits";
import { ImportError, parsePackageFile, sha256Hex, type ImportOptions, type StoredPackage } from "./importer";
import { yieldImport } from "./zip-reader";

export const MULTIPART_LIMITS = { indexBytes: 1048576, partBytes: 41943040, parts: 7 } as const;
export interface DistributionPart { index: number; path: string; offset: number; bytes: number; sha256: string }
export interface DistributionIndex {
  format: "sigabem-multipart"; schema_version: 1; package_id: string; package_version: string;
  bundle: { filename: string; bytes: number; sha256: string };
  part_size: 41943040; parts: DistributionPart[];
}
const record = (v: unknown): v is Record<string, unknown> => typeof v === "object" && v !== null && !Array.isArray(v);
const integer = (v: unknown): v is number => typeof v === "number" && Number.isSafeInteger(v) && v >= 0;
const hash = (v: unknown): v is string => typeof v === "string" && /^[0-9a-f]{64}$/.test(v);
const identity = (v: unknown): v is string => typeof v === "string" && v.trim().length > 0 && v.length <= 255 && !/[\x00-\x1f]/.test(v);
export function safeBundleFilename(v: unknown): v is string {
  return typeof v === "string" && v.length <= 255 && /^[A-Za-z0-9][A-Za-z0-9._-]*\.zip$/.test(v) && !v.includes("..");
}
export function validateDistributionIndex(raw: unknown): DistributionIndex {
  const fail = (): never => { throw new ImportError(["distribution.json inválido: identidade, partes, caminhos, ordem, tamanhos ou hashes incoerentes."]); };
  if (!record(raw) || raw["format"] !== "sigabem-multipart" || raw["schema_version"] !== 1 || !identity(raw["package_id"]) || !identity(raw["package_version"]) || raw["part_size"] !== MULTIPART_LIMITS.partBytes) return fail();
  const bundle = raw["bundle"], parts = raw["parts"];
  if (!record(bundle) || !safeBundleFilename(bundle["filename"]) || !integer(bundle["bytes"]) || bundle["bytes"] < 1 || bundle["bytes"] > LIMITS.maxCompressedBytes || !hash(bundle["sha256"])) return fail();
  if (!Array.isArray(parts) || parts.length < 1 || parts.length > MULTIPART_LIMITS.parts || parts.length !== Math.ceil(bundle["bytes"] / MULTIPART_LIMITS.partBytes)) return fail();
  let offset = 0;
  const validated: DistributionPart[] = [];
  for (let i = 0; i < parts.length; i++) {
    const p: unknown = parts[i];
    if (!record(p) || !integer(p["index"]) || p["index"] !== i || p["path"] !== `part-${String(i).padStart(5,"0")}.bin` || !integer(p["offset"]) || p["offset"] !== offset || !integer(p["bytes"]) || p["bytes"] !== Math.min(MULTIPART_LIMITS.partBytes, bundle["bytes"] - offset) || p["bytes"] < 1 || !hash(p["sha256"])) return fail();
    validated.push({ index: i, path: p["path"] as string, offset, bytes: p["bytes"], sha256: p["sha256"] }); offset += p["bytes"];
  }
  if (offset !== bundle["bytes"]) return fail();
  return { format: "sigabem-multipart", schema_version: 1, package_id: raw["package_id"], package_version: raw["package_version"], bundle: { filename: bundle["filename"], bytes: bundle["bytes"], sha256: bundle["sha256"] }, part_size: MULTIPART_LIMITS.partBytes, parts: validated };
}

/** Preserve and expose SHA of ORIGINAL index bytes for later catalogue pinning. */
export async function parseDistributionIndex(bytes: Uint8Array): Promise<{ index: DistributionIndex; sha256: string }> {
  if (bytes.length < 1 || bytes.length > MULTIPART_LIMITS.indexBytes) throw new ImportError(["distribution.json excede 1 MiB ou está vazio."]);
  let raw: unknown;
  try { raw = JSON.parse(new TextDecoder("utf-8", { fatal: true }).decode(bytes)); }
  catch { throw new ImportError(["distribution.json ilegível."]); }
  const index = validateDistributionIndex(raw);
  return { index, sha256: await sha256Hex(bytes) };
}
export interface MultipartInput { index: number; path: string; bytes: Uint8Array }
export interface MultipartOptions extends ImportOptions {
  onTransportProgress?: (phase: "parts" | "bundle", done: number, total: number) => void;
}
/** No I/O, store/session mutation or consent. One part at a time; caller owns retrieval.
 * Peak includes index + assembled ZIP + current part + SHA scratch + importer expanded data.
 * AsyncIterable avoids retaining all source parts; arrays are accepted but remain caller-owned.
 */
export async function reassemblePackage(indexBytes: Uint8Array, inputs: AsyncIterable<MultipartInput> | Iterable<MultipartInput>, options: MultipartOptions = {}): Promise<StoredPackage> {
  const { index } = await parseDistributionIndex(indexBytes);
  options.signal?.throwIfAborted();
  const assembled = new Uint8Array(index.bundle.bytes);
  let next = 0;
  for await (const input of inputs) {
    const expected = index.parts[next];
    options.signal?.throwIfAborted();
    if (!expected || input.index !== expected.index || input.path !== expected.path || !(input.bytes instanceof Uint8Array) || input.bytes.length !== expected.bytes) throw new ImportError(["Parte fora de ordem, ausente, duplicada ou com tamanho/caminho inválido."]);
    if (await sha256Hex(input.bytes) !== expected.sha256) throw new ImportError([`Checksum da parte não confere: ${expected.path}.`]);
    options.signal?.throwIfAborted();
    assembled.set(input.bytes, expected.offset); next++;
    options.onTransportProgress?.("parts", next, index.parts.length); await yieldImport();
  }
  if (next !== index.parts.length) throw new ImportError(["Partes incompletas."]);
  if (await sha256Hex(assembled) !== index.bundle.sha256) throw new ImportError(["Checksum do ZIP remontado não confere."]);
  options.signal?.throwIfAborted();
  if (assembled[0] !== 80 || assembled[1] !== 75 || assembled[2] !== 3 || assembled[3] !== 4) throw new ImportError(["Conteúdo remontado não é ZIP."]);
  options.onTransportProgress?.("bundle", 1, 1); await yieldImport();
  const pkg = await parsePackageFile(index.bundle.filename, assembled, options);
  options.signal?.throwIfAborted();
  if (pkg.manifest.package_id !== index.package_id || pkg.manifest.package_version !== index.package_version) throw new ImportError(["Identidade do mapa não confere com distribution.json."]);
  return pkg;
}
