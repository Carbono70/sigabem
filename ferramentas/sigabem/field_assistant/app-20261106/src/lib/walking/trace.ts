import type { Sensors } from "../tactile/sensors";
import type { Coordinate } from "./model";
export function observedTrace(sensors?:Sensors){
  const lines:Coordinate[][]=[],fixes:{coordinate:Coordinate;accuracy:number;at:string;ms:number;mediaId:string}[]=[];
  const gaps:{mediaId:string;start:number;end:number;reason:string}[]=[];
  let unlocated=0;
  for(const stream of sensors?.streams ?? []){
    let line:Coordinate[]=[];let previous:number | undefined;
    const flush=()=>{if(line.length>1)lines.push(line);line=[];};
    for(const gap of stream.gaps)gaps.push({mediaId:stream.media_id,start:gap.start_ms,end:gap.end_ms,reason:gap.reason});
    for(const sample of stream.samples){
      if(sample.longitude===undefined && sample.latitude===undefined)continue; // Orientation is not a missing GPS fix.
      if(sample.longitude===undefined || sample.latitude===undefined){unlocated++;flush();previous=undefined;continue;}
      if(!Number.isFinite(sample.longitude) || !Number.isFinite(sample.latitude) || sample.accuracy_m===undefined || !Number.isFinite(sample.accuracy_m) || sample.accuracy_m<0 || !Number.isFinite(Date.parse(sample.timestamp))){unlocated++;flush();previous=undefined;continue;}
      const lastTime=previous;
      if(lastTime!==undefined && stream.gaps.some(g=>g.start_ms<=sample.t_ms && g.end_ms>=lastTime))flush();
      const coordinate:Coordinate=[sample.longitude,sample.latitude];line.push(coordinate);
      fixes.push({coordinate,accuracy:sample.accuracy_m,at:sample.timestamp,ms:sample.t_ms,mediaId:stream.media_id});previous=sample.t_ms;
    }
    flush(); // Never join different takes.
  }
  return {lines,fixes,gaps,unlocated};
}
