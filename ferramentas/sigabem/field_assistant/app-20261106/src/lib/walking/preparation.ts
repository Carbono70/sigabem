import { freeze, get, savePrepared, verifiedBlob, type Prepared } from "./store";
import type { WalkingDraft } from "./model";
import { walkingAdapter } from "./serialization";
import { hashBlob } from "../tactile/contract";
import { parseWalking } from "./contract";
export type WalkingExchangeAdapter={files:(frozen:Readonly<WalkingDraft>,readVerified:(id:string)=>Promise<Blob>)=>Promise<{files:{name:string;blob:Blob}[];manifest:Record<string,unknown>}>};
export async function prepareWalking(id:string,adapter:WalkingExchangeAdapter | undefined=walkingAdapter):Promise<Prepared>{
  const snapshot=await get<WalkingDraft>("drafts",id);if(!adapter || (!snapshot?.plan.mission && adapter===walkingAdapter))throw Error("ZIP aguarda uma missão Caminhada canônica; originais locais preservados.");
  const old=await get<Prepared>("prepared",id);if(old){if(await hashBlob(old.blob)!==old.hash)throw Error("Hash do ZIP preparado divergente");return old;}
  let row=await get<WalkingDraft>("drafts",id);if(!row)throw Error("Caminhada ausente");
  if(row.state==="draft")row=await freeze(id,row.revision);
  const payload=await adapter.files(row,verifiedBlob);
  const result=await new Promise<{blob:Blob;hash:string}>((resolve,reject)=>{
    const worker=new Worker(new URL("../tactile/archive.worker.ts",import.meta.url),{type:"module"});
    worker.onmessage=e=>{worker.terminate();if(e.data.error)reject(Error(e.data.error));else resolve(e.data);};
    worker.onerror=()=>{worker.terminate();reject(Error("Falha no ZIP; originais preservados"));};worker.postMessage(payload);
  });
  await parseWalking(new Uint8Array(await result.blob.arrayBuffer()));
  return savePrepared(id,row.revision,result.blob,result.hash);
}
