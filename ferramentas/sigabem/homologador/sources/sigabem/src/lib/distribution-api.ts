import { DISTRIBUTION_CLOUD_URL, DISTRIBUTION_PUBLISHABLE_KEY } from "./repository-config";
import { validateCatalog, publicHttps, downloadRelease, type MapRelease, type TransferOptions } from "./package/repository";
import { DISTRIBUTION_SOURCE, DISTRIBUTION_BUCKET, releaseId } from "./distribution-access";
export class RepositoryAccessError extends Error { constructor(public status: number) { super(status === 403 ? "Seu cadastro ainda não está autorizado para o repositório." : "Sessão expirada. Entre novamente para consultar o repositório."); } }
export function registeredPath(value: unknown): value is string {
  return typeof value === "string" && /^packages\/[a-zA-Z0-9_%.-]+\/[a-zA-Z0-9_%.-]+\.zip$/.test(value) && !value.includes("..") && !/%(?:2f|5c|2e)/i.test(value);
}
/** Only fixed native REST/RPC/Storage routes, never a catalog-supplied host. */
export async function nativeRequest(path: string, token: string, body?: unknown, signal?: AbortSignal, fetcher: typeof fetch = fetch) {
  if (!publicHttps(DISTRIBUTION_CLOUD_URL) || !path.startsWith("/") || path.startsWith("//")) throw new Error("API privada HTTPS não configurada.");
  const controller = new AbortController();
  const abort = () => controller.abort(new Error("Consulta cancelada ou tempo de espera esgotado. Mapa offline mantido."));
  signal?.addEventListener("abort", abort, { once: true });
  if (signal?.aborted) abort();
  const timer = setTimeout(abort, 10000);
  try {
    const response = await fetcher(`${DISTRIBUTION_CLOUD_URL.replace(/\/$/, "")}${path}`, { method: body !== undefined ? "POST" : "GET", headers: { apikey: DISTRIBUTION_PUBLISHABLE_KEY, Authorization: `Bearer ${token}`, ...(body !== undefined ? { "Content-Type": "application/json" } : {}) }, ...(body !== undefined ? { body: JSON.stringify(body) } : {}), credentials: "omit", cache: "no-store", redirect: "error", referrerPolicy: "no-referrer", signal: controller.signal });
    if (response.status === 401 || response.status === 403) throw new RepositoryAccessError(response.status);
    if (!response.ok) throw new Error("Repositório indisponível. Seu mapa offline foi mantido.");
    const text = await response.text();
    if (text.length > 1024 * 1024) throw new Error("Resposta acima do limite.");
    return JSON.parse(text) as unknown;
  } finally { clearTimeout(timer); signal?.removeEventListener("abort", abort); }
}
type ReleaseRow = Record<string, unknown> & { object_path: string; package_id: string; release_sequence: number };
const RELEASE_COLUMNS = "package_id,package_version,release_sequence,sha256,bytes,publication_status,map_name,description,object_path";
const releaseTable = `/rest/v1/distribution_releases?select=${RELEASE_COLUMNS}&order=package_id.asc`;
export async function canReadDistribution(token: string, signal?: AbortSignal, fetcher?: typeof fetch) { await allowed(token, signal, fetcher); return true as const; }
async function allowed(token: string, signal?: AbortSignal, fetcher?: typeof fetch) {
  // Gives an explicit denied state; RLS still enforces every SELECT/sign call independently.
  if (await nativeRequest("/rest/v1/rpc/can_read_distribution", token, {}, signal, fetcher) !== true) throw new RepositoryAccessError(403);
}
function rowRelease(row: ReleaseRow): MapRelease {
  if (!registeredPath(row.object_path)) throw new Error("Caminho de distribuição inválido.");
  return { ...row, release_id: releaseId(row.package_id, row.release_sequence), url: `${DISTRIBUTION_CLOUD_URL.replace(/\/$/, "")}/storage/v1/object/authenticated/${DISTRIBUTION_BUCKET}/${row.object_path}` } as unknown as MapRelease;
}
export async function privateCatalog(token: string, signal?: AbortSignal, fetcher?: typeof fetch) {
  await allowed(token, signal, fetcher);
  const rows = await nativeRequest(releaseTable, token, undefined, signal, fetcher);
  if (!Array.isArray(rows) || rows.length > 1000) throw new Error("Catálogo incompatível.");
  return validateCatalog({ schema_version: 1, maps: rows.map(row => rowRelease(row as ReleaseRow)) });
}
export async function privateDownload(release: MapRelease, token: string, options: TransferOptions = {}) {
  if (!release.release_id) throw new Error("Identificador de distribuição ausente.");
  await allowed(token, options.signal, options.fetcher);
  const rows = await nativeRequest(`${releaseTable}&package_id=eq.${encodeURIComponent(release.package_id)}&release_sequence=eq.${release.release_sequence}`, token, undefined, options.signal, options.fetcher);
  if (!Array.isArray(rows) || rows.length !== 1) throw new Error("Publicação indisponível. Verifique atualizações novamente.");
  const current = rowRelease(rows[0] as ReleaseRow);
  validateCatalog({ schema_version: 1, maps: [current] });
  if (["release_id", "package_version", "sha256", "bytes", "publication_status", "map_name"].some(key => current[key as keyof MapRelease] !== release[key as keyof MapRelease])) throw new Error("Publicação alterada. Verifique atualizações antes de baixar.");
  const path = (rows[0] as ReleaseRow).object_path;
  const signed = await nativeRequest(`/storage/v1/object/sign/${DISTRIBUTION_BUCKET}/${path}`, token, { expiresIn: 300 }, options.signal, options.fetcher) as { signedURL?: unknown };
  if (typeof signed?.signedURL !== "string") throw new Error("Assinatura inválida.");
  const relative = signed.signedURL.startsWith("/object/sign/") ? `/storage/v1${signed.signedURL}` : signed.signedURL;
  const url = new URL(relative, `${DISTRIBUTION_CLOUD_URL.replace(/\/$/, "")}/storage/v1/`);
  if (!publicHttps(url.href) || url.origin !== new URL(DISTRIBUTION_CLOUD_URL).origin || !url.pathname.startsWith(`/storage/v1/object/sign/${DISTRIBUTION_BUCKET}/`)) throw new Error("Origem de assinatura não confiável.");
  // Native Storage validates JWT/RLS. Signed ZIP GET never receives JWT/apikey.
  return downloadRelease({ ...release, url: url.href }, DISTRIBUTION_SOURCE, { ...options, sourceId: DISTRIBUTION_SOURCE });
}