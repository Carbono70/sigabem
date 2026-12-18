import { verifyStoredPackage, type PackageStore, type StoredPackage } from './importer';
import { assertInstalledIdentity, installedKey, installedMetadata, type InstalledMap } from './library';
import { parseMapMedia, type MapMedia } from './map-media';
export interface InstalledMedia {media?:MapMedia;mediaError?:string}
const mediaRecord=(p:StoredPackage):InstalledMedia=>({...(p.media?{media:p.media}:{}),...(p.mediaError?{mediaError:p.mediaError}:{})});
const DB='campus-acessivel',OS='slots',PACKAGES='installed',META='installed-metadata',MEDIA='installed-media';
function open():Promise<IDBDatabase>{return new Promise((resolve,reject)=>{
 const r=indexedDB.open(DB,3);
 r.onupgradeneeded=(event)=>{const db=r.result;const t=r.transaction;if(!t)return;
 if(!db.objectStoreNames.contains(OS))db.createObjectStore(OS);
 if(!db.objectStoreNames.contains(PACKAGES))db.createObjectStore(PACKAGES);
 if(!db.objectStoreNames.contains(META))db.createObjectStore(META);
 if(!db.objectStoreNames.contains(MEDIA))db.createObjectStore(MEDIA);
 // Upgrade transaction preserves both legacy slots verbatim; unknown source hashes are honest.
 if(event.oldVersion<2)for(const slot of ['active','previous']){const q=t.objectStore(OS).get(slot);q.onsuccess=()=>{const p=q.result as StoredPackage|undefined;if(!p?.manifest?.package_id||!p.manifest.package_version)return;const key=installedKey(p,slot);t.objectStore(PACKAGES).put(p,key);t.objectStore(META).put(installedMetadata(p,key),key);t.objectStore(MEDIA).put(mediaRecord(p),key);};}
 // Stream existing v2 payloads once during upgrade, never getAll/audio reads on listing.
 const cursor=t.objectStore(PACKAGES).openCursor();cursor.onsuccess=()=>{const c=cursor.result;if(!c)return;t.objectStore(MEDIA).put(mediaRecord(c.value as StoredPackage),c.key);c.continue();};
 };
 r.onsuccess=()=>{r.result.onversionchange=()=>r.result.close();resolve(r.result);};r.onerror=()=>reject(r.error);r.onblocked=()=>reject(new Error('Feche outras abas do SigaBem para atualizar o armazenamento local.'));
});}
async function read<T>(store:string,key?:string):Promise<T>{const db=await open();try{return await new Promise<T>((resolve,reject)=>{const t=db.transaction(store);const q=key===undefined?t.objectStore(store).getAll():t.objectStore(store).get(key);let result:T;q.onsuccess=()=>{result=q.result as T;};t.oncomplete=()=>resolve(result);t.onerror=()=>reject(t.error);});}finally{db.close();}}
async function commit(next:StoredPackage,expectedPrevious?:StoredPackage){
 await verifyStoredPackage(next);
 const db=await open();try{await new Promise<void>((resolve,reject)=>{
 const t=db.transaction([OS,PACKAGES,META,MEDIA],'readwrite');const os=t.objectStore(OS),meta=t.objectStore(META),packages=t.objectStore(PACKAGES),media=t.objectStore(MEDIA);
 let failure:Error|undefined;const q=meta.getAll();q.onsuccess=()=>{
 try{assertInstalledIdentity(q.result as InstalledMap[],next);}catch(e){failure=e instanceof Error?e:new Error('Conflito de mapa.');t.abort();return;}
 const a=os.get('active');a.onsuccess=()=>{
 const apply=()=>{const current=a.result as StoredPackage|undefined;const key=installedKey(next);packages.put(next,key);meta.put(installedMetadata(next,key),key);media.put(mediaRecord(next),key);if(current){os.put(current,'previous');const oldKey=installedKey(current);packages.put(current,oldKey);meta.put(installedMetadata(current,oldKey),oldKey);media.put(mediaRecord(current),oldKey);}os.put(next,'active');};
 if(expectedPrevious){const p=os.get('previous');p.onsuccess=()=>{if(JSON.stringify(p.result?.manifest)!==JSON.stringify(expectedPrevious.manifest)||p.result?.sourceSha256!==expectedPrevious.sourceSha256){failure=new Error('O mapa anterior mudou. Tente novamente.');t.abort();return;}apply();};}else apply();
 };};t.oncomplete=()=>resolve();t.onerror=()=>reject(failure??t.error);t.onabort=()=>reject(failure??t.error??new Error('Gravação interrompida (espaço insuficiente?). Os mapas guardados foram mantidos.'));
 });}finally{db.close();}
}
export async function readInstalledMedia(key:string):Promise<InstalledMedia>{
 const saved=await read<InstalledMedia|undefined>(MEDIA,key);if(!saved?.media)return saved??{};
 const files:Record<string,Uint8Array>={},raw:Record<string,unknown>={schema_version:1};
 for(const kind of ['icon','photo'] as const){const item=saved.media[kind];if(item){raw[kind]=item.descriptor;files[item.descriptor.path]=item.bytes;}}
 const checked=await parseMapMedia(raw,files);const error=checked.mediaError??saved.mediaError;return {...checked,...(error?{mediaError:error}:{})};
}
export function createIdbStore():PackageStore{return {
 getActive:async()=>await read<StoredPackage|undefined>(OS,'active')??null,
 getPrevious:async()=>await read<StoredPackage|undefined>(OS,'previous')??null,
 listInstalled:()=>read<InstalledMap[]>(META),
 getInstalled:async key=>await read<StoredPackage|undefined>(PACKAGES,key)??null,
 deleteInstalled:async key=>{
  const db=await open();try{await new Promise<void>((resolve,reject)=>{
   const t=db.transaction([OS,PACKAGES,META,MEDIA],'readwrite');
   const packages=t.objectStore(PACKAGES),slots=t.objectStore(OS);
   const request=packages.get(key);let failure:Error|undefined;
   request.onsuccess=()=>{
    const target=request.result as StoredPackage|undefined;
    if(!target){failure=new Error('Mapa instalado não encontrado.');t.abort();return;}
    const matches=(p:StoredPackage|undefined)=>!!p&&p.manifest.package_id===target.manifest.package_id&&p.manifest.package_version===target.manifest.package_version&&
     (target.sourceSha256?p.sourceSha256===target.sourceSha256:
      !p.sourceSha256&&p.importedAt===target.importedAt&&JSON.stringify(p.manifest)===JSON.stringify(target.manifest));
    for(const slot of ['active','previous']){
     const q=slots.get(slot);q.onsuccess=()=>{
      const p=q.result as StoredPackage|undefined;
      // Hash identifies exact releases; legacy slots require the original record identity,
      // not only id/version or a slot-derived key that can change during restoration.
      if(matches(p))slots.delete(slot);
     };
    }
    const remove=(id:string)=>{packages.delete(id);t.objectStore(META).delete(id);t.objectStore(MEDIA).delete(id);};
    remove(key);
    // Migration/restoration may have retained both legacy slot keys for one record.
    // Remove only aliases whose payload is exactly the consented map, never another map.
    if(!target.sourceSha256)for(const alias of new Set([installedKey(target),installedKey(target,'previous')])){
     if(alias===key)continue;
     const q=packages.get(alias);q.onsuccess=()=>{if(matches(q.result as StoredPackage|undefined))remove(alias);};
    }
   };
   t.oncomplete=()=>resolve();t.onerror=()=>reject(failure??t.error);
   t.onabort=()=>reject(failure??t.error??new Error('Não foi possível apagar o mapa. Mapa e trajeto mantidos.'));
  });}finally{db.close();}
 },
 commit,
 restorePrevious:async()=>{const p=await read<StoredPackage|undefined>(OS,'previous');if(p)await commit(p,p);},
};}

