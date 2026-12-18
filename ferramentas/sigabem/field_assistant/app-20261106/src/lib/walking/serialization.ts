import { categories, validateExecution, telemetrySchema, type Position, type WalkingEvent } from "./contract";
import { occurrenceCategories, completed, type WalkingDraft } from "./model";
import { get } from "./store";
import type { MediaItem } from "../tactile/db";
import type { Sample } from "../tactile/sensors";
import type { WalkingExchangeAdapter } from "./preparation";
export function samplePosition(s:Sample | undefined):Position | null{
  if(!s || s.longitude===undefined || s.latitude===undefined || s.accuracy_m===undefined || ![s.longitude,s.latitude,s.accuracy_m].every(Number.isFinite) || s.accuracy_m<0)return null;
  return {coordinates:[s.longitude,s.latitude],accuracy_m:s.accuracy_m,...(s.altitude_m!==null ? {altitude_m:s.altitude_m}:{})};
}
export function telemetry(row:WalkingDraft,mediaId:string,duration:number){
  const stream=row.sensors?.streams.find(s=>s.media_id===mediaId && s.sync==="monotonic");
  if(!stream?.samples.length)return null;
  const samples=stream.samples.filter(s=>Number.isFinite(s.t_ms) && s.t_ms>=0 && s.t_ms<=duration).map(s=>({elapsed_ms:Math.floor(s.t_ms),position:samplePosition(s),heading_deg:s.heading_deg ?? s.gps_heading_deg ?? null,pitch_deg:s.pitch_deg ?? null,roll_deg:s.roll_deg ?? null,altitude_m:s.altitude_m,altitude_accuracy_m:s.altitude_accuracy_m,steps:null})).sort((a,b)=>a.elapsed_ms-b.elapsed_ms);
  if(!samples.length)return null;
  return telemetrySchema.parse({clock:"media_elapsed_ms",samples,capabilities:row.sensors?.availability ?? {}});
}
export const walkingAdapter:WalkingExchangeAdapter={async files(row,readVerified){
  const mission=row.plan.mission,take=row.takes.find(t=>t.id===row.selectedTake);
  if(!mission || !take?.accepted || row.state==="draft")throw Error("Mission canônica ou vídeo congelado ausente");
  const end=take.marks.at(-1),start=take.marks[0];if(!end || !start)throw Error("Relógio incompleto");
  const ids=[take.mediaId,...new Set(take.occurrences.flatMap(o=>o.photoIds))],media=[],files:{name:string;blob:Blob}[]=[];
  for(const id of ids){const stored=await get<MediaItem>("media",id);if(!stored || stored.execution_id!==row.id || stored.state!=="saved" || !stored.hash)throw Error("Evidência fresca indisponível");
    const blob=await readVerified(id);media.push({id,kind:id===take.mediaId ? "video" as const:"photo" as const,file:stored.record.file,sha256:stored.hash,bytes:stored.bytes,mime:blob.type || (id===take.mediaId ? "video/webm":"image/jpeg")});files.push({name:stored.record.file,blob});
  }
  const stream=row.sensors?.streams.find(s=>s.media_id===take.mediaId && s.sync==="monotonic");
  // Only a sample actually observed at this event's millisecond can accompany it; no nearest/stale fix invented.
  const at=(ms:number)=>samplePosition(stream?.samples.find(s=>Math.floor(s.t_ms)===ms && s.t_ms>=0 && s.t_ms<=end.ms));
  const events:WalkingEvent[]=take.marks.map(m=>({id:m.id,type:m.kind,elapsed_ms:m.ms,...(m.pointId ? {point_id:m.pointId}:{}),...(m.kind==="start" ? {manual_confirmed:true}:{}),...(m.kind==="finish" ? {arrived:m.arrived===true}:{}),position:at(m.ms)}));
  for(const o of take.occurrences){const category=categories[occurrenceCategories.indexOf(o.category)] ?? "other";
    events.push({id:o.id,type:"occurrence",elapsed_ms:o.ms,category,note:o.note,photo_ids:o.photoIds,position:at(o.ms)});
    if(o.blocked)events.push({id:`${o.id}:blockage`,type:"blockage",elapsed_ms:o.ms,note:o.note,...(o.pointId ? {point_id:o.pointId}:{})});
    if(o.detour)events.push({id:`${o.id}:detour`,type:"detour",elapsed_ms:o.ms,note:o.note});
  }
  events.sort((a,b)=>a.elapsed_ms-b.elapsed_ms || (a.type==="start" ? -1:b.type==="start" ? 1:a.type==="finish" ? 1:b.type==="finish" ? -1:0));
  const sensor=telemetry(row,take.mediaId,end.ms),sensorFile=sensor ? `telemetry/${row.id}.json`:null;
  if(sensorFile)files.push({name:sensorFile,blob:new Blob([JSON.stringify(sensor)],{type:"application/json"})});
  const execution=validateExecution({id:row.id,project_id:mission.project_id,mission_id:mission.id,mission_revision:1,submode:mission.submode,operator_id:mission.operator.id,started_at:start.at,finished_at:end.at,status:completed(row.plan,take) ? "completed":"partial",notes:"",media,recording:{media_id:take.mediaId,duration_ms:end.ms,clock:"media_elapsed_ms",time_origin:start.at,termination:take.state==="interrupted" ? "interrupted":"stop"},events,telemetry_file:sensorFile,observed:{same_physical_start_end:null}},mission);
  files.push({name:"results.json",blob:new Blob([JSON.stringify({missions:[mission],executions:[execution]})],{type:"application/json"})});
  return {files,manifest:{format:"gragoata-field",schema_version:2,module_id:"walking",module_version:1,project_id:mission.project_id,package_id:row.id,kind:"results",created_at:new Date().toISOString()}};
}};
