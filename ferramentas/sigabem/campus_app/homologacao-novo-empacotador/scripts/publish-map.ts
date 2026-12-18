/** Administrative sandbox/local process only. Never imported by the app. */
import { readFile, writeFile } from "node:fs/promises";
import { parsePackageFile, sha256Hex } from "../src/lib/package/importer";
import { assertReleaseIdentity, validateCatalog, type MapRelease } from "../src/lib/package/repository";
import { mapName } from "../src/lib/prototype";

const [file, sequenceArgument, description = ""] = process.argv.slice(2);
const base = process.env['SUPABASE_URL'];
const key = process.env['SUPABASE_SERVICE_ROLE_KEY'];
if (!file || !base || !key) throw new Error("Execute no ambiente administrativo autorizado com arquivo e sequência; credencial administrativa ausente. Nunca use este script no frontend.");
const sequence = Number(sequenceArgument);
if (!Number.isSafeInteger(sequence) || sequence < 1) throw new Error("release_sequence deve ser inteiro positivo.");
const bytes = new Uint8Array(await readFile(file));
const pkg = await parsePackageFile(file.split(/[\\/]/).at(-1) ?? "map.zip", bytes);
if (pkg.source !== "zip") throw new Error("Distribuição exige ZIP com seus áudios.");
const hash = await sha256Hex(bytes);
const bucket = "map-distributions-private";
const root = `${base.replace(/\/$/, "")}/storage/v1`;
const catalogPath = "distribution_releases";
const metadataResponse = await fetch(`${base}/rest/v1/distribution_releases?select=*`, { headers: { apikey: key, Authorization: `Bearer ${key}` }, cache: "no-store" });
if (!metadataResponse.ok) throw new Error("Consulta administrativa de releases falhou.");
const metadata = await metadataResponse.json() as (Omit<MapRelease, "url"> & { object_path: string })[];
const old = validateCatalog({ schema_version: 1, maps: metadata.map(r => ({ ...r, url: `${root}/object/authenticated/${bucket}/${r.object_path}` })) });
const prior = old.maps.find(r => r.package_id === pkg.manifest.package_id);
if (prior && sequence <= prior.release_sequence) throw new Error("A sequência deve aumentar; não reutilize uma publicação.");
if (prior && (prior.package_version === pkg.manifest.package_version || prior.sha256 === hash)) throw new Error("Nova publicação exige versão e hash novos; não altere conteúdo de uma versão existente.");
const path = `packages/${encodeURIComponent(pkg.manifest.package_id)}/${sequence}-${encodeURIComponent(pkg.manifest.package_version)}-${hash}.zip`;
const url = `${root}/object/authenticated/${bucket}/${path}`;
const release: MapRelease = { package_id: pkg.manifest.package_id, map_name: mapName(pkg.manifest), package_version: pkg.manifest.package_version, release_sequence: sequence, url, sha256: hash, bytes: bytes.length, publication_status: pkg.manifest.publication_status, description };
assertReleaseIdentity(pkg.manifest, release);
async function upload(path: string, body: Uint8Array, contentType: string, upsert: boolean, cacheControl: string) {
  const response = await fetch(`${root}/object/${bucket}/${path}`, { method: "POST", headers: { apikey: key ?? "", Authorization: `Bearer ${key}`, "Content-Type": contentType, "x-upsert": String(upsert), "cache-control": cacheControl }, body: body as unknown as BodyInit });
  if (!response.ok) throw new Error(`Falha de gravação (${response.status}); catálogo não atualizado.`);
}
await upload(path, bytes, "application/zip", false, "31536000");
const remote = await fetch(url, { cache: "no-store", headers: { apikey: key, Authorization: `Bearer ${key}` } });
if (!remote.ok) throw new Error("Releitura administrativa do ZIP falhou; catálogo não atualizado.");
const downloaded = new Uint8Array(await remote.arrayBuffer());
if (downloaded.length !== bytes.length || await sha256Hex(downloaded) !== hash) throw new Error("Hash/tamanho remoto incorreto; catálogo não atualizado.");
const catalog = validateCatalog({ schema_version: 1, maps: [...old.maps.filter(r => r.package_id !== release.package_id), release] });
const privateCatalog = { ...catalog, maps: catalog.maps.map(r => ({ ...r, object_path: r.package_id === release.package_id ? path : (old.maps.find(o => o.package_id === r.package_id) as MapRelease & { object_path?: string })?.object_path })) };
const json = new TextEncoder().encode(JSON.stringify(privateCatalog, null, 2));
await upload(`catalog/releases/${release.package_id}-${sequence}.json`, json, "application/json", false, "31536000");
// Catalog last; no parallel publication. Serialize all operator releases.
// Native catalog is committed transactionally LAST; RLS exposure starts here.
const { url: _url, ...safeRelease } = release;
const registration = await fetch(`${base}/rest/v1/rpc/register_distribution_release`, { method: "POST", headers: { apikey: key, Authorization: `Bearer ${key}`, "Content-Type": "application/json" }, body: JSON.stringify({ p_release: { ...safeRelease, object_path: path } }) });
if (!registration.ok) throw new Error("Registro transacional falhou. ZIP mantido privado; catálogo ativo não alterado.");
const confirmedResponse = await fetch(`${base}/rest/v1/distribution_releases?package_id=eq.${encodeURIComponent(release.package_id)}&select=sha256,release_sequence`, { headers: { apikey: key, Authorization: `Bearer ${key}` }, cache: "no-store" });
const confirmed = await confirmedResponse.json() as { sha256: string; release_sequence: number }[];
if (!confirmedResponse.ok || confirmed[0]?.sha256 !== hash || confirmed[0]?.release_sequence !== sequence) throw new Error("Readback dos metadados falhou.");
await writeFile("/tmp/sigabem-distribution-evidence.json", JSON.stringify({ bucket, path, catalogPath, bytes: downloaded.length, sha256: hash, audioVerifiedCount: pkg.audioVerifiedCount }, null, 2));
console.log(JSON.stringify({ bucket, path, catalogPath, bytes: downloaded.length, sha256: hash, audioVerifiedCount: pkg.audioVerifiedCount }, null, 2));
