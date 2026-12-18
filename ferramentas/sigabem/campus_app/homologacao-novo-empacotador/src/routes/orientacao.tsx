import { createFileRoute, Link } from "@tanstack/react-router";
import { Map, ArrowRight, FolderOpen } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Back, FlowTitle, IconBadge } from "@/components/flow-ui";
import { useApp } from "@/lib/app-state";
import { MapInformation } from "@/components/map-information";
import { pageHead } from "@/lib/page-head";
import { RoutePreferencesGate } from "@/components/route-preferences-ui";
import { routePreferencesSearch } from "@/lib/route-preferences";

export const Route = createFileRoute("/orientacao")({ head: () => pageHead("Escolher mapa", "Escolha seu mapa local para orientação por caminho tátil."), component: MapChoice });

function MapChoice() {
  const { ready, pkg, packageError, prefs } = useApp();
  if (ready && !prefs.routePreferencesCompleted) return <RoutePreferencesGate search={routePreferencesSearch("orientacao")} />;
  return <div className="space-y-5"><Back /><FlowTitle>Escolha seu mapa</FlowTitle>{!ready ? <p role="status">Carregando…</p> : <>{packageError && <p role="alert" className="text-destructive">{packageError}</p>}{pkg ? <><div className="map-band space-y-3"><IconBadge tone="amber"><Map className="size-6" /></IconBadge><MapInformation pkg={pkg} /></div><h2 className="text-xl font-bold">Escolha o tipo de apoio</h2><Button asChild className="w-full"><Link to={prefs.audioChoiceMade ? "/pontos" : "/audio"} search={{ origin: "", destination: "" }}>Orientação auxiliar ao piso tátil<ArrowRight aria-hidden /></Link></Button><Button asChild variant="outline" className="w-full"><Link to="/mapas/selecionar"><FolderOpen aria-hidden />Selecionar outro mapa</Link></Button></> : <><p>Nenhum mapa compatível disponível neste aparelho.</p><p>Obtenha o ZIP com a equipe responsável pelo mapa e escolha o arquivo neste aparelho.</p><Button asChild className="w-full"><Link to="/mapas/selecionar"><FolderOpen aria-hidden />Selecionar mapa</Link></Button></>}</>}</div>;
}

