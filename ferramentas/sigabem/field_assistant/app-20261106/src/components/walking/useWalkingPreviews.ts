import { useEffect,useRef,useState } from "react";
import { get,verifiedBlob } from "@/lib/walking/store";
import { WalkingPreviewCache,type PreviewReference } from "@/lib/walking/preview-cache";
import type { WalkingTake } from "@/lib/walking/model";
export function useWalkingPreviews(executionId:string,takes:WalkingTake[],selected:WalkingTake | undefined){
  const [urls,setUrls]=useState<Record<string,string>>({});
  const cache=useRef<WalkingPreviewCache | null>(null);
  // Only the displayed video and visible occurrence photos; neither revision nor sensor/note objects.
  const identity=JSON.stringify([executionId,selected ? [selected.mediaId,selected.state]:null,[...new Set(takes.flatMap(t=>t.occurrences.flatMap(o=>o.photoIds)))].sort()]);
  useEffect(()=>{
    const previews=new WalkingPreviewCache(verifiedBlob);cache.current=previews;
    return()=>{previews.dispose();if(cache.current===previews)cache.current=null;};
  },[executionId]);
  useEffect(()=>{
    let cancelled=false;
    const previews=cache.current;
    if(!previews)return;
    const [,video,photos]=JSON.parse(identity) as [string,[string,string] | null,string[]];
    const ids=[...new Set([...(video && video[1]!=="recording" ? [video[0]]:[]),...photos])];
    void (async()=>{
      const refs:PreviewReference[]=[];
      for(const id of ids){const ref=await get<PreviewReference>("media",id);if(cancelled)return;if(ref)refs.push(ref);}
      const next=await previews.sync(refs);if(!cancelled && next)setUrls(next);
    })();
    return()=>{cancelled=true;previews.cancel();};
  },[identity]);
  return urls;
}
