// @vitest-environment node
import "fake-indexeddb/auto";
import { beforeEach,it,expect } from "vitest";
import * as store from "../lib/walking/store";
import { missionZip } from "../../tests/walking-fixture";
import { parseWalking } from "../lib/walking/contract";
import { hash } from "../lib/tactile/contract";
beforeEach(async()=>{await store.closeDb();await new Promise<void>((yes,no)=>{const r=indexedDB.deleteDatabase(store.DB_NAME);r.onsuccess=()=>yes();r.onerror=()=>no(r.error);});});
it("photo full-source slice recovery is exact original size/hash and read-only, divergence remains blocked",async()=>{
 const parsed=await parseWalking(missionZip());await store.importWalking(parsed);const snapshot=(await store.all<store.MissionSnapshot>("missions"))[0];if(!snapshot)throw Error("Snapshot absent");const row=await store.create(store.planFromSnapshot(snapshot));
 const bytes=new Uint8Array(1024*1024+123);for(let i=0;i<bytes.length;i++)bytes[i]=i%251;
 const id="synthetic-photo";await store.mediaStorage.createMedia(row.id,{id,kind:"detail_photo",file:"media/photo.png",endpoint:null,purpose:"occurrence",origin:"file",legibility:"unconfirmed",media_sync:"unknown"});
 for(let i=0;i<bytes.length;i+=1024*1024)await store.mediaStorage.appendChunk(id,Math.floor(i/(1024*1024)),new Blob([bytes.slice(i,i+1024*1024)],{type:"image/png"}));
 await store.mediaStorage.finishMedia(id,{},hash(bytes));
 const ref=await store.get("media",id);
 // Model WebKit returning the full original source for each persisted source-backed part.
 await store.transaction(["chunks"],async tx=>{for(let seq=0;seq<2;seq++)tx.objectStore("chunks").put({id:JSON.stringify([id,seq]),mediaId:id,seq,blob:new Blob([bytes],{type:"image/png"})});});
 const originalParts=await store.all<{blob:Blob}>("chunks");
 const recovered=await store.verifiedBlob(id);expect(recovered.size).toBe(bytes.length);expect(hash(new Uint8Array(await recovered.arrayBuffer()))).toBe(hash(bytes));expect(await store.get("media",id)).toEqual(ref);expect((await store.all<{blob:Blob}>("chunks")).map(p=>p.blob.size)).toEqual(originalParts.map(p=>p.blob.size));
 const diagnosis=await store.diagnose(row.id);expect(diagnosis[0]?.status).toBe("recovered_readonly");expect(await store.get("media",id)).toEqual(ref);
 const wrong=bytes.slice();wrong[0]=255;
 await store.transaction(["chunks"],async tx=>{for(let seq=0;seq<2;seq++)tx.objectStore("chunks").put({id:JSON.stringify([id,seq]),mediaId:id,seq,blob:new Blob([wrong],{type:"image/png"})});});
 await expect(store.verifiedBlob(id)).rejects.toThrow("Hash");expect(await store.get("media",id)).toEqual(ref);
});
