import { createFileRoute } from '@tanstack/react-router';
import { FlowTitle } from '@/components/flow-ui';
import { MapRepository } from '@/components/map-repository';
import { pageHead } from '@/lib/page-head';
export const Route=createFileRoute('/mapas/repositorio')({head:()=>pageHead('Buscar mapa no repositório','Consulte e baixe mapas do repositório privado autorizado, preservando seus mapas locais.'),component:Repository});
function Repository(){return <div className="space-y-4"><FlowTitle>Buscar mapa no repositório</FlowTitle><MapRepository/></div>;}
