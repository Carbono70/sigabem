import { createFileRoute } from '@tanstack/react-router';
import { FlowTitle } from '@/components/flow-ui';
import { MapRepository } from '@/components/map-repository';
import { pageHead } from '@/lib/page-head';
export const Route=createFileRoute('/mapas/repositorio')({head:()=>pageHead('Repositório indisponível','Repositório remoto desativado na homologação; carregue mapas de arquivos locais.'),component:Repository});
function Repository(){return <div className="space-y-4"><FlowTitle>Buscar mapa no repositório</FlowTitle><MapRepository/></div>;}

