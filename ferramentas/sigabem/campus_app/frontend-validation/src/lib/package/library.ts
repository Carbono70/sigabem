import type { StoredPackage } from './importer';
import { mapName } from '../prototype';
export interface InstalledMap { key:string; packageId:string; version:string; hash:string|null; name:string; location:string; importedAt:string }
export function installedKey(p:StoredPackage,legacySlot='active'):string {
 return JSON.stringify([p.manifest.package_id,p.manifest.package_version,p.sourceSha256??`legacy:${legacySlot}`]);
}
export function installedMetadata(p:StoredPackage,key=installedKey(p)):InstalledMap {
 return {key,packageId:p.manifest.package_id,version:p.manifest.package_version,hash:p.sourceSha256??null,name:mapName(p.manifest),location:p.manifest.map_info?.location??'',importedAt:p.importedAt};
}
export function assertInstalledIdentity(rows:InstalledMap[],p:StoredPackage):void {
 if(rows.some(r=>r.packageId===p.manifest.package_id&&r.version===p.manifest.package_version&&r.hash&&p.sourceSha256&&r.hash!==p.sourceSha256))throw new Error('Conflito: este mapa e versão já estão instalados com outro SHA-256. Nenhum mapa foi substituído.');
}
/** Exact payload identity: id+version+hash when hashed; otherwise both unhashed with equal importedAt and canonical manifest. */
export function samePayload(a:StoredPackage|null|undefined,b:StoredPackage|null|undefined):boolean {
 if(!a?.manifest||!b?.manifest)return false;
 if(a.manifest.package_id!==b.manifest.package_id||a.manifest.package_version!==b.manifest.package_version)return false;
 if(a.sourceSha256||b.sourceSha256)return !!a.sourceSha256&&a.sourceSha256===b.sourceSha256;
 return a.importedAt===b.importedAt&&canonical(a.manifest)===canonical(b.manifest);
}
function canonical(v:unknown):string{return JSON.stringify(v,(_k,x)=>x&&typeof x==='object'&&!Array.isArray(x)?Object.fromEntries(Object.keys(x).sort().map(k=>[k,(x as Record<string,unknown>)[k]])):x);}
/** A slot references a map when its derived key equals the map key or its payload is exactly the target payload (legacy aliases). */
export function slotReferences(p:StoredPackage|null|undefined,slot:'active'|'previous',key:string,target?:StoredPackage|null):boolean {
 if(!p?.manifest?.package_id||!p.manifest.package_version)return false;
 if(p.sourceSha256)return installedKey(p,slot)===key||samePayload(p,target);
 return samePayload(p,target)||(!target&&installedKey(p,slot)===key);
}
/** An unfinished session is linked to the map only when pinned to the same package id and version. */
export function sessionLinkedToMap(session:{packageId:string;packageVersion:string;arrived?:boolean}|null,map:InstalledMap):boolean {
 return !!session&&!session.arrived&&session.packageId===map.packageId&&session.packageVersion===map.version;
}
