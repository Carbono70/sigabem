import { createFileRoute, Link, useNavigate } from "@tanstack/react-router";
import { Play, Plus } from "lucide-react";
import { Button } from "@/components/ui/button";
import { useApp } from "@/lib/app-state";
import { pageHead } from "@/lib/page-head";
import { ServiceIcons } from "@/components/service-icons";
export const Route = createFileRoute("/")({ head: () => pageHead("Início", "Escolha um serviço de orientação do SigaBem."), component: Home });
function Home() {
 const { ready, prefs, session, endJourney } = useApp(); const navigate = useNavigate();
 const start = async () => { if (await endJourney()) void navigate({ to: "/orientacao" }); };
 return <div className="home-screen space-y-6"><h1 className="sr-only">SigaBem</h1>
 {ready && session && !session.arrived && <section className="support-band space-y-3"><p className="font-semibold">Seu trajeto está {session.paused ? "pausado" : "em andamento"}.</p><Button asChild className="w-full"><Link to="/percurso"><Play aria-hidden />Retomar trajeto</Link></Button><Button variant="outline" className="w-full" onClick={() => void start()}><Plus aria-hidden />Iniciar outro</Button></section>}
  <div className="grid gap-4"><Button variant="outline" size="lg" className="service-choice service-tactile justify-start text-left" disabled={!ready} onClick={() => void start()}><ServiceIcons /><span>Orientação auxiliar ao piso tátil</span></Button></div></div>;
}

