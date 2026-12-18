/** Distribution bytes only. No tokens, signed URLs, positions or user preferences. */
export interface PartialCache { get(key:string,index:number):Promise<Uint8Array|null>; put(key:string,index:number,bytes:Uint8Array):Promise<void>; clear(key:string):Promise<void>; clearUser(user:string):Promise<void>; has(key:string):Promise<boolean> }
export function partialKey(source:string,user:string,r:{package_id:string;package_version:string;release_sequence:number;sha256:string;index_sha256?:string}) {
  return JSON.stringify([source,user,r.package_id,r.package_version,r.release_sequence,r.sha256,r.index_sha256]);
}
export class PartialCacheError extends Error { constructor(){super("Armazenamento do download parcial indisponível ou sem espaço. Seu mapa ativo foi mantido; libere espaço ou descarte o download parcial.");} }
export function createPartialCache():PartialCache {
  const open=()=>new Promise<IDBDatabase>((resolve,reject)=>{const q=indexedDB.open("sigabem-partial-distribution",1);q.onupgradeneeded=()=>q.result.createObjectStore("parts");q.onsuccess=()=>resolve(q.result);q.onerror=()=>reject(new PartialCacheError());});
  async function run<T>(mode:IDBTransactionMode,work:(s:IDBObjectStore,set:(v:T)=>void)=>void):Promise<T>{
    let db:IDBDatabase;try{db=await open();}catch{throw new PartialCacheError();}
    return new Promise<T>((resolve,reject)=>{const tx=db.transaction("parts",mode);let result:T;work(tx.objectStore("parts"),v=>{result=v;});tx.oncomplete=()=>{db.close();resolve(result);};tx.onerror=tx.onabort=()=>{db.close();reject(new PartialCacheError());};});
  }
  const remove=(matches:(key:string)=>boolean)=>run<void>("readwrite",(s,set)=>{const q=s.openCursor();q.onsuccess=()=>{const c=q.result;if(!c){set();return;}if(matches(String(c.key)))c.delete();c.continue();};});
  return {
    get:(key,index)=>run("readonly",(s,set)=>{const q=s.get(JSON.stringify([key,index]));q.onsuccess=()=>set(q.result instanceof Uint8Array?q.result:null);}),
    put:(key,index,bytes)=>run("readwrite",(s,set)=>{s.put(bytes,JSON.stringify([key,index]));set();}),
    clear:key=>remove(k=>{try{return JSON.parse(k)[0]===key;}catch{return false;}}),
    clearUser:user=>remove(k=>{try{return JSON.parse(JSON.parse(k)[0])[1]===user;}catch{return false;}}),
    has:key=>run("readonly",(s,set)=>{let found=false;const q=s.openCursor();q.onsuccess=()=>{const c=q.result;if(!c){set(found);return;}try{if(JSON.parse(String(c.key))[0]===key)found=true;}catch{/* ignore foreign entry */}c.continue();};}),
  };
}
