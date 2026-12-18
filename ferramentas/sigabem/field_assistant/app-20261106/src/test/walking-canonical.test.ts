// @vitest-environment node
import "fake-indexeddb/auto";
import { beforeEach,expect,it,vi } from "vitest";
import { fixtureMission,missionZip,pack } from "../../tests/walking-fixture";
import { parseWalking,validateExecution,validateMission,telemetrySchema } from "../lib/walking/contract";
import * as store from "../lib/walking/store";
import { WalkingController } from "../lib/walking/controller";
import { completed } from "../lib/walking/model";
import { walkingAdapter,telemetry } from "../lib/walking/serialization";
import { buildArchive } from "../lib/tactile/archive";
import { hash } from "../lib/tactile/contract";
import { initialSensors } from "../lib/tactile/sensors";
beforeEach(async()=>{await store.closeDb();await new Promise<void>((yes,no)=>{const r=indexedDB.deleteDatabase(store.DB_NAME);r.onsuccess=()=>yes();r.onerror=()=>no(r.error);});});
async function setup(persist=store.update){const parsed=await parseWalking(missionZip());await store.importWalking(parsed);const snapshot=(await store.all<store.MissionSnapshot>("missions"))[0];if(!snapshot)throw Error("fixture absent");const row=await store.create(store.planFromSnapshot(snapshot)),id=crypto.randomUUID();let time=0;
  await store.mediaStorage.createMedia(row.id,{id,kind:"video",file:`media/${id}.webm`,endpoint:null,purpose:"video",origin:"app",legibility:"unconfirmed",media_sync:"monotonic"});
  const stop=vi.fn(async()=>{await store.mediaStorage.appendChunk(id,0,new Blob([new Uint8Array([0x1a,0x45,0xdf,0xa3,0])],{type:"video/webm"}));await store.mediaStorage.finishMedia(id,{duration_s:time/1000});});
  const c=new WalkingController(row,{origin:()=>({media_id:id,media_t_ms:0,observed_at:"2026-11-08T09:00:00Z"}),observe:()=>({media_id:id,media_t_ms:time,observed_at:new Date(Date.parse("2026-11-08T09:00:00Z")+time).toISOString()}),stop},persist);await c.confirmStart();await c.begin();return {c,id,stop,set:(n:number)=>{time=n;}};
}
it("walking envelope is schema2/module1, original mission roundtrips with unknown additive data and absent email",async()=>{
  const mission={...fixtureMission,extra:{preserved:"literal"}};const parsed=await parseWalking(missionZip(mission));expect(parsed.manifest).toMatchObject({schema_version:2,module_version:1,module_id:"walking"});expect(parsed.missions[0]).toEqual(mission);expect((await store.list()).length).toBe(0);expect((await store.all("missions")).length).toBe(0);
});
it("preview persists nothing; explicit import is idempotent and conflicts rollback every mission/package",async()=>{
  const parsed=await parseWalking(missionZip());expect(await store.all("missions")).toEqual([]);await store.importWalking(parsed);await store.importWalking(parsed);expect(await store.all("missions")).toHaveLength(1);
  const changed=await parseWalking(missionZip({...fixtureMission,title:"Different identity content"}));await expect(store.importWalking(changed)).rejects.toThrow("conteúdo diferente");expect((await store.all<store.MissionSnapshot>("missions"))[0]?.mission.title).toBe(fixtureMission.title);expect(await store.all("packages")).toHaveLength(1);
});
it("requires canonical waypoint uniqueness, coordinates and schema; start/end may share same point",()=>{
  expect(()=>validateMission({...fixtureMission,planned:{...fixtureMission.planned,end:fixtureMission.planned.start}})).not.toThrow();
  expect(()=>validateMission({...fixtureMission,planned:{...fixtureMission.planned,waypoints:[fixtureMission.planned.waypoints[0],fixtureMission.planned.waypoints[0]]}})).toThrow("duplicados");
  expect(()=>validateMission({...fixtureMission,planned:{...fixtureMission.planned,start:{id:"x",label:"x",coordinates:[181,0]}}})).toThrow();
});
it("skipped waypoint remains absent; later manual passage yields partial even with arrived true; tie accepted",async()=>{
  const {c,id,set}=await setup();await c.passage("p2");await expect(c.passage("p1")).rejects.toThrow("ordem");set(6000);await c.finish(true);await store.confirmMedia(id);await c.accept(c.draft.takes[0]?.id ?? "");expect(completed(c.draft.plan,c.draft.takes[0] as typeof c.draft.takes[number])).toBe(false);const row=await store.freeze(c.draft.id,c.draft.revision);const payload=await walkingAdapter.files(row,store.verifiedBlob),zip=await buildArchive(payload.files,payload.manifest),parsed=await parseWalking(new Uint8Array(await zip.blob.arrayBuffer()));expect(parsed.executions[0]?.status).toBe("partial");expect(parsed.executions[0]?.events.filter(e=>e.type==="passage").map(e=>e.point_id)).toEqual(["p2"]);expect(parsed.executions[0]?.events[1]?.elapsed_ms).toBe(0);
});
it("partial finish before arrival exports with zero photos/GPS; original video and full mission/hash retained",async()=>{
  const {c,id,set}=await setup();set(2000);await c.finish(false);await store.confirmMedia(id);await c.accept(c.draft.takes[0]?.id ?? "");const row=await store.freeze(c.draft.id,c.draft.revision),payload=await walkingAdapter.files(row,store.verifiedBlob),zip=await buildArchive(payload.files,payload.manifest);const parsed=await parseWalking(new Uint8Array(await zip.blob.arrayBuffer())),e=parsed.executions[0];expect(e).toMatchObject({status:"partial",telemetry_file:null,recording:{duration_ms:2000}});expect(e?.events.at(-1)).toMatchObject({arrived:false,elapsed_ms:2000});expect(e?.media).toHaveLength(1);expect(parsed.missions[0]).toEqual(fixtureMission);const m=e?.media[0];if(!m)throw Error("media absent");expect(hash(parsed.files[m.file] ?? new Uint8Array())).toBe(m.sha256);
  await store.savePrepared(row.id,row.revision,zip.blob,zip.hash);expect((await store.get<store.Prepared>("prepared",row.id))?.hash).toBe(zip.hash);
});
it("completed requires all manual passages, stop and arrived true; blockage without photo does not block",async()=>{
  const {c,id,set}=await setup();set(1000);const o=await c.mark("obstáculo");await c.patchOccurrence(c.draft.takes[0]?.id ?? "",o,{blocked:true,pointId:"p1",detour:true});set(2000);await c.passage("p1");set(4000);await c.passage("p2");set(6000);await c.finish(true);await store.confirmMedia(id);await c.accept(c.draft.takes[0]?.id ?? "");const row=await store.freeze(c.draft.id,c.draft.revision),payload=await walkingAdapter.files(row,store.verifiedBlob),zip=await buildArchive(payload.files,payload.manifest),p=await parseWalking(new Uint8Array(await zip.blob.arrayBuffer())),e=p.executions[0];expect(e?.status).toBe("completed");expect(e?.events.find(e=>e.type==="blockage")?.point_id).toBe("p1");expect(e?.events.find(e=>e.type==="occurrence")?.category).toBe("obstacle");expect(e?.events.filter(e=>e.type==="passage").map(e=>e.elapsed_ms)).toEqual([2000,4000]);if(!e)throw Error("execution absent");expect(()=>validateExecution({...e,events:e.events.map(v=>v.type==="finish" ? {...v,arrived:false}:v)},fixtureMission)).toThrow("Conclusão");
});
it("new attempt creates new execution, old identity/bytes preserved; controller refuses second take",async()=>{
  const {c,set}=await setup();set(1000);await c.finish(false);await expect(c.begin()).rejects.toThrow("nova execução");const next=await store.create(c.draft.plan);expect(next.id).not.toBe(c.draft.id);expect((await store.get<typeof c.draft>("drafts",c.draft.id))?.takes).toHaveLength(1);expect(next.takes).toEqual([]);
});
it("freeze reads fresh duration, accepted refs and bytes; update cannot bypass freeze",async()=>{
  const {c,id,set}=await setup();set(1000);await c.finish(false);await store.confirmMedia(id);await c.accept(c.draft.takes[0]?.id ?? "");await expect(store.update(c.draft.id,c.draft.revision,row=>({...row,state:"frozen"}))).rejects.toThrow("congelamento");await store.transaction(["chunks"],async tx=>tx.objectStore("chunks").put({id:JSON.stringify([id,0]),mediaId:id,seq:0,blob:new Blob(["wrong"])}));await expect(store.freeze(c.draft.id,c.draft.revision)).rejects.toThrow("divergente");
});
it("failed begin retry never reanimates recorder; interrupted reload preserved",async()=>{
  let fail=true;const override:typeof store.update=async(...args)=>{if(args[2]((await store.get("drafts",args[0])) as Parameters<Parameters<typeof store.update>[2]>[0]).takes.length && fail){fail=false;throw Error("failure");}return store.update(...args);};
  await expect(setup(override)).rejects.toThrow("failure");const rows=await store.list();expect(rows[0]?.takes).toEqual([]);
});
it("failed finish retries exact observed integer time and STOP once, never ghost recording",async()=>{
  let fail=false;const {c,set,stop}=await setup(async(...args)=>{if(fail){fail=false;throw Error("failure");}return store.update(...args);});set(2000);fail=true;await expect(c.finish(false)).rejects.toThrow();set(6000);await c.retry();expect(c.draft.takes[0]?.marks.at(-1)).toMatchObject({ms:2000,arrived:false});expect(c.draft.takes[0]?.state).toBe("stopped");expect(stop).toHaveBeenCalledOnce();expect(c.recording).toBe(false);
});
it("deletion cascades one execution/chunks/export/transport; mission/shared packages/other execution remain; stale writes fenced",async()=>{
  const {c,id,set}=await setup();set(1000);await c.finish(false);const second=await store.create(c.draft.plan);await store.transport(c.draft.id,"download");await store.transaction(["prepared"],async tx=>tx.objectStore("prepared").add({id:c.draft.id,blob:new Blob(["synthetic"])}));await store.deleteExecution(c.draft.id);expect(await store.get("media",id)).toBeUndefined();expect(await store.all("chunks")).toEqual([]);expect(await store.get("prepared",c.draft.id)).toBeUndefined();expect(await store.all("transport")).toEqual([]);expect(await store.get("drafts",second.id)).toBeDefined();expect(await store.all("missions")).toHaveLength(1);expect(await store.all("packages")).toHaveLength(1);await expect(store.update(c.draft.id,c.draft.revision,row=>row)).rejects.toThrow("ausente");await expect(store.mediaStorage.createMedia(c.draft.id,{id:"late",kind:"video",file:"media/late.webm",endpoint:null,purpose:"video",origin:"app",legibility:"unconfirmed",media_sync:"unknown"})).rejects.toThrow("ausente");
});
it("active session ownership refuses another tab; expired lease fences writes; release cannot remove new owner",async()=>{
  const {c}=await setup(),release=await store.acquireSession(c.draft.id);await expect(store.acquireSession(c.draft.id)).rejects.toThrow("outra aba");await store.transaction(["leases"],async tx=>tx.objectStore("leases").put({id:c.draft.id,token:"other-owner",expires:Date.now()+30000}));await expect(c.saveSensors(initialSensors(c.draft.id))).rejects.toThrow("propriedade");await release();expect((await store.get<{token:string}>("leases",c.draft.id))?.token).toBe("other-owner");
});
it("telemetry only selected synchronized stream, integer range and real accuracy; no fabricated GPS/steps",async()=>{
  const {c,id}=await setup(),sensors=initialSensors(c.draft.id);const sample={t_ms:2000,longitude:-43.1,latitude:-22.9,accuracy_m:12,altitude_m:null,altitude_accuracy_m:null,altitude_reference:"unknown" as const,altitude_source:"unknown" as const,timestamp:"2026-11-08T09:00:02Z"};sensors.streams=[{media_id:id,time_origin:null,sync:"monotonic",samples:[sample,{...sample,t_ms:6001},{t_ms:1000,timestamp:sample.timestamp,longitude:sample.longitude,latitude:sample.latitude,altitude_m:null,altitude_accuracy_m:null,altitude_reference:"unknown",altitude_source:"unknown"}],gaps:[]},{media_id:"other",time_origin:null,sync:"monotonic",samples:[sample],gaps:[]}];c.draft.sensors=sensors;const t=telemetry(c.draft,id,6000);expect(t?.samples.map(s=>s.elapsed_ms)).toEqual([1000,2000]);expect(t?.samples[0]?.position).toBeNull();expect(t?.samples[1]?.position?.accuracy_m).toBe(12);expect(t?.samples[1]?.steps).toBeNull();expect(()=>telemetrySchema.parse({...t,samples:[{elapsed_ms:0,position:{coordinates:[1,1],accuracy_m:-1}}]})).toThrow();
});
it("results receiver validates event intervals/order, media links/operator/hash and idempotent IDs",async()=>{
  const {c,id,set}=await setup();set(1000);await c.finish(false);await store.confirmMedia(id);await c.accept(c.draft.takes[0]?.id ?? "");const row=await store.freeze(c.draft.id,c.draft.revision),payload=await walkingAdapter.files(row,store.verifiedBlob),zip=await buildArchive(payload.files,payload.manifest),parsed=await parseWalking(new Uint8Array(await zip.blob.arrayBuffer())),e=parsed.executions[0];if(!e)throw Error("execution absent");
  const received={...e,id:"received-copy"},result=await parseWalking(pack({"results.json":{missions:[fixtureMission],executions:[received]},...Object.fromEntries(e.media.map(m=>[m.file,parsed.files[m.file]]))},"results"));await store.importWalking(result);await store.importWalking(result);expect(await store.all("received")).toHaveLength(1);expect(()=>validateExecution({...e,operator_id:"wrong"},fixtureMission)).toThrow("Identidade");expect(()=>validateExecution({...e,events:[...e.events,{id:"o",type:"occurrence",category:"other",elapsed_ms:1001}]},fixtureMission)).toThrow("duração");expect(()=>validateExecution({...e,events:[{...e.events[0],photo_ids:["absent"]},...e.events.slice(1)]},fixtureMission)).toThrow("Foto");
});
