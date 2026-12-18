import { describe,it,expect,vi,afterEach } from "vitest";
import { renderHook,waitFor,cleanup } from "@testing-library/react";
import { WalkingPreviewCache } from "../lib/walking/preview-cache";
import { useWalkingPreviews } from "../components/walking/useWalkingPreviews";
import type { WalkingTake } from "../lib/walking/model";
const mocks=vi.hoisted(()=>({read:vi.fn(),get:vi.fn()}));
vi.mock("@/lib/walking/store",()=>({verifiedBlob:mocks.read,get:mocks.get}));
afterEach(()=>{cleanup();vi.restoreAllMocks();mocks.read.mockReset();mocks.get.mockReset();});
const ref={id:"video",state:"saved",hash:"original",bytes:100,chunks:1};
describe("Walking preview lifetime",()=>{
it("retains URL and avoids rehash for immutable references, replaces only changed hash",async()=>{
 const read=vi.fn(async()=>new Blob(["bytes"])),create=vi.fn().mockReturnValueOnce("first").mockReturnValueOnce("second"),revoke=vi.fn(),cache=new WalkingPreviewCache(read,create,revoke);
 expect(await cache.sync([ref])).toEqual({video:"first"});expect(await cache.sync([{...ref}])).toEqual({video:"first"});expect(read).toHaveBeenCalledTimes(1);
 expect(await cache.sync([{...ref,hash:"new"}])).toEqual({video:"second"});expect(revoke).toHaveBeenCalledWith("first");cache.dispose();expect(revoke).toHaveBeenCalledWith("second");
});
it("late verification after cancellation creates no URL",async()=>{
 let resolve:(b:Blob)=>void=()=>{};const read=()=>new Promise<Blob>(yes=>{resolve=yes;}),create=vi.fn(),cache=new WalkingPreviewCache(read,create,vi.fn());const pending=cache.sync([ref]);cache.cancel();resolve(new Blob(["late"]));expect(await pending).toBeUndefined();expect(create).not.toHaveBeenCalled();
});
it("sensor/note rerenders keep displayed video URL and never reread/hash selected video or previous videos",async()=>{
 vi.stubGlobal("URL",{createObjectURL:vi.fn(()=>"blob:stable"),revokeObjectURL:vi.fn()});
 mocks.get.mockResolvedValue(ref);mocks.read.mockResolvedValue(new Blob(["original"]));
 const take:WalkingTake={id:"take",mediaId:"video",state:"stopped",accepted:false,marks:[],occurrences:[{id:"o",at:"2026-11-08T00:00:00Z",ms:1,pointIndex:0,category:"outra",blocked:false,detour:false,note:"",photoIds:[]}]};
 const previous={...take,id:"old",mediaId:"previous-video",occurrences:[]};
 const {result,rerender,unmount}=renderHook(({note,tick})=>{const edited=structuredClone(take);const o=edited.occurrences[0];if(o)o.note=note;void tick;return useWalkingPreviews("execution",[previous,edited],edited);},{initialProps:{note:"",tick:0}});
 await waitFor(()=>expect(result.current['video']).toBe("blob:stable"));
 for(let i=1;i<=5;i++)rerender({note:`note ${i}`,tick:i});
 expect(result.current['video']).toBe("blob:stable");expect(mocks.get).toHaveBeenCalledTimes(1);expect(mocks.read).toHaveBeenCalledTimes(1);expect(URL.createObjectURL).toHaveBeenCalledTimes(1);expect(URL.revokeObjectURL).not.toHaveBeenCalled();unmount();expect(URL.revokeObjectURL).toHaveBeenCalledTimes(1);vi.unstubAllGlobals();
});
});
