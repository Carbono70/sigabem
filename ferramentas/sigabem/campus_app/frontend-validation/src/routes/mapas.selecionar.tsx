import { createFileRoute, Link } from '@tanstack/react-router';
import { useRef, useState } from 'react';
import { FolderOpen, Library } from 'lucide-react';
import { InstalledMapCard } from '@/components/installed-map-card';
import { useApp } from '@/lib/app-state';
import { installedKey } from '@/lib/package/library';
import { Button } from '@/components/ui/button';
import { FlowTitle } from '@/components/flow-ui';
import { pageHead } from '@/lib/page-head';
export const Route=createFileRoute('/mapas/selecionar')({head:()=>pageHead('Selecionar mapa','Escolha entre os mapas instalados neste aparelho, carregue um arquivo ou busque no repositório privado.'),component:Selection});
function Selection(){const {ready,pkg,installedMaps,activateInstalled,deleteInstalled}=useApp();const [busy,setBusy]=useState(false),[status,setStatus]=useState('');const statusRef=useRef<HTMLParagraphElement>(null);
 const remove=async(key:string)=>{setBusy(true);setStatus('');try{setStatus(await deleteInstalled(key)?'Mapa apagado deste aparelho.':'Exclusão cancelada. Mapa e trajeto mantidos.');}catch(e){setStatus(e instanceof Error?e.message:'Não foi possível apagar. Mapa e trajeto mantidos.');}finally{setBusy(false);requestAnimationFrame(()=>statusRef.current?.focus());}};
 const activate=async(key:string)=>{setBusy(true);setStatus('Verificando mapa…');try{setStatus(await activateInstalled(key)?'Mapa ativado. Nenhum trajeto iniciado.':'Troca cancelada. Mapa e trajeto mantidos.');}catch(e){setStatus(e instanceof Error?e.message:'Não foi possível ativar.');}finally{setBusy(false);}};
 return <div className="space-y-5"><FlowTitle>Selecionar mapa</FlowTitle>{!ready?<p role="status">Carregando…</p>:<><p>{installedMaps.length===0?'Nenhum mapa instalado neste aparelho.':installedMaps.length===1?'1 mapa instalado neste aparelho.':`${installedMaps.length} mapas instalados neste aparelho.`}</p><ul className="space-y-3">{installedMaps.map(m=>{const active=!!pkg&&(installedKey(pkg)===m.key||(!m.hash&&pkg.manifest.package_id===m.packageId&&pkg.manifest.package_version===m.version));return <InstalledMapCard key={m.key} map={m} active={active} busy={busy} onActivate={key=>void activate(key)} onDelete={key=>void remove(key)}/>;})}</ul><Button asChild variant="outline" className="w-full"><Link to="/mapas/carregar"><FolderOpen aria-hidden/>Carregar outro mapa a partir de um arquivo local</Link></Button><Button asChild variant="outline" className="w-full"><Link to="/mapas/repositorio"><Library aria-hidden/>Buscar mapa no repositório</Link></Button><p ref={statusRef} tabIndex={-1} role="status" className={status?undefined:'sr-only'}>{status}</p></>}</div>;
}
