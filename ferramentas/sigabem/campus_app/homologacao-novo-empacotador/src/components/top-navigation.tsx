import { useEffect, useRef, useState, type ReactNode } from 'react';
import { Link, useRouter, useRouterState } from '@tanstack/react-router';
import { ArrowLeft, Home, Settings, Map, CircleHelp, FlaskConical } from 'lucide-react';
import { Button } from './ui/button';
const NAV=[{to:'/',label:'Início',Icon:Home},{to:'/preferencias',label:'Preferências',Icon:Settings},{to:'/mapa',label:'Mapas',Icon:Map},{to:'/homologacao/candidatos',label:'Candidatos em revisão',Icon:FlaskConical},{to:'/ajuda',label:'Ajuda',Icon:CircleHelp}] as const;
const ACTIVE_PROPS={className:'active','aria-current':'page' as const,'data-status':'active'};
const INACTIVE_PROPS={className:undefined,'aria-current':undefined,'data-status':undefined};
export function isCurrent(to:string,pathname:string){const path=pathname.length>1?pathname.replace(/\/+$/,''):pathname;return to==='/mapa'?(path==='/mapa'||path.startsWith('/mapas/')):path===to;}
export function TopNavigation(){
 const router=useRouter();const location=useRouterState({select:s=>s.location});
 const [mounted,setMounted]=useState(false);useEffect(()=>setMounted(true),[]);
 // Only history positions visited in this mounted app are eligible. A reload/external deep link falls back home.
 const visited=useRef(new Set<number>());
 useEffect(()=>{const index=location.state?.__TSR_index;if(typeof index==='number')visited.current.add(index);},[location]);
 const back=()=>{const index=location.state?.__TSR_index;if(typeof index==='number'&&visited.current.has(index-1))router.history.back();else void router.navigate({to:'/'});};
 return <nav aria-label="Navegação principal" className="top-nav"><ul key={mounted?'client':'shell'}>
 <li><Button variant="ghost" size="icon" aria-label="Voltar" title="Voltar" onClick={back}><ArrowLeft aria-hidden /></Button></li>
 {NAV.map(({to,label,Icon})=>{
  // Before hydration (SSR SPA shell rendered at "/") nothing is active and a plain anchor is used, so no stale
  // Link state is baked into the shell. After mount the list remounts (key) with explicit, router-consistent state.
  const current=mounted&&isCurrent(to,location.pathname);
  // Icons are the visible affordance; the label stays available to screen readers (sr-only) and as a tooltip (title).
  const content=<><Icon aria-hidden /><span className="sr-only">{label}</span></>;
  if(!mounted)return <li key={to}><a href={to} title={label}>{content}</a></li>;
  const state=current?ACTIVE_PROPS:INACTIVE_PROPS;
  return <li key={to}><Link to={to} title={label} activeOptions={{exact:true}} activeProps={state} inactiveProps={state}>{content}</Link></li>;
 })}
 </ul></nav>;
}
/** Brand logo link: never carries router active state (avoids a stale aria-current baked into the "/" SPA shell). */
export function HomeLogoLink({children}:{children:ReactNode}){
 const router=useRouter();
 return <a href="/" aria-label="SigaBem, ir para Início" className="inline-block rounded-md" onClick={e=>{if(e.defaultPrevented||e.button!==0||e.metaKey||e.ctrlKey||e.shiftKey||e.altKey)return;e.preventDefault();void router.navigate({to:'/'});}}>{children}</a>;
}

