import { z } from "zod";
import { detectEnvelope, hash, LIMITS, readJson } from "../tactile/contract";
import { stableStringify, isSafeZipName } from "../contract";
const id=z.string().min(1).max(180).regex(/^[A-Za-z0-9_.:-]+$/),nonempty=z.string().refine(v=>v.trim().length>0,"Texto vazio"),iso=z.string().max(64).refine(v=>/T.*(?:Z|[+-]\d\d:\d\d)$/.test(v) && Number.isFinite(Date.parse(v)),"Data com fuso obrigatória");
const text=(limit=6000,required=false)=>z.string().refine(v=>Array.from(v).length<=limit && (!required || !!v.trim()),"Texto inválido");
const ms=z.number().int().min(0).max(86400000);
export function safeWalkingName(name:string){return name.length<=240 && isSafeZipName(name) && !name.includes(":") && !/[\x00-\x1f\x7f]/.test(name) && name.split("/").every(p=>!!p && p!=="." && p!=="..");}
const fileName=z.string().refine(safeWalkingName,"Nome de arquivo inválido");
const coord=z.tuple([z.number().finite().min(-180).max(180),z.number().finite().min(-90).max(90)]);
const point=z.object({id,label:text(200,true),coordinates:coord,feature_id:text(512,true).optional()}).passthrough();
export const missionSchema=z.object({id,project_id:id,module_id:z.literal("walking"),module_version:z.literal(1),revision:z.literal(1),title:text(160,true),instructions:text(),created_at:iso,map_revision:z.number().int().nonnegative(),submode:z.enum(["accessible_path","general_circulation"]),planned:z.object({start:point,end:point,waypoints:z.array(point).max(100),suggested_path:z.object({type:z.literal("LineString"),coordinates:z.array(coord).min(2).max(10000)}).passthrough().nullable(),direction:z.enum(["clockwise","counterclockwise","unspecified"])}).passthrough(),operator:z.object({id,name:text(100,true)}).passthrough(),collection:z.object({video:z.literal(true),occurrence_photos:z.literal(true),sensors_optional:z.literal(true)}).strict(),return_contact:z.object({email:text(254).nullable().optional()}).passthrough()}).passthrough();
export type WalkingMission=z.infer<typeof missionSchema>;
export const manifestSchema=z.object({format:z.literal("gragoata-field"),schema_version:z.literal(2),module_id:z.literal("walking"),module_version:z.literal(1),project_id:id,package_id:id,kind:z.enum(["missions","results"]),created_at:iso,checksums:z.record(z.string().regex(/^[a-f0-9]{64}$/))}).passthrough();
export const positionSchema=z.object({coordinates:coord,accuracy_m:z.number().finite().nonnegative(),altitude_m:z.number().finite().nullable().optional()});
export type Position=z.infer<typeof positionSchema>;
export const categories=["step_stairs","ramp","uneven_surface","narrow_passage","obstacle","crossing","other"] as const;
const eventSchema=z.object({id,type:z.enum(["start","passage","occurrence","blockage","detour","finish"]),elapsed_ms:ms,point_id:id.nullable().optional(),category:z.string().optional(),note:text().optional(),photo_ids:z.array(id).optional(),position:positionSchema.nullable().optional(),manual_confirmed:z.boolean().optional(),arrived:z.boolean().optional()}).passthrough();
export type WalkingEvent=z.infer<typeof eventSchema>;
export const executionSchema=z.object({id,project_id:id,mission_id:id,mission_revision:z.literal(1),submode:z.enum(["accessible_path","general_circulation"]),operator_id:id,started_at:iso,finished_at:iso,status:z.enum(["completed","partial"]),notes:text().optional(),media:z.array(z.object({id,kind:z.enum(["video","photo"]),file:fileName.refine(v=>v.startsWith("media/")),sha256:z.string().regex(/^[a-f0-9]{64}$/),bytes:z.number().int().positive(),mime:text(100,true)})).min(1).max(500),recording:z.object({media_id:id,duration_ms:ms.refine(v=>v>0),clock:z.literal("media_elapsed_ms"),time_origin:iso,termination:z.enum(["stop","interrupted"])}),events:z.array(eventSchema).min(2).max(10000),telemetry_file:fileName.refine(v=>v.startsWith("telemetry/")).nullable().optional(),observed:z.object({same_physical_start_end:z.boolean().nullable().optional()})}).passthrough();
export type WalkingExecution=z.infer<typeof executionSchema>;
export const telemetrySchema=z.object({clock:z.literal("media_elapsed_ms"),samples:z.array(z.object({elapsed_ms:ms,position:positionSchema.nullable().optional(),heading_deg:z.number().finite().min(0).max(360).nullable().optional(),pitch_deg:z.number().finite().min(-180).max(180).nullable().optional(),roll_deg:z.number().finite().min(-180).max(180).nullable().optional(),altitude_m:z.number().finite().nullable().optional(),altitude_accuracy_m:z.number().finite().nonnegative().nullable().optional(),steps:z.number().int().nonnegative().nullable().optional()})).max(200000),capabilities:z.record(z.unknown())});
export function validateMission(value:unknown){const m=missionSchema.parse(value);if(new Set(m.planned.waypoints.map(p=>p.id)).size!==m.planned.waypoints.length)throw Error("Waypoints duplicados");const points=new Map<string,string>();for(const p of [m.planned.start,...m.planned.waypoints,m.planned.end]){const literal=stableStringify(p),old=points.get(p.id);if(old!==undefined && old!==literal)throw Error("Mesmo ID de ponto com atributos divergentes");points.set(p.id,literal);}return m;}
export function validateExecution(value:unknown,mission:WalkingMission){
  const e=executionSchema.parse(value),duration=e.recording.duration_ms;
  validateMission(mission);
  if(e.project_id!==mission.project_id || e.mission_id!==mission.id || e.mission_revision!==mission.revision || e.operator_id!==mission.operator.id || e.submode!==mission.submode)throw Error("Identidade da execução/operador divergente");
  if(Date.parse(e.finished_at)<Date.parse(e.started_at))throw Error("Datas invertidas");
  if(new Set(e.media.map(m=>m.id)).size!==e.media.length || new Set(e.media.map(m=>m.file)).size!==e.media.length || new Set(e.events.map(v=>v.id)).size!==e.events.length)throw Error("Identidades duplicadas");
  if(e.events.some(v=>e.media.some(m=>m.id===v.id)) || e.media.some(m=>m.id===e.id || m.id===mission.id) || e.events.some(v=>v.id===e.id || v.id===mission.id) || e.id===mission.id)throw Error("IDs de evidência/execução sobrepostos");
  const videos=e.media.filter(m=>m.kind==="video");if(videos.length!==1 || videos[0]?.id!==e.recording.media_id)throw Error("Uma gravação contínua por execução");
  if(e.events.some((v,i)=>v.elapsed_ms>duration || (i>0 && v.elapsed_ms<(e.events[i-1]?.elapsed_ms ?? 0))))throw Error("Eventos fora de ordem/duração");
  const starts=e.events.filter(v=>v.type==="start"),ends=e.events.filter(v=>v.type==="finish");
  if(starts.length!==1 || e.events[0]?.type!=="start" || starts[0]?.elapsed_ms!==0 || starts[0]?.manual_confirmed!==true || ends.length!==1 || e.events.at(-1)?.type!=="finish" || ends[0]?.elapsed_ms!==duration || typeof ends[0]?.arrived!=="boolean")throw Error("Início/chegada não declarados ou fora das extremidades");
  let previous=-1;const linked=new Set<string>();
  for(const event of e.events){
    if(event.type==="passage"){const i=mission.planned.waypoints.findIndex(p=>p.id===event.point_id);if(i<=previous || i<0)throw Error("Passagens fora da subsequência planejada");previous=i;}
    if(event.point_id && ![mission.planned.start,...mission.planned.waypoints,mission.planned.end].some(p=>p.id===event.point_id))throw Error("Evento com ponto desconhecido");
    if(event.type==="occurrence" && !categories.includes(event.category as typeof categories[number]))throw Error("Categoria obrigatória");
    if(event.photo_ids && new Set(event.photo_ids).size!==event.photo_ids.length)throw Error("Fotos duplicadas no evento");
    for(const photoId of event.photo_ids ?? []){if(!e.media.some(m=>m.id===photoId && m.kind==="photo"))throw Error("Foto do evento ausente");linked.add(photoId);}
  }
  if(e.media.some(m=>!safeWalkingName(m.file) || !m.mime.startsWith(m.kind==="video" ? "video/":"image/") || (m.kind==="photo" && (m.bytes>LIMITS.photo || !linked.has(m.id)))))throw Error("Foto sem vínculo/limite ou nome inválido");
  const complete=e.events.filter(v=>v.type==="passage").length===mission.planned.waypoints.length && e.recording.termination==="stop" && ends[0]?.arrived===true;
  if(e.status==="completed" && !complete)throw Error("Conclusão não comprovada pelas declarações");
  return e;
}
export type WalkingPackage={manifest:z.infer<typeof manifestSchema>;missions:WalkingMission[];executions:WalkingExecution[];files:Record<string,Uint8Array>;raw:Uint8Array;geojson?:unknown;bundle?:{id:string;project_id:string;title:string;created_at:string;mission_ids:string[]}};
const json=(bytes:Uint8Array | undefined)=>{if(!bytes)throw Error("Arquivo obrigatório ausente");return readJson(bytes);};
export async function parseWalking(raw:Uint8Array):Promise<WalkingPackage>{
  const envelope=detectEnvelope(raw),manifest=manifestSchema.parse(envelope.manifest),files=envelope.files;
  if(Object.keys(files).length>4000 || Object.keys(files).some(n=>!safeWalkingName(n)))throw Error("Limite/nome de arquivo Walking inválido");
  const names=Object.keys(files).filter(n=>n!=="manifest.json");if(stableStringify(names.sort())!==stableStringify(Object.keys(manifest.checksums).sort()))throw Error("Hashes não correspondem aos arquivos");
  for(const name of names)if(hash(files[name] ?? new Uint8Array())!==manifest.checksums[name])throw Error(`Hash divergente: ${name}`);
  let missions:WalkingMission[],executions:WalkingExecution[]=[],geojson:unknown,bundle:WalkingPackage["bundle"];
  if(manifest.kind==="missions"){
    const content=json(files["missions.json"]);const originals=z.union([z.array(z.unknown()).min(1).max(1000),z.object({missions:z.array(z.unknown()).min(1).max(1000)}).transform(v=>v.missions)]).parse(content);originals.forEach(validateMission);missions=originals as WalkingMission[];
    bundle=z.object({id,project_id:id,title:text(160,true),created_at:iso,mission_ids:z.array(id).min(1)}).parse(json(files["bundle.json"]));
    if(bundle.id!==manifest.package_id || bundle.project_id!==manifest.project_id || bundle.created_at!==manifest.created_at || new Set(missions.map(m=>m.map_revision)).size!==1 || stableStringify(bundle.mission_ids)!==stableStringify(missions.map(m=>m.id)))throw Error("Bundle/identidades divergentes");
    geojson=z.object({type:z.literal("FeatureCollection"),features:z.array(z.object({type:z.literal("Feature"),properties:z.record(z.unknown()),geometry:z.unknown()})).max(50000)}).passthrough().parse(json(files["map.geojson"]));
    if(names.some(n=>!["bundle.json","missions.json","map.geojson"].includes(n)))throw Error("Arquivo inesperado na missão Walking");
  }else{
    const result=z.object({missions:z.array(z.unknown()).min(1),executions:z.array(z.unknown()).min(1)}).parse(json(files["results.json"]));result.missions.forEach(validateMission);missions=result.missions as WalkingMission[];
    executions=result.executions.map(value=>{const row=executionSchema.parse(value),mission=missions.find(m=>m.id===row.mission_id);if(!mission)throw Error("Missão original ausente");return validateExecution(value,mission);});
    const allowed=new Set(["results.json"]);
    for(const e of executions){for(const m of e.media){const bytes=files[m.file];if(!bytes || bytes.length!==m.bytes || hash(bytes)!==m.sha256)throw Error("Mídia com hash/tamanho divergente");allowed.add(m.file);}
      if(e.telemetry_file){const t=telemetrySchema.parse(json(files[e.telemetry_file]));if(t.samples.some((s,i)=>s.elapsed_ms>e.recording.duration_ms || (i>0 && s.elapsed_ms<(t.samples[i-1]?.elapsed_ms ?? 0))))throw Error("Telemetria fora do relógio");allowed.add(e.telemetry_file);}}
    if(names.some(n=>!allowed.has(n)))throw Error("Arquivo não referenciado");
  }
  if(new Set(missions.map(m=>m.id)).size!==missions.length || missions.some(m=>m.project_id!==manifest.project_id) || new Set(executions.map(e=>e.id)).size!==executions.length)throw Error("Missões/projeto duplicados ou divergentes");
  if(executions.length){
    if(missions.some(m=>!executions.some(e=>e.mission_id===m.id)))throw Error("Missão órfã no retorno");
    const ids=new Set(missions.map(m=>m.id)),paths=new Map<string,string>();
    for(const e of executions){for(const value of [e.id,...e.media.map(m=>m.id),...e.events.map(v=>v.id)]){if(ids.has(value))throw Error("IDs sobrepostos entre execuções/missões/evidências");ids.add(value);}for(const m of e.media){const signature=stableStringify(m),old=paths.get(m.file);if(old!==undefined && old!==signature)throw Error("Arquivo compartilhado com referências divergentes");paths.set(m.file,signature);}}
  }
  // Return original mission objects, not a normalized/reconstructed projection.
  return {manifest,missions,executions,files,raw,...(geojson ? {geojson}:{}),...(bundle ? {bundle}:{})};
}
