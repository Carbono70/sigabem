import { createFileRoute, Link } from '@tanstack/react-router';
import { useId, useState } from 'react';
import { FolderOpen } from 'lucide-react';
import { useApp } from '@/lib/app-state';
import { Button } from '@/components/ui/button';
import { FlowTitle } from '@/components/flow-ui';
import { pageHead } from '@/lib/page-head';
export const Route=createFileRoute('/mapas/carregar')({head:()=>pageHead('Carregar mapa local','Valide e guarde um mapa de um arquivo ZIP ou JSON, sem enviar o arquivo à internet.'),component:Load});
function Load(){const {importFile}=useApp();const id=useId(),[busy,setBusy]=useState(false),[status,setStatus]=useState(''),[error,setError]=useState(false);
 const load=async(file:File)=>{setBusy(true);setError(false);setStatus('Verificando arquivo…');try{const p=await importFile(file);setStatus(p?'Mapa guardado e ativado neste aparelho. Nenhum trajeto iniciado.':'Troca cancelada. Mapa e trajeto mantidos.');}catch(e){setError(true);setStatus(e instanceof Error?e.message:'Arquivo inválido.');}finally{setBusy(false);}};
 return <div className="space-y-4"><FlowTitle>Carregar mapa local</FlowTitle><p>O mapa inclui os caminhos, roteiros e áudios.</p><p>Escolha o ZIP entregue pela equipe, sem descompactar. O arquivo fica neste aparelho; ele não é enviado a um servidor. JSON antigo também é aceito.</p><Button asChild className="w-full"><label htmlFor={id} className="cursor-pointer"><FolderOpen aria-hidden/>Escolher arquivo local</label></Button><input id={id} aria-label="Arquivo do mapa" type="file" className="sr-only" accept=".zip,.json,application/zip,application/json" disabled={busy} onChange={e=>{const file=e.target.files?.[0];e.target.value='';if(file)void load(file);}}/>{status&&<p role={error?'alert':'status'}>{status}</p>}<Button asChild variant="outline" className="w-full"><Link to="/mapa">Mapa em uso</Link></Button></div>;
}
