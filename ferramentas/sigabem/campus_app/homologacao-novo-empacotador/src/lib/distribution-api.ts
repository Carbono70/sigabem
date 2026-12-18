import { catalogCompatibility } from "./package/catalog-compatibility";
import { DISTRIBUTION_CLOUD_URL, DISTRIBUTION_PUBLISHABLE_KEY } from "./repository-config";
import { publicHttps, downloadRelease, transfer, assertReleaseIdentity, type MapRelease, type TransferOptions } from "./package/repository";
import { validatePrivateCatalog } from "./package/catalog-v2";
import { parseDistributionIndex, reassemblePackage } from "./package/multipart";
import { sha256Hex } from "./package/importer";
import { partialKey, createPartialCache, type PartialCache } from "./package/partial-cache";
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
const releaseTable = "/rest/v1/rpc/distribution_catalog_v3";
export async function canReadDistribution(token: string, signal?: AbortSignal, fetcher?: typeof fetch) { await allowed(token, signal, fetcher); return true as const; }
async function allowed(token: string, signal?: AbortSignal, fetcher?: typeof fetch) {
  // Gives an explicit denied state; RLS still enforces every SELECT/sign call independently.
  if (await nativeRequest("/rest/v1/rpc/can_read_distribution", token, {}, signal, fetcher) !== true) throw new RepositoryAccessError(403);
}
function rowRelease(row: ReleaseRow): MapRelease {
  const r=validatePrivateCatalog([row],DISTRIBUTION_CLOUD_URL,DISTRIBUTION_BUCKET).maps[0];if(!r)throw new Error("Publicação ausente.");return r;
}
export async function privateCatalog(token: string, signal?: AbortSignal, fetcher?: typeof fetch) {
  await allowed(token, signal, fetcher);
  const rows = await nativeRequest(releaseTable, token, {}, signal, fetcher);
  if (!Array.isArray(rows) || rows.length > 1000) throw new Error("Catálogo incompatível.");
  return validatePrivateCatalog(rows,DISTRIBUTION_CLOUD_URL,DISTRIBUTION_BUCKET);
}
export interface PrivateTransferOptions extends TransferOptions { userId?:string; cache?:PartialCache; assertOwner?:()=>void; onPhase?:(phase:"parts"|"reassemble"|"validate",part?:number,total?:number)=>void }
export async function privateDownload(release: MapRelease, token: string, options: PrivateTransferOptions = {}) {
  if (!release.release_id) throw new Error("Identificador de distribuição ausente.");
  await allowed(token, options.signal, options.fetcher);
  const rows = await nativeRequest(releaseTable, token, {}, options.signal, options.fetcher);
  const found=validatePrivateCatalog(rows,DISTRIBUTION_CLOUD_URL,DISTRIBUTION_BUCKET).maps.find(r=>r.package_id===release.package_id);
  if (!found) throw new Error("Publicação indisponível. Verifique atualizações novamente.");
  const current:MapRelease=found;
  const compatibility=catalogCompatibility(current);if(compatibility.state==="incompatible")throw new Error(compatibility.message);
  if (["release_id", "package_version", "sha256", "bytes", "publication_status", "map_name","index_sha256","index_bytes"].some(key => current[key as keyof MapRelease] !== release[key as keyof MapRelease]) || (current.transport??"zip")!==(release.transport??"zip")) throw new Error("Publicação alterada. Verifique atualizações antes de baixar.");
  const guard=()=>{options.signal?.throwIfAborted();options.assertOwner?.();};guard();
  const sign=async(path:string)=>{
  guard();
  const signed = await nativeRequest(`/storage/v1/object/sign/${DISTRIBUTION_BUCKET}/${path}`, token, { expiresIn: 300 }, options.signal, options.fetcher) as { signedURL?: unknown };
  if (typeof signed?.signedURL !== "string") throw new Error("Assinatura inválida.");
  const relative = signed.signedURL.startsWith("/object/sign/") ? `/storage/v1${signed.signedURL}` : signed.signedURL;
  const url = new URL(relative, `${DISTRIBUTION_CLOUD_URL.replace(/\/$/, "")}/storage/v1/`);
  if (!publicHttps(url.href) || url.origin !== new URL(DISTRIBUTION_CLOUD_URL).origin || url.pathname!==`/storage/v1/object/sign/${DISTRIBUTION_BUCKET}/${path}`) throw new Error("Origem de assinatura não confiável.");
  guard();return url.href;};
  if(current.transport==="multipart"){
    if(!options.userId||!current.object_path||!current.index_bytes||!current.index_sha256)throw new Error("Conta ou índice pinado ausente.");
    const indexUrl=await sign(current.object_path);
    const indexBytes=await transfer(indexUrl,current.index_bytes,options,async(bytes)=>{if(bytes.length!==current.index_bytes||await sha256Hex(bytes)!==current.index_sha256)throw new Error("Checksum/tamanho do índice não confere.");guard();return bytes;});
    const {index}=await parseDistributionIndex(indexBytes);guard();
    if(index.package_id!==current.package_id||index.package_version!==current.package_version||index.bundle.bytes!==current.bytes||index.bundle.sha256!==current.sha256||JSON.stringify(index)!==JSON.stringify(current.distribution_manifest))throw new Error("Índice não confere com a publicação pinada.");
    const cache=options.cache??createPartialCache(),key=partialKey(DISTRIBUTION_SOURCE,options.userId,current),prefix=current.object_path.slice(0,-"distribution.json".length);
    async function* parts(){let received=0;for(const part of index.parts){guard();options.onPhase?.("parts",part.index+1,index.parts.length);
      let bytes=await cache.get(key,part.index);guard();
      if(bytes&&(bytes.length!==part.bytes||await sha256Hex(bytes)!==part.sha256)){bytes=null;}
      guard();
      if(!bytes){await allowed(token,options.signal,options.fetcher);guard();const url=await sign(prefix+part.path);
        bytes=await transfer(url,part.bytes,{...options,onProgress:n=>options.onProgress?.(received+n,current.bytes)},async(b)=>{if(b.length!==part.bytes||await sha256Hex(b)!==part.sha256)throw new Error(`Checksum/tamanho da parte não confere: ${part.path}.`);guard();return b;});
        guard();await cache.put(key,part.index,bytes);guard();
      }
      received+=bytes.length;options.onProgress?.(received,current.bytes);yield {index:part.index,path:part.path,bytes};
    }options.onPhase?.("reassemble");}
    const pkg=await reassemblePackage(indexBytes,parts(),{...(options.signal?{signal:options.signal}:{}),onProgress:()=>{guard();options.onPhase?.("validate");}});guard();assertReleaseIdentity(pkg.manifest,current);
    await allowed(token,options.signal,options.fetcher);guard();
    return {...pkg,distribution:{catalogUrl:DISTRIBUTION_SOURCE,sourceId:DISTRIBUTION_SOURCE,release_sequence:current.release_sequence,sha256:current.sha256,bytes:current.bytes,index_sha256:current.index_sha256,index_bytes:current.index_bytes}};
  }
  if(!current.object_path)throw new Error("Caminho ausente.");const url=await sign(current.object_path);
  // Native Storage validates JWT/RLS. Signed ZIP GET never receives JWT/apikey.
  const pkg=await downloadRelease({ ...release, url }, DISTRIBUTION_SOURCE, { ...options, sourceId: DISTRIBUTION_SOURCE });guard();return pkg;
}
