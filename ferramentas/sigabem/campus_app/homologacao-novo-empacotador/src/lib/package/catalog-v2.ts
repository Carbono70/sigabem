import { sortCatalog } from "./catalog-compatibility";
import { validateDistributionIndex, type DistributionIndex } from "./multipart";
import { LIMITS } from "./limits";
import type { MapRelease, MapCatalog } from "./repository";
import { releaseId } from "../distribution-access";
const obj=(v:unknown):v is Record<string,unknown>=>typeof v==="object"&&v!==null&&!Array.isArray(v);
export function multipartPath(path:unknown):path is string{return typeof path==="string"&&/^packages\/[a-z0-9][a-z0-9._-]*\/u-[0-9a-f-]{36}\/(distribution\.json|part-\d{5}\.bin)$/.test(path)&&!path.includes("..");}
export function validatePrivateCatalog(rows:unknown,cloud:string,bucket:string):MapCatalog {
  if(!Array.isArray(rows)||rows.length>1000)throw new Error("Catálogo incompatível.");
  const seen=new Set<string>();
  const maps=rows.map((r:unknown):MapRelease=>{
    if(!obj(r))throw new Error("Publicação inválida.");
    const transport=r["transport"]??"zip", id=r["package_id"], path=r["object_path"], bytes=r["bytes"], seq=r["release_sequence"];
    if(typeof id!=="string"||!id.trim()||seen.has(id)||typeof r["package_version"]!=="string"||!r["package_version"].trim()||typeof r["map_name"]!=="string"||!r["map_name"].trim()||typeof r["publication_status"]!=="string"||!r["publication_status"].trim()||typeof r["description"]!=="string"||typeof r["sha256"]!=="string"||!/^[0-9a-f]{64}$/.test(r["sha256"])||typeof bytes!=="number"||!Number.isSafeInteger(bytes)||bytes<1||typeof seq!=="number"||!Number.isSafeInteger(seq)||seq<1||typeof path!=="string")throw new Error("Publicação inválida.");
    seen.add(id);let distribution_manifest:DistributionIndex|undefined;
    if(transport==="zip") {if(bytes>52428800||!/^packages\/[a-zA-Z0-9_%.-]+\/[a-zA-Z0-9_%.-]+\.zip$/.test(path)||path.includes("..")||/%(?:2f|5c|2e)/i.test(path))throw new Error("Caminho ZIP inválido.");}
    else if(transport==="multipart"){
      if(bytes>LIMITS.maxCompressedBytes||!multipartPath(path)||!path.endsWith("/distribution.json")||typeof r["index_sha256"]!=="string"||!/^[0-9a-f]{64}$/.test(r["index_sha256"])||typeof r["index_bytes"]!=="number"||!Number.isSafeInteger(r["index_bytes"])||r["index_bytes"]<1||r["index_bytes"]>1048576)throw new Error("Índice pinado inválido.");
      distribution_manifest=validateDistributionIndex(r["distribution_manifest"]);
      if(distribution_manifest.package_id!==id||distribution_manifest.package_version!==r["package_version"]||distribution_manifest.bundle.bytes!==bytes||distribution_manifest.bundle.sha256!==r["sha256"])throw new Error("Índice e publicação divergentes.");
    } else throw new Error("Transporte não suportado.");
    return {...r,transport,distribution_manifest,release_id:releaseId(id,seq),url:`${cloud.replace(/\/$/,"")}/storage/v1/object/authenticated/${bucket}/${path}`} as unknown as MapRelease;
  });return {schema_version:1,maps:sortCatalog(maps)};
}
