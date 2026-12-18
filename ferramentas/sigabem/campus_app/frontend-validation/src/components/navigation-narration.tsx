import {useEffect,useRef,useState} from 'react';
import type {Manifest} from '@/lib/package/schema';
import {navigationText,type NarrativePhase} from '@/lib/package/navigation-texts';
import {createImportedAudioPlayer} from '@/lib/imported-audio';
import {Button} from '@/components/ui/button';

// One manual player across all alternative cards. Navigation delegates to its existing owner.
let player:ReturnType<typeof createImportedAudioPlayer>|undefined;
let owner:symbol|undefined;
export function NavigationNarration({m,routeId,phases,audio={},recorded=false,fallback,fallbackAudioId,onPlay}:{m:Manifest;routeId:string;phases:NarrativePhase[];audio?:Record<string,Blob>|undefined;recorded?:boolean;fallback?:string|undefined;fallbackAudioId?:string|null|undefined;onPlay?:(id:string,blob:Blob)=>void}){
 const token=useRef(Symbol());const [error,setError]=useState('');
 const entries=phases.flatMap<{id:string;text:string;audio_id?:string|null|undefined}>(phase=>{const e=navigationText(m,routeId,phase);return e?[e]:phase===phases[0]&&fallback?[{id:'legacy-overview',text:fallback,audio_id:fallbackAudioId}]:[];});
 const key=JSON.stringify([m.package_id,m.package_version,routeId,entries.map(e=>e.id)]);
 useEffect(()=>()=>{if(owner===token.current){player?.stop();owner=undefined;}},[key,recorded]);
 return <div className="space-y-3">{entries.map(e=><section key={e.id} className="space-y-2"><p>{e.text}</p>{recorded&&e.audio_id&&audio[e.audio_id]&&<Button variant="outline" onClick={()=>{setError('');const blob=audio[e.audio_id!];if(!blob)return;if(onPlay){onPlay(e.audio_id!,blob);return;}player??=createImportedAudioPlayer();owner=token.current;void player.play(blob,()=>setError('Não foi possível reproduzir. Tente novamente.'));}}>Ouvir descrição<span className="sr-only">: {e.text}</span></Button>}</section>)}{recorded&&!onPlay&&entries.some(e=>e.audio_id&&audio[e.audio_id])&&<Button variant="outline" onClick={()=>{if(owner===token.current)player?.stop();}}>Parar descrição</Button>}{error&&<p role="alert">{error}</p>}</div>;
}
