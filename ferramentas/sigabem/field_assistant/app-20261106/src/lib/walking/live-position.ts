import type { Sample } from "../tactile/sensors";
import type { Coordinate,WalkingPlan } from "./model";
export const LIVE_FIX_MAX_AGE_MS=15000;
export type LivePosition={coordinate:Coordinate;accuracy:number;timestamp:string};
/** Presentation only. Never assign an elapsed media clock to a pre-recording fix. */
export function livePosition(sample:Sample | null | undefined,now:number):LivePosition | null{
  if(!sample)return null;
  const {longitude,latitude,accuracy_m}=sample,at=Date.parse(sample.timestamp);
  if(longitude===undefined || latitude===undefined || accuracy_m===undefined || ![longitude,latitude,accuracy_m,at,now].every(Number.isFinite) || Math.abs(longitude)>180 || Math.abs(latitude)>90 || accuracy_m<0 || now-at<0 || now-at>LIVE_FIX_MAX_AGE_MS)return null;
  return {coordinate:[longitude,latitude],accuracy:accuracy_m,timestamp:sample.timestamp};
}
export function missionCoordinates(plan:WalkingPlan):Coordinate[]{return [...(plan.start.coordinate ? [plan.start.coordinate]:[]),...(plan.end.coordinate ? [plan.end.coordinate]:[]),...plan.points.flatMap(p=>p.coordinate ? [p.coordinate]:[]),...(plan.suggestedLine ?? [])];}
