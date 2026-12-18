// @vitest-environment node
import "fake-indexeddb/auto";
import { readFileSync } from "node:fs";
import { beforeEach, afterEach, expect, it, vi } from "vitest";
import * as db from "../lib/tactile/db";
import { parsePackage, type Media } from "../lib/tactile/contract";
import { executionDate, newestExecutions } from "../lib/tactile/execution-presentation";
beforeEach(async () => { await db.closeDb(); await new Promise<void>(resolve => { const r=indexedDB.deleteDatabase(db.DB_NAME); r.onsuccess=()=>resolve(); }); });
afterEach(async () => { vi.restoreAllMocks(); await db.closeDb(); });
async function seed() {
  await db.importParsed(await parsePackage(new Uint8Array(readFileSync("tests/fixtures/tactile/missions-profile-2.zip"))));
  const s=(await db.all<db.Snapshot>("snapshots"))[0]; if (!s?.mission.segments[0]) throw Error("fixture");
  const a=await db.start(s,s.mission.segments[0].id), b=await db.start(s,s.mission.segments[0].id,a.id);
  for (const [work,id] of [[a,"a-media"],[b,"b-media"]] as const) {
    const record: Media={id,kind:"video",file:`media/${id}.webm`,endpoint:null,purpose:"video",origin:"app",legibility:"unconfirmed",media_sync:"unknown"};
    await db.createMedia(work.id,record); await db.appendChunk(id,0,new Blob([id])); await db.transport(work.id,"synthetic");
  }
  return {a,b,s};
}
it.each(["draft","finalized","prepared"] as const)("deletes %s including abandoned capture; preserves sibling, mission and supersedes",async state=>{
  const {a,b}=await seed(); const d=await db.openDb();
  await new Promise<void>(resolve=>{const tx=d.transaction(["executions","exports","chunks"],"readwrite");tx.objectStore("executions").put({...a,state});tx.objectStore("exports").put({id:a.id,blob:new Blob(["ZIP"])});tx.objectStore("chunks").add({id:"extra",media_id:"a-media",seq:9,blob:new Blob(["extra"])});tx.oncomplete=()=>resolve();});
  const snapshots=await db.all("snapshots"), packages=await db.all("packages"), other=await db.get("executions",b.id);
  expect(await db.deleteExecution(a.id)).toBe(true);
  expect(await db.get("executions",a.id)).toBeUndefined(); expect(await db.get("exports",a.id)).toBeUndefined();
  expect((await db.all<db.MediaItem>("media")).map(m=>m.id)).toEqual(["b-media"]);
  expect((await db.mediaChunks("a-media"))).toHaveLength(0); expect(await (await db.mediaBlob("b-media")).text()).toBe("b-media");
  expect((await db.all<{execution_id:string}>("transport")).map(t=>t.execution_id)).toEqual([b.id]);
  expect(await db.get("executions",b.id)).toEqual(other);expect(b.execution.supersedes_id).toBe(a.id);
  expect(await db.all("snapshots")).toEqual(snapshots);expect(await db.all("packages")).toEqual(packages);
  expect(await db.deleteExecution(a.id)).toBe(false);
});
it("rollback retains all owned records after an injected transaction error",async()=>{
  const {a}=await seed();const before=await db.get("executions",a.id);
  const original=IDBObjectStore.prototype.delete;
  vi.spyOn(IDBObjectStore.prototype,"delete").mockImplementation(function(this:IDBObjectStore,key:IDBValidKey|IDBKeyRange){if(this.name==="exports"){this.transaction.abort();throw Error("synthetic rollback");}return original.call(this,key);});
  await expect(db.deleteExecution(a.id)).rejects.toThrow();
  expect(await db.get("executions",a.id)).toEqual(before);expect(await (await db.mediaBlob("a-media")).text()).toBe("a-media");expect((await db.all("transport"))).toHaveLength(2);
});
it("late stale writes and transport cannot recreate deleted execution or its media",async()=>{
  const {a}=await seed();const media=await db.get<db.MediaItem>("media","a-media");if(!media)throw Error("fixture");
  await db.deleteExecution(a.id);
  await expect(db.saveWork(a)).rejects.toThrow();await expect(db.createMedia(a.id,media.record)).rejects.toThrow();
  await expect(db.appendChunk(media.id,1,new Blob(["late"]))).rejects.toThrow();await expect(db.finishMedia(media.id)).rejects.toThrow();
  await expect(db.transport(a.id,"late")).rejects.toThrow();await db.interruptMedia(media.id);
  await expect(db.write("media",media)).rejects.toThrow();await expect(db.write("executions",a)).rejects.toThrow();
  expect(await db.get("executions",a.id)).toBeUndefined();expect(await db.mediaChunks(media.id)).toHaveLength(0);
});
it("serializes a chunk write before deletion and refuses writes afterwards",async()=>{
  const {a}=await seed();
  const r=await Promise.allSettled([db.appendChunk("a-media",1,new Blob(["race"])),db.deleteExecution(a.id)]);
  // Fallback rejects competing operation rather than interleaving; explicit retry remains safe.
  if(r[1]?.status==="rejected")await db.deleteExecution(a.id);
  expect(await db.get("executions",a.id)).toBeUndefined();expect(await db.mediaChunks("a-media")).toHaveLength(0);
  await expect(db.appendChunk("a-media",2,new Blob(["late"]))).rejects.toThrow();
});
it("formats local creation date with seconds and sorts valid newest first without altering IDs",()=>{
  const d=new Date(2026,10,7,13,2,3);expect(executionDate(d.toISOString())).toBe("07/11/2026 13:02:03");
  expect(executionDate("invalid legacy")).toBe("Data de criação não disponível");expect(executionDate(null)).toBe("Data de criação não disponível");
  const rows=[{id:"old",execution:{captured_at:"2026-11-06T10:00:00Z"}},{id:"invalid",execution:{captured_at:"invalid"}},{id:"new",execution:{captured_at:"2026-11-07T10:00:00Z"}}] as db.Work[];
  expect(newestExecutions(rows).map(w=>w.id)).toEqual(["new","old","invalid"]);expect(rows[0]?.id).toBe("old");
});
