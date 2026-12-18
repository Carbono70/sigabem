import { createFileRoute, Link } from '@tanstack/react-router';
import { useState } from 'react';
import { ShieldCheck, ArrowRight } from 'lucide-react';
import { useApp } from '@/lib/app-state';
import { verifyStoredPackage } from '@/lib/package/importer';
import { Button } from '@/components/ui/button';
import { FlowTitle } from '@/components/flow-ui';
import { pageHead } from '@/lib/page-head';
import { MapInformation } from '@/components/map-information';
export const Route=createFileRoute('/mapa')({head:()=>pageHead('Mapa em uso','Confira o mapa local em uso e selecione outro mapa instalado.'),component:Maps});
function Maps(){const {ready,pkg,packageError}=useApp();const [busy,setBusy]=useState(false),[status,setStatus]=useState('');
 const verify=async()=>{if(!pkg)return;setBusy(true);try{await verifyStoredPackage(pkg);setStatus('Integridade conferida. Isso não comprova autoria nem segurança do percurso.');}catch(e){setStatus(e instanceof Error?e.message:'Falha ao conferir mapa.');}finally{setBusy(false);}};
 return <div className="space-y-5"><FlowTitle>Mapa em uso</FlowTitle>{!ready?<p role="status">Carregando…</p>:<>{packageError&&<p role="alert">{packageError} Os dados guardados não foram apagados.</p>}{pkg?<><MapInformation pkg={pkg}/><Button asChild className="w-full"><Link to="/orientacao">Usar este mapa<ArrowRight aria-hidden/></Link></Button><Button variant="outline" className="w-full" disabled={busy} onClick={()=>void verify()}><ShieldCheck aria-hidden/>Verificar integridade</Button></>:<p>Nenhum mapa em uso neste aparelho.</p>}<Button asChild variant="outline" className="w-full"><Link to="/mapas/selecionar">Selecionar outro mapa</Link></Button>{status&&<p role="status">{status}</p>}</>}</div>;
}

