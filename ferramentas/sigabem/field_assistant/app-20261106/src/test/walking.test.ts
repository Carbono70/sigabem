// @vitest-environment node
import "fake-indexeddb/auto";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { WalkingController } from "../lib/walking/controller";
import { completed, occurrenceCategories, submodes, validatePlan, type WalkingPlan } from "../lib/walking/model";
import * as store from "../lib/walking/store";
import { initialSensors } from "../lib/tactile/sensors";
import { observedTrace } from "../lib/walking/trace";
import { prepareWalking } from "../lib/walking/preparation";
import { hashBlob } from "../lib/tactile/contract";
const plan:WalkingPlan={id:"synthetic",title:"Ensaio sintético",submode:"Caminho acessível",circuit:false,start:{label:"Porta"},end:{label:"Saída"},points:[{id:"p1",label:"Ponto um"},{id:"p2",label:"Ponto dois"}]};
beforeEach(async()=>{await store.closeDb();await new Promise<void>((resolve,reject)=>{const r=indexedDB.deleteDatabase(store.DB_NAME);r.onsuccess=()=>resolve();r.onerror=()=>reject(r.error);});});
async function setup(override?:typeof store.update){
  let time=0;const row=await store.create(plan),id=crypto.randomUUID();
  await store.mediaStorage.createMedia(row.id,{id,kind:"video",file:`media/${id}.webm`,endpoint:null,purpose:"video",origin:"app",legibility:"unconfirmed",media_sync:"monotonic"});
  const stop=vi.fn(async()=>{await store.mediaStorage.appendChunk(id,0,new Blob(["synthetic-only"]));await store.mediaStorage.finishMedia(id,{duration_s:time/1000});});
  const capture={origin:()=>({media_id:id,media_t_ms:0,observed_at:"2026-11-08T09:00:00Z"}),observe:()=>({media_id:id,media_t_ms:time,observed_at:"2026-11-08T09:00:00Z"}),stop};
  const c=new WalkingController(row,capture,override);await c.confirmStart();return {c,id,stop,set:(ms:number)=>{time=ms;}};
}
describe("walking local preparation",()=>{
  it("uses exact submodes/categories and accepts plans without tactile segments or suggested lines",()=>{
    expect(submodes).toEqual(["Caminho acessível","Circulação geral"]);
    expect(occurrenceCategories).toEqual(["degrau/escada","rampa","piso irregular","passagem estreita","obstáculo","travessia","outra"]);
    expect(()=>validatePlan(plan)).not.toThrow();expect(()=>validatePlan({...plan,circuit:true,points:[]})).not.toThrow();
    expect(()=>validatePlan({...plan,points:[plan.points[0] as WalkingPlan["points"][number],plan.points[0] as WalkingPlan["points"][number]]})).toThrow("únicos");
  });
  it("requires explicit start; GPS cannot advance ordered passages; increasing integer clocks and accepted full video",async()=>{
    const {c,id,set}=await setup();await c.begin();await expect(c.passage()).rejects.toThrow("relógio");
    set(2000.8);await c.passage();set(4000);await c.passage();set(6000);await c.passage();
    expect(c.draft.takes[0]?.marks.map(m=>m.ms)).toEqual([0,2000,4000,6000]);expect(completed(plan,c.draft.takes[0] as NonNullable<typeof c.draft.takes[0]>)).toBe(true);
    await expect(c.accept(c.draft.takes[0]?.id ?? "")).rejects.toThrow("salvo");
    await store.confirmMedia(id);await c.retry();
    await store.confirmMedia(id);await c.accept(c.draft.takes[0]?.id ?? "");const frozen=await store.freeze(c.draft.id,c.draft.revision);expect(frozen.state).toBe("frozen");
    await expect(store.update(frozen.id,frozen.revision,r=>r)).rejects.toThrow("congelada");await expect(store.mediaStorage.appendChunk(id,1,new Blob(["late"]))).rejects.toThrow();
  });
  it("begin failure retry retains interrupted original, never creates a ghost recording",async()=>{
    let fail=false;const {c,stop}=await setup(async(...args)=>{if(fail){fail=false;throw Error("IDB failure");}return store.update(...args);});fail=true;
    await expect(c.begin()).rejects.toThrow("IDB failure");expect(stop).toHaveBeenCalledOnce();await c.retry();expect(c.draft.takes[0]?.state).toBe("interrupted");expect(c.recording).toBe(false);
    await expect(c.accept(c.draft.takes[0]?.id ?? "")).rejects.toThrow("incompleto");
  });
  it("failed passage retry keeps observed instant even after clock advances",async()=>{
    let fail=false;const {c,set}=await setup(async(...args)=>{if(fail){fail=false;throw Error("write failed");}return store.update(...args);});await c.begin();set(2000);fail=true;
    await expect(c.passage()).rejects.toThrow();set(9999);await c.retry();expect(c.draft.takes[0]?.marks.at(-1)?.ms).toBe(2000);
  });
  it("failed final ledger retry retains finish and stopped media, no invented interruption",async()=>{
    let fail=false;const {c,set}=await setup(async(...args)=>{if(fail){fail=false;throw Error("write failed");}return store.update(...args);});await c.begin();set(2000);await c.passage();set(4000);await c.passage();set(6000);fail=true;
    await expect(c.passage()).rejects.toThrow();set(9000);await c.retry();expect(c.draft.takes[0]?.state).toBe("stopped");expect(c.draft.takes[0]?.marks.at(-1)?.ms).toBe(6000);
  });
  it("occurrence owns point/time before await, blocks same-time passage, optional absent photo never blocks",async()=>{
    const {c,set}=await setup();await c.begin();set(1000);const marking=c.mark("obstáculo");set(2000);await expect(c.passage()).rejects.toThrow("pendência");const id=await marking;
    expect(c.draft.takes[0]?.occurrences[0]).toMatchObject({id,ms:1000,pointIndex:0,photoIds:[]});set(1000);await expect(c.passage()).rejects.toThrow("relógio");set(2000);await c.passage();
    expect(c.draft.takes[0]?.occurrences[0]?.pointIndex).toBe(0);
  });
  it("queued occurrence patches survive slow IDB, failure and retry without replacing other fields",async()=>{
    let fail=false;const {c,set}=await setup(async(...args)=>{await new Promise(resolve=>setTimeout(resolve,5));if(fail){fail=false;throw Error("failed");}return store.update(...args);});await c.begin();set(500);const id=await c.mark(),take=c.draft.takes[0]?.id ?? "";
    fail=true;const a=c.patchOccurrence(take,id,{blocked:true}),b=c.patchOccurrence(take,id,{detour:true}),d=c.patchOccurrence(take,id,{note:"Desvio observado"});await Promise.allSettled([a,b,d]);await c.retry();
    expect(c.draft.takes[0]?.occurrences[0]).toMatchObject({blocked:true,detour:true,note:"Desvio observado",ms:500});
  });
  it("reload interrupts old clock and concurrent stale revision cannot recreate or overwrite",async()=>{
    const {c}=await setup();await c.begin();const old=c.draft;const resumed=new WalkingController(old,{observe:()=>null,stop:async()=>{}});await resumed.resume();expect(resumed.draft.takes[0]?.state).toBe("interrupted");
    await expect(c.mark()).rejects.toThrow("Outra aba");expect((await store.get<typeof old>("drafts",old.id))?.takes[0]?.occurrences).toEqual([]);
  });
  it("atomic rollback keeps owner and chunks unchanged",async()=>{
    const {c,id}=await setup();await expect(store.transaction(["drafts","media"],async tx=>{tx.objectStore("drafts").delete(c.draft.id);tx.objectStore("media").delete(id);throw Error("rollback");})).rejects.toThrow("rollback");expect(await store.get("drafts",c.draft.id)).toBeDefined();expect(await store.get("media",id)).toBeDefined();
  });
  it("fresh integrity rejects changed bytes; no hashes rewritten; no provisional exchange ZIP",async()=>{
    const {c,id,set}=await setup();await c.begin();set(2000);await c.passage();set(4000);await c.passage();set(6000);await c.passage();await store.confirmMedia(id);await c.accept(c.draft.takes[0]?.id ?? "");
    const before=await store.get<{hash:string}>("media",id);await store.transaction(["chunks"],async tx=>{tx.objectStore("chunks").put({id:JSON.stringify([id,0]),mediaId:id,seq:0,blob:new Blob(["divergent"])});});
    await expect(store.freeze(c.draft.id,c.draft.revision)).rejects.toThrow("divergente");expect((await store.get<{hash:string}>("media",id))?.hash).toBe(before?.hash);expect((await store.diagnose(c.draft.id))[0]?.status).toBe("unverified");await expect(prepareWalking(c.draft.id,undefined)).rejects.toThrow("aguarda");
    expect(before?.hash).toBe(await hashBlob(new Blob(["synthetic-only"])));
  });
  it("observed GPS separates takes, preserves precision and breaks at missing precision/source gaps",()=>{
    const sensors=initialSensors("local");const sample=(t:number,accuracy:number | undefined)=>({t_ms:t,timestamp:"2026-11-08T09:00:00Z",latitude:-22.9,longitude:-43.1,...(accuracy===undefined?{}:{accuracy_m:accuracy}),altitude_m:null,altitude_accuracy_m:null,altitude_reference:"unknown" as const,altitude_source:"unknown" as const});
    sensors.streams=[{media_id:"video",time_origin:null,sync:"monotonic",samples:[sample(0,10),sample(1000,20),sample(2000,undefined),sample(3000,100),sample(4000,110)],gaps:[]}];
    const trace=observedTrace(sensors);expect(trace.lines).toHaveLength(2);expect(trace.unlocated).toBe(1);expect(trace.fixes.map(f=>f.accuracy)).toEqual([10,20,100,110]);
    sensors.streams[0]?.gaps.push({start_ms:500,end_ms:800,reason:"gps_unavailable"});expect(observedTrace(sensors).lines).toHaveLength(1);
  });
  it("duplicate passage and concurrent STOP retain one manual event without completing interrupted route",async()=>{
    const {c,set,stop}=await setup();await c.begin();set(2000);const passage=c.passage();await expect(c.passage()).rejects.toThrow("pendência");const stopping=c.stop();await Promise.all([passage,stopping]);expect(stop).toHaveBeenCalledOnce();expect(c.draft.takes[0]?.marks.filter(m=>m.kind==="passage")).toHaveLength(1);expect(c.draft.takes[0]?.state).toBe("interrupted");expect(completed(plan,c.draft.takes[0] as NonNullable<typeof c.draft.takes[0]>)).toBe(false);
  });
  it("explicit location is required even when optional sensors have GPS data",async()=>{
    const row=await store.create(plan),sensors=initialSensors(row.id);sensors.availability.gps={status:"collected"};const c=new WalkingController(row,{observe:()=>null,stop:async()=>{}});await c.saveSensors(sensors);await expect(c.begin()).rejects.toThrow("Confirme");expect(c.draft.located).toBe(false);expect(c.draft.takes).toEqual([]);
  });
});
