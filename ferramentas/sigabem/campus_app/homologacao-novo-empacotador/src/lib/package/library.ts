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

