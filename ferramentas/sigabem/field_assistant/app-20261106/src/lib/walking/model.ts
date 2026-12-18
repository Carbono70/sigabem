import type { CreationBuild } from "../build-info";
import type { Sensors } from "../tactile/sensors";
import type { WalkingMission } from "./contract";
export const submodes = ["Caminho acessível", "Circulação geral"] as const;
export const occurrenceCategories = ["degrau/escada", "rampa", "piso irregular", "passagem estreita", "obstáculo", "travessia", "outra"] as const;
export type Coordinate = [number, number];
export type WalkingPlan = {
  id: string; title: string; submode: typeof submodes[number]; circuit: boolean;
  start: { label: string; coordinate?: Coordinate }; end: { label: string; coordinate?: Coordinate };
  points: { id: string; label: string; coordinate?: Coordinate }[];
  suggestedLine?: Coordinate[]; context?: unknown;
  mission?:WalkingMission;
};
export type Mark = { id:string; ms:number; at:string; kind:"start" | "passage" | "finish"; pointId?:string; arrived?:boolean };
export type WalkingOccurrence = {
  id:string; ms:number; at:string; pointIndex:number;
  category: typeof occurrenceCategories[number]; blocked:boolean; detour:boolean; note:string; photoIds:string[];
  pointId?:string;
};
export type WalkingTake = {
  id:string; mediaId:string; state:"recording" | "stopped" | "interrupted";
  marks:Mark[]; occurrences:WalkingOccurrence[]; accepted:boolean;
};
export type WalkingDraft = {
  id:string; revision:number; plan:WalkingPlan; createdAt:string; createdBuild:CreationBuild;
  located:boolean; screen:"locate" | "film" | "review"; state:"draft" | "frozen" | "prepared";
  takes:WalkingTake[]; selectedTake?:string | undefined; sensors?:Sensors | undefined;
};
export function validatePlan(plan:WalkingPlan) {
  if (!plan.id || !plan.title.trim() || !submodes.includes(plan.submode)) throw Error("Plano local de Caminhada inválido");
  if (!plan.start.label.trim() || !plan.end.label.trim() || typeof plan.circuit !== "boolean") throw Error("Informe início e fim do percurso");
  if (new Set(plan.points.map(p=>p.id)).size !== plan.points.length || plan.points.some(p=>!p.id || !p.label.trim())) throw Error("Pontos obrigatórios devem ser únicos e ordenados");
  const coords=[plan.start.coordinate,plan.end.coordinate,...plan.points.map(p=>p.coordinate),...(plan.suggestedLine ?? [])];
  if (coords.some(p=>p && (p.length!==2 || !p.every(Number.isFinite) || Math.abs(p[0])>180 || Math.abs(p[1])>90))) throw Error("Coordenada geográfica inválida");
  if (plan.suggestedLine && plan.suggestedLine.length<2) throw Error("Linha sugerida inválida");
}
export function completed(plan:WalkingPlan,take:WalkingTake) {
  const passages=take.marks.filter(m=>m.kind==="passage");
  return take.state==="stopped" && (take.marks.at(-1)?.arrived!==false) && take.marks[0]?.kind==="start" && take.marks[0].ms===0 && take.marks.at(-1)?.kind==="finish"
    && passages.length===plan.points.length && passages.every((m,i)=>m.pointId===plan.points[i]?.id)
    && take.marks.every((m,i)=>Number.isInteger(m.ms) && m.ms>=0 && (i===0 || (plan.mission ? m.ms>=(take.marks[i-1]?.ms ?? 0):m.ms>(take.marks[i-1]?.ms ?? 0))));
}
export function acceptable(plan:WalkingPlan,take:WalkingTake){
  if(!plan.mission)return completed(plan,take);
  let previous=-1;
  return take.state==="stopped" && take.marks[0]?.kind==="start" && take.marks[0].ms===0 && take.marks.at(-1)?.kind==="finish" && (take.marks.at(-1)?.ms ?? 0)>0
    && take.marks.every((m,i)=>{if(!Number.isInteger(m.ms) || m.ms<0 || (i>0 && m.ms<(take.marks[i-1]?.ms ?? 0)))return false;if(m.kind!=="passage")return true;const index=plan.points.findIndex(p=>p.id===m.pointId);if(index<0 || index<=previous)return false;previous=index;return true;});
}
export function reviewIssues(row:WalkingDraft) {
  const take=row.takes.find(t=>t.id===row.selectedTake);
  return [...(!row.located ? ["Confirme o início manualmente."] : []),...(!take || !take.accepted || !acceptable(row.plan,take) ? [row.plan.mission ? "Encerre e aceite o vídeo guardado.":"Percorra todos os pontos e aceite o vídeo completo."] : [])];
}
