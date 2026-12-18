import { useEffect, useRef, useState } from 'react';
import { Check, Map, Trash2 } from 'lucide-react';
import type { InstalledMap } from '@/lib/package/library';
import { readInstalledMedia, type InstalledMedia } from '@/lib/package/idb-store';
import { LocalMapImage } from './map-media';
import { Button } from './ui/button';

export function InstalledMapCard({map,active,busy,onActivate,onDelete}:{map:InstalledMap;active:boolean;busy:boolean;onActivate:(key:string)=>void;onDelete?:(key:string)=>void}){
 const item=useRef<HTMLLIElement>(null);
 const [content,setContent]=useState<{key:string;value:InstalledMedia}|null>(null);
 useEffect(()=>{
  const element=item.current;if(!element)return;
  let cancelled=false,started=false;
  const load=()=>{if(started)return;started=true;void readInstalledMedia(map.key).then(value=>{if(!cancelled)setContent({key:map.key,value});}).catch(()=>{if(!cancelled)setContent({key:map.key,value:{mediaError:'Mídia do mapa indisponível. O mapa continua disponível.'}});});};
  if(typeof IntersectionObserver==='undefined'){load();return()=>{cancelled=true;};}
  const observer=new IntersectionObserver(entries=>{if(entries.some(entry=>entry.isIntersecting)){observer.disconnect();load();}});
  observer.observe(element);return()=>{cancelled=true;observer.disconnect();};
 },[map.key]);
 const value=content?.key===map.key?content.value:undefined;
 return <li ref={item} className="border-b border-input pb-3 space-y-2 min-w-0">
  <div className="map-identity"><div className="map-identity-heading"><LocalMapImage kind="icon" {...(value?.media?.icon?{media:value.media.icon}:{})}/><h2 className="font-bold min-w-0 break-words">{map.name}</h2></div></div>
  <LocalMapImage kind="photo" {...(value?.media?.photo?{media:value.media.photo}:{})}/>
  {value?.mediaError&&<p role="status" className="text-sm text-muted-foreground">{value.mediaError}</p>}
  <p>Versão {map.version}{map.location?` · ${map.location}`:''}</p>
  {value?.media&&(value.media.icon||value.media.photo)&&<details className="support-details text-sm"><summary>Créditos das imagens</summary>{(['icon','photo'] as const).map(kind=>{const d=value.media?.[kind]?.descriptor;return d?<p key={kind} className="break-words">{kind==='icon'?'Ícone':'Foto'}: {d.credit||'Não informado'}{d.license?` · ${d.license}`:''}{d.source_url&&<span className="block break-all">Fonte: {d.source_url}</span>}</p>:null;})}</details>}
  {active?<p className="font-semibold"><Check aria-hidden className="inline size-5"/> Em uso</p>:<Button variant="outline" disabled={busy} onClick={()=>onActivate(map.key)}><Map aria-hidden/>Usar este mapa</Button>}
  {onDelete&&<Button variant="outline" disabled={busy} onClick={()=>onDelete(map.key)}><Trash2 aria-hidden/>Apagar mapa<span className="sr-only">{` ${map.name}, versão ${map.version}`}</span></Button>}
 </li>;
}