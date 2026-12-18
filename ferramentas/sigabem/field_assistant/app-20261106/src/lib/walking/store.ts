import { creationBuild } from "../build-info";
import { hashBlob, type Media, LIMITS, detectEnvelope, readJson } from "../tactile/contract";
import type { CaptureStorage } from "../tactile/capture";
import type { MediaItem } from "../tactile/db";
import { acceptable, reviewIssues, validatePlan, type WalkingDraft, type WalkingPlan } from "./model";
import { stableStringify } from "../contract";
import type { WalkingMission, WalkingPackage } from "./contract";
export const DB_NAME="gragoata-walking-local";
const req=<T>(r:IDBRequest<T>)=>new Promise<T>((resolve,reject)=>{r.onsuccess=()=>resolve(r.result);r.onerror=()=>reject(r.error);});
let opening:Promise<IDBDatabase> | undefined;
const sessionOwners=new Map<string,string>();
export function openDb() {
  if (!opening) opening=new Promise((resolve,reject)=>{
    const r=indexedDB.open(DB_NAME,3);
    r.onupgradeneeded=()=>{
      for(const name of ["drafts","media","chunks","prepared","transport","missions","packages","received","leases"])if(!r.result.objectStoreNames.contains(name))r.result.createObjectStore(name,{keyPath:"id"});
      const chunks=r.transaction?.objectStore("chunks");if(chunks && !chunks.indexNames.contains("mediaId"))chunks.createIndex("mediaId","mediaId");
    };
    r.onsuccess=()=>{r.result.onversionchange=()=>{r.result.close();opening=undefined;};resolve(r.result);};
    r.onerror=()=>{opening=undefined;reject(r.error);};
  });
  return opening;
}
export async function closeDb(){if(opening)(await opening).close();opening=undefined;}
export async function get<T>(store:string,id:string){const db=await openDb();return req(db.transaction(store).objectStore(store).get(id)) as Promise<T | undefined>;}
export async function all<T>(name:string){const db=await openDb();return req(db.transaction(name).objectStore(name).getAll()) as Promise<T[]>;}
export async function list(){return all<WalkingDraft>("drafts");}
export type MissionSnapshot={id:string;mission:WalkingMission;geojson?:unknown;packageId:string};
export async function importWalking(parsed:WalkingPackage){
  const matchingLocal=new Set<string>();
  for(const incoming of parsed.executions){const local=await get<WalkingDraft>("drafts",incoming.id);if(!local)continue;const prepared=await get<Prepared>("prepared",incoming.id);if(!prepared || await hashBlob(prepared.blob)!==prepared.hash)throw Error("ID já pertence a execução local sem ZIP comparável");const files=detectEnvelope(new Uint8Array(await prepared.blob.arrayBuffer())).files,value=files["results.json"] ? readJson(files["results.json"]) as {executions:unknown[]}:undefined;if(!value?.executions.some(e=>stableStringify(e)===stableStringify(incoming)))throw Error("Execução local com identidade conflitante");matchingLocal.add(incoming.id);}
  return transaction(["missions","packages","received","drafts"],async tx=>{
    for(const mission of parsed.missions){const old=await req(tx.objectStore("missions").get(mission.id)) as MissionSnapshot | undefined;
      if(old && stableStringify(old.mission)!==stableStringify(mission))throw Error("ID de missão já existe com conteúdo diferente; nada importado");
      if(!old)tx.objectStore("missions").add({id:mission.id,mission,packageId:parsed.manifest.package_id,...(parsed.geojson ? {geojson:parsed.geojson}:{})});
      else if(parsed.geojson && !old.geojson)tx.objectStore("missions").put({...old,geojson:parsed.geojson});
    }
    const old=await req(tx.objectStore("packages").get(parsed.manifest.package_id)) as {digest:string} | undefined,digest=await Promise.resolve(hashBytes(parsed.raw));
    if(old && old.digest!==digest)throw Error("Identidade do pacote conflitante");
    if(!old)tx.objectStore("packages").add({id:parsed.manifest.package_id,digest,raw:new Blob([parsed.raw as BlobPart],{type:"application/zip"}),manifest:parsed.manifest});
    for(const execution of parsed.executions){const existing=await req(tx.objectStore("received").get(execution.id)) as {execution:unknown} | undefined;
      const local=await req(tx.objectStore("drafts").get(execution.id));if(local){if(matchingLocal.has(execution.id))continue;throw Error("ID já pertence a uma execução local; use o ZIP original local");}
      if(existing && stableStringify(existing.execution)!==stableStringify(execution))throw Error("Execução com identidade conflitante");
      if(!existing)tx.objectStore("received").add({id:execution.id,execution,packageId:parsed.manifest.package_id,files:Object.fromEntries(Object.entries(parsed.files).map(([name,bytes])=>[name,new Blob([bytes as BlobPart])]))});
    }return parsed.missions.length;
  });
}
import { hash as hashBytes } from "../tactile/contract";
export function planFromSnapshot(s:MissionSnapshot):WalkingPlan{const m=s.mission;return {id:m.id,title:m.title,submode:m.submode==="accessible_path" ? "Caminho acessível":"Circulação geral",circuit:m.planned.start.id===m.planned.end.id && stableStringify(m.planned.start.coordinates)===stableStringify(m.planned.end.coordinates),start:{label:m.planned.start.label,coordinate:m.planned.start.coordinates},end:{label:m.planned.end.label,coordinate:m.planned.end.coordinates},points:m.planned.waypoints.map(p=>({id:p.id,label:p.label,coordinate:p.coordinates})),...(m.planned.suggested_path ? {suggestedLine:m.planned.suggested_path.coordinates}:{}),context:s.geojson,mission:structuredClone(m)};}
export async function transaction<T>(stores:string[],fn:(tx:IDBTransaction)=>Promise<T>) {
  const db=await openDb(),tx=db.transaction([...new Set([...stores,"leases"])],"readwrite");
  const done=new Promise<void>((resolve,reject)=>{tx.oncomplete=()=>resolve();tx.onabort=()=>reject(tx.error ?? Error("Transação cancelada; originais preservados"));tx.onerror=()=>reject(tx.error);});
  try {const value=await fn(tx);await done;return value;}
  catch(error){try{tx.abort();}catch{}await done.catch(()=>{});throw error;}
}
async function owner(tx:IDBTransaction,id:string){const row=await req(tx.objectStore("drafts").get(id)) as WalkingDraft | undefined;if(row?.state!=="draft")throw Error("Caminhada ausente ou congelada");const lease=await req(tx.objectStore("leases").get(id)) as {token:string;expires:number} | undefined;if(lease && (lease.token!==sessionOwners.get(id) || lease.expires<=Date.now()))throw Error("Esta aba perdeu a propriedade da Caminhada; reabra");return row;}
export async function acquireSession(id:string){
  const token=crypto.randomUUID();await transaction(["drafts","leases"],async tx=>{const row=await req(tx.objectStore("drafts").get(id));if(!row)throw Error("Caminhada ausente");const old=await req(tx.objectStore("leases").get(id)) as {expires:number} | undefined;if(old && old.expires>Date.now())throw Error("Caminhada aberta em outra aba");tx.objectStore("leases").put({id,token,expires:Date.now()+30000});});sessionOwners.set(id,token);
  let closed=false;
  const timer=setInterval(()=>{void transaction(["drafts","leases"],async tx=>{const row=await req(tx.objectStore("drafts").get(id)),lease=await req(tx.objectStore("leases").get(id)) as {token:string;expires:number} | undefined;if(!row || lease?.token!==token || lease.expires<=Date.now())throw Error("Propriedade encerrada");tx.objectStore("leases").put({id,token,expires:Date.now()+30000});}).catch(()=>clearInterval(timer));},10000);
  return async()=>{if(closed)return;closed=true;clearInterval(timer);await transaction(["leases"],async tx=>{const lease=await req(tx.objectStore("leases").get(id)) as {token:string} | undefined;if(lease?.token===token)tx.objectStore("leases").delete(id);});if(sessionOwners.get(id)===token)sessionOwners.delete(id);};
}
export async function create(plan:WalkingPlan){
  validatePlan(plan);
  const row:WalkingDraft={id:crypto.randomUUID(),revision:0,plan:structuredClone(plan),createdAt:new Date().toISOString(),createdBuild:creationBuild(),located:false,screen:"locate",state:"draft",takes:[]};
  return transaction(["drafts"],async tx=>{tx.objectStore("drafts").add(row);return row;});
}
export async function update(id:string,revision:number,edit:(row:WalkingDraft)=>WalkingDraft){
  return transaction(["drafts","media"],async tx=>{
    const row=await owner(tx,id);
    if(row.revision!==revision)throw Error("Outra aba alterou a Caminhada; reabra antes de continuar");
    const next=edit(structuredClone(row));
    if(next.id!==row.id || JSON.stringify(next.plan)!==JSON.stringify(row.plan) || next.createdAt!==row.createdAt)throw Error("Identidade e plano são imutáveis");
    if(row.takes.some(old=>!next.takes.some(t=>t.id===old.id)))throw Error("Tomadas originais devem ser preservadas");
    for(const take of next.takes){
      const old=row.takes.find(t=>t.id===take.id);
      if(old && (old.mediaId!==take.mediaId || JSON.stringify(take.marks.slice(0,old.marks.length))!==JSON.stringify(old.marks) || (old.state!=="recording" && take.state!==old.state)))throw Error("Relógios e tomadas anteriores são imutáveis");
      if(old && old.occurrences.some(o=>!take.occurrences.some(n=>n.id===o.id && n.ms===o.ms && n.at===o.at && n.pointIndex===o.pointIndex)))throw Error("Instantes originais de ocorrências são imutáveis");
      const media=await req(tx.objectStore("media").get(take.mediaId)) as MediaItem | undefined;
      if(!media || media.execution_id!==id || media.record.kind!=="video")throw Error("Vídeo não pertence a esta Caminhada");
      if(take.accepted && (!acceptable(next.plan,take) || media.state!=="saved" || media.record.legibility!=="confirmed"))throw Error("Aceite o vídeo completo salvo");
      for(const o of take.occurrences)for(const photoId of o.photoIds){
        const photo=await req(tx.objectStore("media").get(photoId)) as MediaItem | undefined;
        if(!photo || photo.execution_id!==id || photo.record.kind==="video" || photo.state!=="saved")throw Error("Foto não pertence a esta Caminhada");
      }
    }
    if(next.state!=="draft")throw Error("Use congelamento verificado para concluir");
    const result={...next,revision:row.revision+1};tx.objectStore("drafts").put(result);return result;
  });
}
export const mediaStorage:CaptureStorage={
  async createMedia(execution_id,record){await transaction(["drafts","media"],async tx=>{await owner(tx,execution_id);tx.objectStore("media").add({id:record.id,execution_id,record,state:"recording",chunks:0,bytes:0} satisfies MediaItem);});},
  async appendChunk(id,seq,blob){
    // Persist owned bytes, not a possibly source-backed WebKit Blob slice.
    const bytes=new Uint8Array(await blob.arrayBuffer());if(bytes.byteLength!==blob.size)throw Error("Parte com comprimento divergente");
    await transaction(["drafts","media","chunks"],async tx=>{
      const m=await req(tx.objectStore("media").get(id)) as MediaItem | undefined;
      if(!m || m.state!=="recording" || m.chunks!==seq)throw Error("Parte fora da ordem");await owner(tx,m.execution_id);
      tx.objectStore("chunks").add({id:JSON.stringify([id,seq]),mediaId:id,seq,blob:new Blob([bytes],{type:blob.type})});
      tx.objectStore("media").put({...m,chunks:seq+1,bytes:m.bytes+bytes.length});
    });
  },
  async finishMedia(id,metadata={},expectedHash){
    const m=await get<MediaItem>("media",id);if(!m || m.state!=="recording")throw Error("Mídia indisponível");
    const blob=await mediaBlob(id),hash=await hashBlob(blob);
    if(!blob.size || blob.size!==m.bytes || (expectedHash && hash!==expectedHash))throw Error("Hash/tamanho divergente; originais preservados");
    await transaction(["drafts","media"],async tx=>{
      await owner(tx,m.execution_id);const fresh=await req(tx.objectStore("media").get(id)) as MediaItem;
      if(fresh.state!==m.state || fresh.bytes!==m.bytes || fresh.chunks!==m.chunks)throw Error("Mídia mudou durante verificação");
      tx.objectStore("media").put({...fresh,record:{...fresh.record,...metadata,mime:blob.type},hash,state:"saved"});
    });
  },
  async interruptMedia(id){await transaction(["drafts","media"],async tx=>{const m=await req(tx.objectStore("media").get(id)) as MediaItem | undefined;if(m?.state==="recording"){await owner(tx,m.execution_id);tx.objectStore("media").put({...m,state:"interrupted"});}});},
};
export async function mediaBlob(id:string){
  const m=await get<MediaItem>("media",id);if(!m)throw Error("Mídia ausente");
  const db=await openDb(),rows=await req(db.transaction("chunks").objectStore("chunks").index("mediaId").getAll(id)) as {seq:number;blob:Blob}[];
  rows.sort((a,b)=>a.seq-b.seq);
  if(rows.length!==m.chunks || rows.some((r,i)=>r.seq!==i))throw Error("Partes ausentes ou extras; originais preservados");
  return new Blob(rows.map(r=>r.blob),{type:rows[0]?.blob.type ?? "application/octet-stream"});
}
export async function verifiedBlob(id:string){const m=await get<MediaItem>("media",id);if(!m || m.state!=="saved" || !m.hash)throw Error("Mídia sem referência de integridade");const blob=await mediaBlob(id);if(blob.size===m.bytes && await hashBlob(blob)===m.hash)return blob;
  // Same conservative Safari rule: own bytes, exact ORIGINAL size and hash, photos only ≤32MiB.
  if(m.record.kind!=="video" && m.bytes>0 && m.bytes<=LIMITS.photo){
    const db=await openDb(),parts=await req(db.transaction("chunks").objectStore("chunks").index("mediaId").getAll(id)) as {seq:number;blob:Blob}[];parts.sort((a,b)=>a.seq-b.seq);
    const out=new Uint8Array(m.bytes);let valid=true;
    for(const part of parts){const bytes=new Uint8Array(await part.blob.arrayBuffer()),offset=part.seq*1024*1024,len=Math.min(1024*1024,m.bytes-offset);
      if(bytes.length===m.bytes && hashBytes(bytes)===m.hash)return new Blob([bytes],{type:blob.type});
      if(len>0 && bytes.length===len)out.set(bytes,offset);else if(len>0 && bytes.length===m.bytes)out.set(bytes.subarray(offset,offset+len),offset);else valid=false;
    }
    if(valid && hashBytes(out)===m.hash)return new Blob([out],{type:blob.type});
  }
  throw Error("Hash da mídia local divergente; originais preservados. Baixe o diagnóstico; não altere a referência.");
}
export async function confirmMedia(id:string){await verifiedBlob(id);await transaction(["drafts","media"],async tx=>{const m=await req(tx.objectStore("media").get(id)) as MediaItem;await owner(tx,m.execution_id);if(m.state!=="saved")throw Error("Vídeo ainda não guardado");tx.objectStore("media").put({...m,record:{...m.record,legibility:"confirmed"}});});}
export const attachStorage={...mediaStorage,editable:async(id:string)=>(await get<WalkingDraft>("drafts",id))?.state==="draft",direction:async()=>"A-B" as const};
/** Verify bytes first, then atomically fence draft revision and every selected media reference. */
export async function freeze(id:string,revision:number){
  const row=await get<WalkingDraft>("drafts",id);if(!row || row.revision!==revision || reviewIssues(row).length)throw Error("Caminhada incompleta ou alterada");
  const take=row.takes.find(t=>t.id===row.selectedTake);if(!take)throw Error("Vídeo não aceito");
  const refs=new Map<string,MediaItem>();
  for(const mediaId of [take.mediaId,...new Set(take.occurrences.flatMap(o=>o.photoIds))]){await verifiedBlob(mediaId);const m=await get<MediaItem>("media",mediaId);if(m)refs.set(mediaId,m);}
  return transaction(["drafts","media"],async tx=>{
    const fresh=await owner(tx,id);if(fresh.revision!==revision)throw Error("Caminhada mudou durante verificação");
    for(const [mediaId,ref] of refs){const m=await req(tx.objectStore("media").get(mediaId)) as MediaItem;if(JSON.stringify(m)!==JSON.stringify(ref))throw Error("Evidência mudou durante verificação");}
    const end=take.marks.at(-1)?.ms ?? 0,media=refs.get(take.mediaId);
    if(!media || !Number.isFinite(media.record.duration_s) || end>Math.floor((media.record.duration_s ?? 0)*1000) || (fresh.plan.mission && end!==Math.floor((media.record.duration_s ?? 0)*1000)) || take.occurrences.some(o=>o.ms<0 || (fresh.plan.mission ? o.ms>end:o.ms>=end)))throw Error("Instante fora do vídeo aceito");
    const next={...fresh,state:"frozen" as const,revision:revision+1};tx.objectStore("drafts").put(next);return next;
  });
}
export async function diagnose(id:string){
  const db=await openDb(),rows=await req(db.transaction("media").objectStore("media").getAll()) as MediaItem[],out=[];
  for(const m of rows.filter(m=>m.execution_id===id)){try{const direct=await mediaBlob(m.id),actualHash=await hashBlob(direct);await verifiedBlob(m.id);out.push({id:m.id,status:actualHash===m.hash ? "verified":"recovered_readonly",bytes:m.bytes,hash:m.hash,actualHash,actualBytes:direct.size,chunks:m.chunks});}catch(error){out.push({id:m.id,status:"unverified",bytes:m.bytes,hash:m.hash,detail:String(error),chunks:m.chunks});}}
  return out;
}
export async function savePrepared(id:string,revision:number,blob:Blob,hash:string){
  if(blob.size>LIMITS.zip || await hashBlob(blob)!==hash)throw Error("ZIP não verificado");
  return transaction(["drafts","prepared"],async tx=>{const row=await req(tx.objectStore("drafts").get(id)) as WalkingDraft | undefined;if(row?.state!=="frozen" || row.revision!==revision)throw Error("Caminhada congelada mudou");const file={id,blob,hash,filename:`caminhada-${row.createdAt.replace(/[:.]/g,"-")}.zip`};tx.objectStore("prepared").add(file);tx.objectStore("drafts").put({...row,state:"prepared",revision:revision+1});return file;});
}
export async function transport(id:string,status:string){await transaction(["drafts","transport"],async tx=>{if(!await req(tx.objectStore("drafts").get(id)))throw Error("Caminhada ausente");tx.objectStore("transport").add({id:crypto.randomUUID(),walkingId:id,status,at:new Date().toISOString()});});}
export type Prepared={id:string;blob:Blob;hash:string;filename:string};
export async function deleteExecution(id:string){return transaction(["drafts","media","chunks","prepared","transport","received"],async tx=>{
  const m=tx.objectStore("media"),items=await req(m.getAll()) as MediaItem[];
  for(const item of items.filter(v=>v.execution_id===id)){const parts=await req(tx.objectStore("chunks").index("mediaId").getAllKeys(item.id));for(const key of parts)tx.objectStore("chunks").delete(key);m.delete(item.id);}
  const receipts=await req(tx.objectStore("transport").getAll()) as {id:string;walkingId:string}[];for(const r of receipts)if(r.walkingId===id)tx.objectStore("transport").delete(r.id);
  tx.objectStore("drafts").delete(id);tx.objectStore("received").delete(id);tx.objectStore("prepared").delete(id);
  tx.objectStore("leases").delete(id);
});}
