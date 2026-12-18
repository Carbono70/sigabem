import { isScreenReaderText } from "@/lib/package/compatibility";
import { createFileRoute, useNavigate } from "@tanstack/react-router";
import { useState } from "react";
import { ArrowRight, Headphones, Ear } from "lucide-react";
import { useApp } from "@/lib/app-state";
import type { OutputMode } from "@/lib/prefs";
import { Button } from "@/components/ui/button";
import { Back, FlowTitle, IconBadge } from "@/components/flow-ui";
import { pageHead } from "@/lib/page-head";
import { routePreferencesSearch } from "@/lib/route-preferences";
export const Route = createFileRoute("/audio")({ head: () => pageHead("Como ouvir", "Escolha áudios importados ou seu leitor de tela para as instruções."), component: AudioChoice });
function AudioChoice() {
 const { pkg, prefs, setPrefs, ready } = useApp(); const [choice, setChoice] = useState<OutputMode | null>(null); const navigate = useNavigate();
 if (ready && isScreenReaderText(pkg?.manifest)) return <div className="space-y-5"><FlowTitle>Usar leitor de tela</FlowTitle><p>Este mapa contém somente texto. Use o leitor de tela configurado no aparelho. O SigaBem não reproduz gravações nem cria outra voz.</p><Button onClick={() => void navigate(prefs.routePreferencesCompleted ? { to: "/pontos", search: {origin:"",destination:""} } : { to: "/preferencias-trajeto", search: routePreferencesSearch("pontos") })}>Continuar</Button></div>;
 return <div className="space-y-5"><Back /><FlowTitle>Como prefere ouvir as instruções?</FlowTitle><fieldset className="audio-choice space-y-3"><legend className="sr-only">Áudio das instruções</legend>{([["app_audio", "Áudios do SigaBem", Headphones], ["screen_reader", "Meu leitor de tela", Ear]] as const).map(([value,label,Icon]) => <label key={value} className="choice-row flex items-center gap-3 cursor-pointer"><input type="radio" name="initial-audio" checked={choice === value} onChange={() => setChoice(value)} /><IconBadge tone="lilac"><Icon className="size-6 shrink-0" /></IconBadge><span className="font-semibold">{label}</span></label>)}</fieldset><p className="text-muted-foreground">Você pode mudar isso depois, em Preferências.</p><p className="text-sm">Meu leitor de tela usa o leitor já configurado no seu aparelho. As gravações importadas podem ser ouvidas na apresentação, na preparação e durante o percurso.</p><Button className="w-full" disabled={!ready || !choice} onClick={() => { if (!choice) return; setPrefs({ ...prefs, outputMode: choice, audioChoiceMade: true }); void navigate(prefs.routePreferencesCompleted ? { to: "/pontos", search: {origin:"",destination:""} } : { to: "/preferencias-trajeto", search: routePreferencesSearch("pontos") }); }}>Continuar<ArrowRight aria-hidden /></Button></div>;
}


