// @vitest-environment node
import "fake-indexeddb/auto";
import { readFileSync } from "node:fs";
import { beforeEach, afterEach, it, expect, vi } from "vitest";
import * as db from "../lib/tactile/db";
import { hash, hashBlob, parsePackage, type Media } from "../lib/tactile/contract";
import { diagnoseExecution, preservationBlob, inspectMedia } from "../lib/tactile/integrity";
import { prepare } from "../lib/tactile/export";
import { buildArchive } from "../lib/tactile/archive";
beforeEach(async()=>{ await db.closeDb(); await new Promise<void>(res=>{const r=indexedDB.deleteDatabase(db.DB_NAME);r.onsuccess=()=>res();});
  vi.stubGlobal("Worker",class { onmessage: ((e:{data:unknown})=>void)|undefined; onerror: unknown; terminate() {} postMessage(data:Parameters<typeof buildArchive>[0] extends never ? never : {files:Parameters<typeof buildArchive>[0];manifest:Parameters<typeof buildArchive>[1]}) { void buildArchive(data.files,data.manifest).then(result=>this.onmessage?.({data:result})); } });
});
afterEach(async()=>{ await db.closeDb();vi.restoreAllMocks();vi.unstubAllGlobals(); });
async function setup() {
  await db.importParsed(await parsePackage(new Uint8Array(readFileSync("tests/fixtures/tactile/missions-profile-2.zip"))));
  const s=(await db.all<db.Snapshot>("snapshots"))[0]; if(!s?.mission.segments[0])throw Error("fixture");
  const w=await legacyStart(s,s.mission.segments[0].id);
  const record:Media={id:"photo",kind:"detail_photo",file:"media/photo.png",endpoint:null,purpose:"occurrence",origin:"file",legibility:"unconfirmed",media_sync:"unknown"};
  await db.createMedia(w.id,record); await db.appendChunk(record.id,0,new Blob(["original"]));
  return {w,s,record};
}
it("fresh acceptance preserves hash and counters even when UI snapshot predates finish",async()=>{
  const {w}=await setup();const stale=await db.get<db.MediaItem>("media","photo");expect(stale?.hash).toBeUndefined();
  await db.finishMedia("photo");await db.confirmMedia("photo");
  const fresh=await db.get<db.MediaItem>("media","photo");expect(fresh?.hash).toBe(await hashBlob(new Blob(["original"])));expect(fresh?.state).toBe("saved");expect(fresh?.bytes).toBe(8);
  await db.finalize(w.id);const first=await prepare(w.id);expect((await prepare(w.id)).hash).toBe(first.hash);expect((await diagnoseExecution(w.id))[0]?.status).toBe("verified");
});
it("reproduces old stale UI whole-object write losing hash; reports absent rather than divergent and preserves finalized replacement",async()=>{
  const {w,s}=await setup();const stale=await db.get<db.MediaItem>("media","photo");if(!stale)throw Error("fixture");
  await db.finishMedia("photo");await db.write("media",{...stale,state:"saved",record:{...stale.record,legibility:"confirmed"}});
  await db.finalize(w.id);await expect(prepare(w.id)).rejects.toThrow("ausente");
  const before=await db.get<db.Work>("executions",w.id);const original=await preservationBlob("photo");expect(await original.text()).toBe("original");
  const next=await legacyStart(s,w.execution.segment_id,w.id);expect(next.execution.supersedes_id).toBe(w.id);expect(await db.get("executions",w.id)).toEqual(before);expect((await db.get<db.MediaItem>("media","photo"))?.hash).toBeUndefined();
});
it("true corruption is never accepted or rehashed and available bytes can be preserved",async()=>{
  const {w}=await setup();await db.finishMedia("photo");const saved=await db.get<db.MediaItem>("media","photo");
  await db.write("chunks",{id:'["photo",0]',media_id:"photo",seq:0,blob:new Blob(["alterado"])});await db.finalize(w.id);
  expect((await diagnoseExecution(w.id))[0]?.status).toBe("divergent");await expect(prepare(w.id)).rejects.toThrow("divergente");expect((await db.get<db.MediaItem>("media","photo"))?.hash).toBe(saved?.hash);expect(await (await preservationBlob("photo")).text()).toBe("alterado");
});
it("size and missing chunks are classified separately",async()=>{
  const {w}=await setup();await db.finishMedia("photo");await db.write("chunks",{id:'["photo",0]',media_id:"photo",seq:0,blob:new Blob(["x"])});
  expect((await diagnoseExecution(w.id))[0]).toMatchObject({status:"inconsistent",actualBytes:1,expectedBytes:8});
});
it("finish detects independently changed counters during hashing instead of publishing stale hash",async()=>{
  await setup();const arrayBuffer=Blob.prototype.arrayBuffer;let injected=false;
  vi.spyOn(Blob.prototype,"arrayBuffer").mockImplementation(async function(this:Blob){
    if(!injected){injected=true;const d=await db.openDb();await new Promise<void>((res,rej)=>{const tx=d.transaction(["media","chunks"],"readwrite"),store=tx.objectStore("media"),r=store.get("photo");r.onsuccess=()=>{store.put({...r.result,chunks:2,bytes:9});tx.objectStore("chunks").add({id:'["photo",1]',media_id:"photo",seq:1,blob:new Blob(["x"])});};tx.oncomplete=()=>res();tx.onerror=()=>rej(tx.error);});}
    return arrayBuffer.call(this);
  });
  await expect(db.finishMedia("photo")).rejects.toThrow("mudou durante");expect((await db.get<db.MediaItem>("media","photo"))?.state).toBe("recording");
});
it("multipart Blob from IndexedDB hashes identically across 1MiB boundaries",async()=>{
  const {w}=await setup();const bytes=new Uint8Array(2*1024*1024+19);bytes.forEach((_,i)=>bytes[i]=i%251);
  await db.appendChunk("photo",1,new Blob([bytes.slice(0,100)]));await db.appendChunk("photo",2,new Blob([bytes.slice(100)]));
  await db.finishMedia("photo");expect((await db.get<db.MediaItem>("media","photo"))?.hash).toBe(hash(new Uint8Array([...new TextEncoder().encode("original"),...bytes])));
  await db.finalize(w.id);await expect(db.appendChunk("photo",3,new Blob(["late"]))).rejects.toThrow();expect((await diagnoseExecution(w.id))[0]?.status).toBe("verified");
});
it("indexed diagnosis never loads unrelated chunks and hashes execution media sequentially",async()=>{
  const {w,record}=await setup();await db.finishMedia("photo");
  await db.createMedia(w.id,{...record,id:"second",file:"media/second.png"});await db.appendChunk("second",0,new Blob(["second"]));await db.finishMedia("second");
  const connection=await db.openDb();await new Promise<void>((res,rej)=>{const tx=connection.transaction("chunks","readwrite");tx.objectStore("chunks").add({id:'["unrelated",0]',media_id:"unrelated",seq:0,blob:new Blob(["large other collection"])});tx.oncomplete=()=>res();tx.onabort=()=>rej(tx.error);});
  const all=vi.spyOn(db,"all"),chunks=vi.spyOn(db,"mediaChunks");let active=0,max=0;const original=Blob.prototype.arrayBuffer;
  vi.spyOn(Blob.prototype,"arrayBuffer").mockImplementation(async function(this:Blob){active++;max=Math.max(max,active);await new Promise(r=>setTimeout(r,5));try{return await original.call(this);}finally{active--;}});
  expect((await diagnoseExecution(w.id)).map(d=>d.status)).toEqual(["verified","verified"]);expect(max).toBe(1);expect(all).not.toHaveBeenCalled();expect(chunks.mock.calls.map(c=>c[0])).toEqual(["photo","second"]);
  expect((await db.mediaChunks("photo")).map(c=>c.media_id)).toEqual(["photo"]);
});
it("media query retains unexpected extra and missing sequence parts for diagnosis and preservation",async()=>{
  await setup();await db.finishMedia("photo");await db.write("chunks",{id:'["photo",2]',media_id:"photo",seq:2,blob:new Blob(["extra"])});
  expect(await inspectMedia("photo","Foto 1")).toMatchObject({status:"inconsistent",actualChunks:2,expectedChunks:1});expect(await (await preservationBlob("photo")).text()).toBe("originalextra");
  const d=await db.openDb();await new Promise<void>(res=>{const tx=d.transaction("chunks","readwrite");tx.objectStore("chunks").delete('["photo",0]');tx.oncomplete=()=>res();});
  expect((await inspectMedia("photo","Foto 1")).status).toBe("inconsistent");expect(await (await preservationBlob("photo")).text()).toBe("extra");
});
/** These exchange/integrity scenarios predate the complete-only presentation flow. */
async function legacyStart(...args: Parameters<typeof db.start>) {
  const w = await db.start(...args);
  delete w.complete_flow;
  await db.write("executions", w);
  return w;
}

