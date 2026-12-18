import { Capture, attach } from "../tactile/capture";
import { SensorSession } from "../tactile/sensors";
import { WalkingController } from "./controller";
import { attachStorage, get, mediaStorage, confirmMedia, acquireSession } from "./store";
import type { WalkingDraft } from "./model";
export async function openWalking(id:string,report:(message:string)=>void){
  const draft=await get<WalkingDraft>("drafts",id);if(!draft)throw Error("Caminhada local ausente");
  const release=draft.state==="draft" ? await acquireSession(id):async()=>{};
  const sensors=new SensorSession(id,draft.sensors);
  let controller:WalkingController | undefined;
  const capture=new Capture(id,sensors,message=>{
    report(message);
    if(controller?.recording && !controller.busy && capture.recorder?.state!=="recording")void controller.interrupted().catch(error=>report(String(error)));
  },mediaStorage);
  controller=new WalkingController(draft,capture);
  const flow=controller;
  // Keep the source observer separate from React's replaceable update callback.
  let gpsFailed=false;
  if(draft.state==="draft" && draft.takes.some(t=>t.state==="recording")){try{await controller.resume();}catch(error){await release();capture.dispose();sensors.dispose();throw error;}}
  let starting=false;
  // Persist optional sensor snapshots without turning samples into navigation commands.
  const sensorTimer=setInterval(()=>{
    const status=sensors.data.availability.gps.status;
    if((status==="denied" || status==="unavailable") && flow.recording && !gpsFailed){gpsFailed=true;sensors.gap("walking_gps_unavailable");}
    if(status==="collected" || status==="unreliable")gpsFailed=false;
    if(flow.draft.state==="draft" && !flow.busy && !flow.saveFailed)void flow.saveSensors(sensors.data).catch(error=>report(String(error)));
  },2000);
  let disposed=false;
  const dispose=()=>{if(disposed)return;disposed=true;clearInterval(sensorTimer);capture.dispose();sensors.dispose();window.removeEventListener("pagehide",dispose);void release().catch(()=>{});};
  window.addEventListener("pagehide",dispose);
  return {
    controller:flow,capture,sensors,
    async start(){
      if(starting || flow.busy || flow.saveFailed || !flow.draft.located || flow.draft.state!=="draft")throw Error("Confirme o início e resolva o salvamento");
      if(flow.draft.plan.mission && flow.draft.takes.length)throw Error("Nova tentativa exige nova execução; original preservado");
      starting=true;try{await capture.start();await flow.begin();}finally{starting=false;}
    },
    async accept(takeId:string){const take=flow.draft.takes.find(t=>t.id===takeId);if(!take)throw Error("Tomada ausente");await confirmMedia(take.mediaId);await flow.accept(takeId);},
    attachPhoto:(file:File)=>attach(id,file,{endpoint:null,purpose:"occurrence",origin:"file"},undefined,attachStorage),
    async photo(){return capture.photo(null,"occurrence");},
    dispose,
  };
}
export type WalkingRuntime=Awaited<ReturnType<typeof openWalking>>;
