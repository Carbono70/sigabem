import { verifyStoredPackage, type PackageStore, type StoredPackage } from './importer';
import { assertInstalledIdentity, installedKey, installedMetadata, samePayload, slotReferences, type InstalledMap } from './library';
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
/** One readwrite transaction removes payload, metadata, media, exact legacy aliases and exactly matching slots; any failure aborts all. */
async function removeInstalled(key:string){
 const db=await open();try{await new Promise<void>((resolve,reject)=>{
 const t=db.transaction([OS,PACKAGES,META,MEDIA],'readwrite');const os=t.objectStore(OS),packages=t.objectStore(PACKAGES),meta=t.objectStore(META),media=t.objectStore(MEDIA);let failure:Error|undefined;
 const m=meta.get(key);m.onsuccess=()=>{
  if(!m.result){failure=new Error('Mapa instalado não encontrado. Nada foi apagado.');t.abort();return;}
  const g=packages.get(key);g.onsuccess=()=>{const target=g.result as StoredPackage|undefined;
   const drop=(k:IDBValidKey)=>{packages.delete(k);meta.delete(k);media.delete(k);};drop(key);
   if(target){const c=packages.openCursor();c.onsuccess=()=>{const cur=c.result;if(!cur)return;if(cur.key!==key&&samePayload(cur.value as StoredPackage,target))drop(cur.key);cur.continue();};}
   for(const slot of ['active','previous'] as const){const q=os.get(slot);q.onsuccess=()=>{if(slotReferences(q.result as StoredPackage|undefined,slot,key,target??null))os.delete(slot);};}
  };
 };
 const aborted=()=>reject(failure??t.error??new Error('Exclusão interrompida. Nenhum mapa foi apagado.'));t.oncomplete=()=>resolve();t.onerror=aborted;t.onabort=aborted;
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
 commit,
 removeInstalled,
 restorePrevious:async()=>{const p=await read<StoredPackage|undefined>(OS,'previous');if(p)await commit(p,p);},
};}
