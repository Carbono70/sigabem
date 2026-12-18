/**
 * Publisher upload protocol v1 (see docs/EMPACOTADOR-UPLOAD-v1.md).
 * Native Cloud Auth/REST/RPC/Storage only; the caller's normal Auth session token is the only credential.
 */
import { DISTRIBUTION_CLOUD_URL, DISTRIBUTION_PUBLISHABLE_KEY } from "./repository-config";
import { DISTRIBUTION_BUCKET } from "./distribution-access";
import { publicHttps } from "./package/repository";
import { mapName } from "./prototype";
import type { StoredPackage } from "./package/importer";

export const PUBLISH_MAX_BYTES = 50 * 1024 * 1024;
export interface ReleaseRequest { package_id: string; package_version: string; sha256: string; bytes: number; publication_status: string; map_name: string; description?: string }
export interface Reservation { upload_id: string; status: "reserved" | "finalized" | "abandoned"; bucket: string; object_path: string; package_id: string; package_version: string; sha256: string; bytes: number; expires_at: string; max_bytes: number; content_type: string; release_sequence: number | null }
export type ReserveResult = Reservation | { status: "already_published"; package_id: string; package_version: string; release_sequence: number; sha256: string };

const MESSAGES: Record<string, string> = {
  publisher_not_authorized: "Sua conta não está autorizada a publicar mapas.",
  not_authenticated: "Sessão expirada. Entre novamente.",
  version_conflict: "Esta versão já foi publicada com outro conteúdo. Gere uma nova versão do mapa.",
  hash_already_published: "Este mesmo arquivo já está publicado com outra versão.",
  version_already_published: "Esta versão já foi publicada anteriormente. Gere uma nova versão.",
  reservation_conflict: "Há outro envio em andamento para esta versão. Tente novamente mais tarde.",
  reservation_expired: "A reserva de envio expirou. Envie novamente.",
  upload_abandoned: "Este envio foi cancelado. Envie novamente.",
  object_missing: "O arquivo ainda não chegou ao armazenamento.",
  object_size_mismatch: "O tamanho do arquivo recebido não confere com o declarado.",
  object_mime_mismatch: "O arquivo recebido não foi registrado como ZIP.",
  upload_not_found: "Envio não encontrado para esta conta.",
  upload_cancelled: "Envio cancelado antes da finalização. Nada foi publicado por este envio.",
  finalize_uncertain: "Não foi possível confirmar a publicação: a conexão falhou durante a finalização, que pode ter sido concluída no servidor. Repita o envio com o mesmo ZIP para obter a confirmação; se já estiver publicado, o resultado será informado sem duplicar.",
};
/** Outcome is known to leave the catalog unchanged unless the error is finalize_uncertain. */
export class PublishError extends Error { constructor(public code: string, public status: number) { super(MESSAGES[code] ?? `Falha na publicação (${status}${code ? `: ${code}` : ""}).`); } }

/** Built from the locally validated package; never from free user input. */
export function releaseRequest(pkg: StoredPackage, sha256: string, bytes: number, description = ""): ReleaseRequest {
  if (pkg.source !== "zip" || !/^[0-9a-f]{64}$/.test(sha256)) throw new Error("Publicação exige ZIP validado com áudios.");
  if (bytes < 1 || bytes > PUBLISH_MAX_BYTES) throw new Error("Arquivo acima de 50 MiB.");
  const m = pkg.manifest;
  return { package_id: m.package_id, package_version: m.package_version, sha256, bytes, publication_status: m.publication_status, map_name: mapName(m), ...(description.trim() ? { description: description.trim() } : {}) };
}

type Fetcher = typeof fetch;
const base = () => { if (!publicHttps(DISTRIBUTION_CLOUD_URL)) throw new Error("Cloud HTTPS não configurado."); return DISTRIBUTION_CLOUD_URL.replace(/\/$/, ""); };
async function rpc<T>(name: string, body: unknown, token: string, fetcher: Fetcher = fetch): Promise<T> {
  const response = await fetcher(`${base()}/rest/v1/rpc/${name}`, { method: "POST", headers: { apikey: DISTRIBUTION_PUBLISHABLE_KEY, Authorization: `Bearer ${token}`, "Content-Type": "application/json" }, body: JSON.stringify(body), credentials: "omit", cache: "no-store", redirect: "error", referrerPolicy: "no-referrer" });
  const text = await response.text();
  if (!response.ok) { let code = ""; try { code = String((JSON.parse(text) as { message?: string }).message ?? ""); } catch { /* opaque */ } throw new PublishError(code, response.status); }
  return JSON.parse(text) as T;
}
export const canPublish = (token: string, fetcher?: Fetcher) => rpc<boolean>("can_publish_distribution", {}, token, fetcher).then(v => v === true);
export const reserveUpload = (release: ReleaseRequest, token: string, fetcher?: Fetcher) => rpc<ReserveResult>("reserve_distribution_upload", { p_release: release }, token, fetcher);
export const finalizeUpload = (id: string, token: string, fetcher?: Fetcher) => rpc<Reservation>("finalize_distribution_upload", { p_upload_id: id }, token, fetcher);
export const abandonUpload = (id: string, token: string, fetcher?: Fetcher) => rpc<Reservation>("abandon_distribution_upload", { p_upload_id: id }, token, fetcher);

export function storageUploadUrl(r: Reservation) {
  if (r.bucket !== DISTRIBUTION_BUCKET || !/^packages\/[a-z0-9._-]+\/u-[0-9a-f-]{36}\.zip$/.test(r.object_path)) throw new Error("Reserva inválida.");
  return `${base()}/storage/v1/object/${DISTRIBUTION_BUCKET}/${r.object_path}`;
}
export type Uploader = (url: string, body: Blob, token: string, onProgress: (sent: number) => void, signal?: AbortSignal) => Promise<void>;
/** XHR for progress; x-upsert false so an existing object is never overwritten. */
export const xhrUpload: Uploader = (url, body, token, onProgress, signal) => new Promise((resolve, reject) => {
  const xhr = new XMLHttpRequest();
  xhr.open("POST", url);
  xhr.setRequestHeader("apikey", DISTRIBUTION_PUBLISHABLE_KEY);
  xhr.setRequestHeader("Authorization", `Bearer ${token}`);
  xhr.setRequestHeader("Content-Type", "application/zip");
  xhr.setRequestHeader("x-upsert", "false");
  xhr.setRequestHeader("cache-control", "31536000");
  xhr.upload.onprogress = e => onProgress(e.loaded);
  xhr.onload = () => xhr.status >= 200 && xhr.status < 300 ? resolve() : reject(new PublishError(xhr.status === 409 ? "object_exists" : "storage_upload_failed", xhr.status));
  xhr.onerror = () => reject(new PublishError("network_error", 0));
  xhr.onabort = () => reject(new PublishError("upload_cancelled", 0));
  signal?.addEventListener("abort", () => xhr.abort(), { once: true });
  xhr.send(body);
});

export type PublishPhase = "reserving" | "uploading" | "finalizing";
const cancelled = () => new PublishError("upload_cancelled", 0);
const isCancel = (e: unknown, signal?: AbortSignal) => signal?.aborted === true || (e instanceof PublishError && e.code === "upload_cancelled");
/** Definitive server rejections (4xx with a body) mean finalize did not commit; anything else is uncertain. */
const definitiveRejection = (e: unknown) => e instanceof PublishError && e.status >= 400 && e.status < 500;

/**
 * Reserve → upload exact bytes → finalize. Cancellation is honored only before finalize starts:
 * a cancelled flow never finalizes and abandons its own reservation. Success only after finalize.
 * A finalize that fails without a definitive rejection throws finalize_uncertain (it may have committed);
 * repeating the same ZIP/version yields the idempotent already_published receipt.
 */
export async function publishBundle(file: Blob, release: ReleaseRequest, token: string, opts: { fetcher?: Fetcher; uploader?: Uploader; onProgress?: (sent: number) => void; onPhase?: (phase: PublishPhase) => void; signal?: AbortSignal } = {}) {
  if (file.size !== release.bytes) throw new Error("Arquivo alterado após a validação.");
  const { signal, fetcher } = opts;
  if (signal?.aborted) throw cancelled();
  opts.onPhase?.("reserving");
  const reserved = await reserveUpload(release, token, fetcher);
  if (reserved.status === "already_published") return reserved;
  if (reserved.status !== "reserved" || reserved.sha256 !== release.sha256 || reserved.bytes !== release.bytes || reserved.package_id !== release.package_id || reserved.package_version !== release.package_version) throw new Error("Reserva não confere com o mapa validado. Nada foi publicado.");
  const abandon = () => abandonUpload(reserved.upload_id, token, fetcher).catch(() => undefined);
  /** Single path for every finalize call: cancellation check, phase, uncertainty classification. */
  const finalize = async (): Promise<Reservation> => {
    if (signal?.aborted) { await abandon(); throw cancelled(); }
    opts.onPhase?.("finalizing");
    let done: Reservation;
    try { done = await finalizeUpload(reserved.upload_id, token, fetcher); }
    catch (e) { if (definitiveRejection(e)) throw e; throw new PublishError("finalize_uncertain", e instanceof PublishError ? e.status : 0); }
    if (!done || done.status !== "finalized" || !done.release_sequence) throw new PublishError("finalize_uncertain", 0);
    return done;
  };
  if (signal?.aborted) { await abandon(); throw cancelled(); }
  opts.onPhase?.("uploading");
  try { await (opts.uploader ?? xhrUpload)(storageUploadUrl(reserved), file, token, opts.onProgress ?? (() => {}), signal); }
  catch (e) {
    if (isCancel(e, signal)) { await abandon(); throw cancelled(); }
    // A retried upload may already be stored for this own reservation: finalize decides from server state.
    try { return await finalize(); }
    catch (f) {
      if (f instanceof PublishError && (f.code === "finalize_uncertain" || f.code === "upload_cancelled")) throw f;
      await abandon(); // only after a definitive server rejection
      throw e;
    }
  }
  const done = await finalize();
  return done;
}
