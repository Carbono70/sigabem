import { useEffect, useState } from 'react';
import { Map as MapIcon } from 'lucide-react';
import type { StoredMedia } from '@/lib/package/map-media';
export function LocalMapImage({media,kind}:{media?:StoredMedia;kind:'icon'|'photo'}){
 const [asset,setAsset]=useState<{media:StoredMedia;url:string}|null>(null);
 const [failed,setFailed]=useState<string|null>(null);
 useEffect(()=>{setAsset(null);setFailed(null);if(!media)return;const next=URL.createObjectURL(new Blob([media.bytes as unknown as ArrayBuffer],{type:media.descriptor.mime_type}));setAsset({media,url:next});return()=>URL.revokeObjectURL(next);},[media]);
 const current=asset?.media===media?asset:null;
 const unavailable=!!current&&failed===current.url;
 const image=media&&current&&!unavailable?<img src={current.url} alt={media.descriptor.alt} width={media.descriptor.width} height={media.descriptor.height} loading="lazy" onError={()=>setFailed(current.url)} className={kind==='icon'?'map-media-icon':'map-media-photo'}/>:kind==='icon'?<MapIcon aria-hidden className="map-media-icon"/>:null;
 return <>{image}{unavailable&&<span role="status" className="basis-full order-last text-sm text-muted-foreground">{kind==='icon'?'Ícone':'Foto'} do mapa indisponível.</span>}</>;
}

