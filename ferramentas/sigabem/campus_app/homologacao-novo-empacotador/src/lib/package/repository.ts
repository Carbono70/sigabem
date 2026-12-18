// Existing single-ZIP catalogue protocol keeps its legacy ceiling until multipart stage 2.
import { LEGACY_LIMITS as LIMITS, parsePackageFile, sha256Hex, type StoredPackage } from "./importer";
import type { Manifest } from "./schema";
import type { DistributionIndex } from "./multipart";

export interface MapRelease {
  created_at?: unknown; manifest_schema_version?: unknown; compatibility?: unknown;
  package_id: string; map_name: string; package_version: string; release_sequence: number;
  url: string; release_id?: string; sha256: string; bytes: number; publication_status: string; description: string;
  transport?: "zip" | "multipart"; object_path?: string; index_sha256?: string; index_bytes?: number; distribution_manifest?: DistributionIndex;
}
export interface MapCatalog { schema_version: 1; maps: MapRelease[] }
export interface DistributionReceipt { catalogUrl: string; sourceId?: string; release_sequence: number; sha256: string; bytes: number }
export type Availability = "same" | "newer" | "older" | "unknown" | "different" | "conflict";

export function publicHttps(value: unknown): value is string {
  if (typeof value !== "string") return false;
  try { const u = new URL(value); return u.protocol === "https:" && !u.username && !u.password && !u.hash; } catch { return false; }
}
const record = (v: unknown): v is Record<string, unknown> => typeof v === "object" && v !== null && !Array.isArray(v);
export function validateCatalog(value: unknown): MapCatalog {
  if (!record(value) || value['schema_version'] !== 1 || !Array.isArray(value['maps']) || value['maps'].length > 1000) throw new Error("Catálogo incompatível.");
  const ids = new Set<string>();
  const maps = value['maps'].map((r: unknown) => {
    if (!record(r) || ["package_id", "map_name", "package_version", "publication_status"].some(k => typeof r[k] !== "string" || !(r[k] as string).trim()) || typeof r['description'] !== "string" || !publicHttps(r['url']) || typeof r['sha256'] !== "string" || !/^[a-f0-9]{64}$/i.test(r['sha256']) || !Number.isSafeInteger(r['release_sequence']) || Number(r['release_sequence']) < 1 || !Number.isSafeInteger(r['bytes']) || Number(r['bytes']) < 1 || Number(r['bytes']) > LIMITS.maxCompressedBytes) throw new Error("Entrada inválida no catálogo.");
    if (ids.has(String(r['package_id']))) throw new Error("Pacote duplicado no catálogo. Publique somente a versão disponível de cada mapa.");
    ids.add(String(r['package_id']));
    return r as unknown as MapRelease;
  });
  return { schema_version: 1, maps };
}

export function assertCatalogSuccessor(previous: MapCatalog | null, next: MapCatalog): void {
  if (!previous) return;
  for (const r of next.maps) {
    const old = previous.maps.find(x => x.package_id === r.package_id);
    if (!old) continue;
    const sameVersion = r.package_version === old.package_version;
    const sameHash = r.sha256.toLowerCase() === old.sha256.toLowerCase();
    if (r.release_sequence < old.release_sequence || (sameVersion && (!sameHash || r.bytes !== old.bytes || r.publication_status !== old.publication_status || r.index_sha256 !== old.index_sha256 || r.index_bytes !== old.index_bytes || r.transport !== old.transport)) || (r.release_sequence === old.release_sequence && (!sameVersion || !sameHash)) || (!sameVersion && sameHash)) throw new Error("Catálogo inconsistente. Mapa atual mantido.");
  }
}

/** Compare integer components, not strings or floating-point versions. */
function numericVersion(a: string, b: string): number | null {
  if (!/^\d+(\.\d+)*$/.test(a) || !/^\d+(\.\d+)*$/.test(b)) return null;
  const x = a.split(".").map(BigInt), y = b.split(".").map(BigInt);
  for (let i = 0; i < Math.max(x.length, y.length); i++) {
    const left = x[i] ?? 0n, right = y[i] ?? 0n;
    if (left !== right) return left > right ? 1 : -1;
  }
  return 0;
}
export function releaseAvailability(local: StoredPackage | null, r: MapRelease, catalogUrl: string): Availability {
  if (!local || local.manifest.package_id !== r['package_id']) return "different";
  const receipt = local.distribution;
  if (local.manifest.package_version === r.package_version) {
    return receipt && receipt.sha256.toLowerCase() !== r['sha256'].toLowerCase() ? "conflict" : "same";
  }
  if (receipt && (receipt.sourceId ?? receipt.catalogUrl) === catalogUrl) {
    if (r['release_sequence'] === receipt.release_sequence || r['sha256'].toLowerCase() === receipt.sha256.toLowerCase()) return "conflict";
    return r['release_sequence'] > receipt.release_sequence ? "newer" : "older";
  }
  const compared = numericVersion(r.package_version, local.manifest.package_version);
  return compared === null || compared === 0 ? "unknown" : compared > 0 ? "newer" : "older";
}
export function assertReleaseIdentity(m: Manifest, r: MapRelease) {
  if (m.package_id !== r['package_id'] || m.package_version !== r.package_version || m.publication_status !== r.publication_status || (m.map_name?.trim() || m.title?.trim() || m.campus_id.replace(/[_-]+/g, " ")) !== r.map_name) throw new Error("Identidade, versão, nome ou status do mapa não confere com o catálogo.");
}

export type TransferOptions = { signal?: AbortSignal; timeoutMs?: number; fetcher?: typeof fetch; sourceId?: string; onProgress?: (received: number, total: number) => void };
/** Timeout covers headers, streaming, hashing and parsing. No credentials are sent. */
export async function transfer<T>(url: string, maxBytes: number, options: TransferOptions, work: (bytes: Uint8Array, signal: AbortSignal) => Promise<T>): Promise<T> {
  if (!publicHttps(url)) throw new Error("Endereço público HTTPS inválido.");
  const controller = new AbortController();
  const cancel = () => controller.abort(new Error("Download cancelado. Mapa e trajeto mantidos."));
  options.signal?.addEventListener("abort", cancel, { once: true });
  if (options.signal?.aborted) cancel();
  const timer = setTimeout(() => controller.abort(new Error("Tempo de espera esgotado. Mapa e trajeto mantidos.")), options.timeoutMs ?? 60000);
  let reader: ReadableStreamDefaultReader<Uint8Array> | undefined;
  const aborted = () => { if (controller.signal.aborted) throw controller.signal.reason; };
  // Race also supports stalled/custom fetch implementations; cleanup cancels reader.
  let rejectAbort: ((reason: unknown) => void) | undefined;
  const failure = new Promise<never>((_, reject) => { rejectAbort = reject; });
  const abort = () => { void reader?.cancel().catch(() => {}); rejectAbort?.(controller.signal.reason); };
  controller.signal.addEventListener("abort", abort, { once: true });
  try {
    aborted();
    return await Promise.race([failure, (async () => {
      const response = await (options.fetcher ?? fetch)(url, { credentials: "omit", cache: "no-store", redirect: "error", signal: controller.signal, referrerPolicy: "no-referrer" });
      if(response.redirected) throw new Error("Redirecionamento não permitido.");
      aborted();
      if (!response.ok) throw new Error(response.status === 401 || response.status === 403 ? "Link expirado ou acesso revogado. Tente novamente para renovar a autorização. Mapa atual mantido." : `Não foi possível obter o arquivo (${response.status}). Mapa atual mantido.`);
      const lengthHeader = response.headers.get("content-length");
      const length = lengthHeader === null ? null : Number(lengthHeader);
      if (length !== null && (!Number.isSafeInteger(length) || length < 0 || length > maxBytes)) { void response.body?.cancel(); throw new Error("Arquivo acima do limite permitido."); }
      if (!response.body) throw new Error("Resposta sem conteúdo.");
      reader = response.body.getReader();
      const chunks: Uint8Array[] = []; let count = 0;
      while (true) {
        const chunk = await reader.read(); aborted();
        if (chunk.done) break;
        count += chunk.value.byteLength;
        if (count > maxBytes) throw new Error("Arquivo acima de 50 MB ou do limite declarado.");
        chunks.push(chunk.value); options.onProgress?.(count, maxBytes);
      }
      const bytes = new Uint8Array(count); let offset = 0;
      for (const chunk of chunks) { bytes.set(chunk, offset); offset += chunk.byteLength; }
      aborted(); const result = await work(bytes, controller.signal); aborted(); return result;
    })()]);
  } catch (error) {
    if (controller.signal.aborted) throw controller.signal.reason;
    throw error instanceof TypeError ? new Error("Sem conexão ou repositório indisponível. Mapa e trajeto mantidos.") : error;
  } finally {
    clearTimeout(timer); options.signal?.removeEventListener("abort", cancel); controller.signal.removeEventListener("abort", abort);
    void reader?.cancel().catch(() => {});
  }
}
export function fetchCatalog(url: string, options: TransferOptions = {}): Promise<MapCatalog> {
  return transfer(url, 1024 * 1024, { ...options, timeoutMs: options.timeoutMs ?? 10000 }, async bytes => validateCatalog(JSON.parse(new TextDecoder("utf-8", { fatal: true }).decode(bytes))));
}
export async function downloadRelease(r: MapRelease, catalogUrl: string, options: TransferOptions = {}): Promise<StoredPackage> {
  validateCatalog({ schema_version: 1, maps: [r] });
  return transfer(r['url'], Math.min(r['bytes'], LIMITS.maxCompressedBytes), options, async (bytes, signal) => {
    if (bytes.length !== r['bytes']) throw new Error("Tamanho do ZIP não confere com o catálogo.");
    if (await sha256Hex(bytes) !== r['sha256'].toLowerCase()) throw new Error("SHA-256 do ZIP não confere com o catálogo.");
    signal.throwIfAborted();
    if (!(bytes[0] === 0x50 && bytes[1] === 0x4b && bytes[2] === 0x03 && bytes[3] === 0x04)) throw new Error("O repositório deve fornecer um ZIP válido.");
    const pkg = await parsePackageFile(`${r['package_id']}-${r.package_version}.zip`, bytes);
    assertReleaseIdentity(pkg.manifest, r); signal.throwIfAborted();
    return { ...pkg, distribution: { catalogUrl: options.sourceId ?? catalogUrl, ...(options.sourceId ? { sourceId: options.sourceId } : {}), release_sequence: r['release_sequence'], sha256: r['sha256'].toLowerCase(), bytes: r['bytes'] } };
  });
}
