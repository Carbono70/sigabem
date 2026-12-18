import { createFileRoute, Link } from "@tanstack/react-router";
import { Map, ArrowRight, FolderOpen } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Back, FlowTitle, IconBadge } from "@/components/flow-ui";
import { useApp } from "@/lib/app-state";
import { MapInformation } from "@/components/map-information";
import { pageHead } from "@/lib/page-head";
import { MapRepository } from "@/components/map-repository";
export const Route = createFileRoute("/orientacao")({ head: () => pageHead("Escolher mapa", "Escolha seu mapa local para orientação por caminho tátil."), component: MapChoice });
function MapChoice() { const { ready, pkg, packageError } = useApp(); return <div className="space-y-5"><Back /><FlowTitle>Escolha seu mapa</FlowTitle>{!ready ? <p role="status">Carregando…</p> : <>{packageError && <p role="alert" className="text-destructive">{packageError}</p>}{pkg ? <><div className="map-band space-y-3"><IconBadge tone="amber"><Map className="size-6" /></IconBadge><MapInformation pkg={pkg} /></div><Button asChild className="w-full"><Link to="/pontos" search={{origin:"",destination:""}}>Usar este mapa<ArrowRight aria-hidden /></Link></Button><Button asChild variant="outline" className="w-full"><Link to="/mapa"><FolderOpen aria-hidden />Escolher outro mapa local</Link></Button></> : <><p>Nenhum mapa compatível disponível neste aparelho.</p><p>Obtenha o ZIP com a equipe responsável pelo mapa e escolha o arquivo neste aparelho.</p><Button asChild className="w-full"><Link to="/mapa"><FolderOpen aria-hidden />Importar mapa</Link></Button></>}<MapRepository /></>}</div>; }
