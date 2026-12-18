export type PreviewReference={id:string;state:string;hash?:string;bytes:number;chunks:number};
type Entry={key:string;url:string};
/** UI-only cache; integrity checks at acceptance/freeze/export remain independent. */
export class WalkingPreviewCache {
  private entries=new Map<string,Entry>();
  private generation=0;
  constructor(private read:(id:string)=>Promise<Blob>,private create:(blob:Blob)=>string=URL.createObjectURL.bind(URL),private revoke:(url:string)=>void=URL.revokeObjectURL.bind(URL)){}
  cancel(){this.generation++;}
  dispose(){this.cancel();for(const entry of this.entries.values())this.revoke(entry.url);this.entries.clear();}
  async sync(refs:PreviewReference[]):Promise<Record<string,string> | undefined>{
    const generation=++this.generation,desired=new Set(refs.map(r=>r.id));
    for(const [id,entry] of this.entries)if(!desired.has(id)){this.revoke(entry.url);this.entries.delete(id);}
    for(const ref of refs){
      const key=JSON.stringify([ref.id,ref.state,ref.hash,ref.bytes,ref.chunks]);
      const existing=this.entries.get(ref.id);
      if(existing?.key===key)continue;
      if(existing){this.revoke(existing.url);this.entries.delete(ref.id);}
      if(ref.state!=="saved" || !ref.hash)continue;
      try{
        const blob=await this.read(ref.id);
        if(generation!==this.generation)return;
        this.entries.set(ref.id,{key,url:this.create(blob)});
      }catch{/* Never show unverified evidence. Explicit diagnostic can retry. */}
    }
    if(generation!==this.generation)return;
    return Object.fromEntries([...this.entries].map(([id,entry])=>[id,entry.url]));
  }
}
