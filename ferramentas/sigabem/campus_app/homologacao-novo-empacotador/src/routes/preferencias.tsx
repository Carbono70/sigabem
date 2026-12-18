import { createFileRoute, Link } from "@tanstack/react-router";
import { useEffect, useState } from "react";
import { reviewStore } from "@/lib/review/store";
import { RotateCcw } from "lucide-react";
import { useApp, type FontScale } from "@/lib/app-state";
import { DEFAULT_PREFS } from "@/lib/prefs";
import { Button } from "@/components/ui/button";
import { Back, FlowTitle } from "@/components/flow-ui";
import { pageHead } from "@/lib/page-head";
import { APP_VERSION, isScreenReaderText } from "@/lib/package/compatibility";
import { useSender } from "@/lib/review/use-sender";
import { displayName } from "@/lib/review/sender";
import { HOMOLOGATION_MESSAGE } from "@/lib/homologation";
import { RoutePreferencesSummary } from "@/components/route-preferences-ui";
import { routePreferencesSearch } from "@/lib/route-preferences";
export const Route = createFileRoute("/preferencias")({ head: () => pageHead("Preferências", "Escolha áudio, detalhes, tamanho de texto e contraste."), component: Preferences });
function Preferences() {
 const { pkg,prefs,setPrefs,confirm,reviewAccess,reviewEnabled,enableReviewMode,disableReviewMode,repositoryUserId } = useApp();
 const sender = useSender(repositoryUserId); const [nameMsg, setNameMsg] = useState("");
 useEffect(() => setNameMsg(""), [repositoryUserId]);
 const [hasRecords,setHasRecords] = useState(false); const [reviewMsg,setReviewMsg] = useState(""); const [checking,setChecking] = useState(false);
 useEffect(() => { let live = true; setHasRecords(false); if(repositoryUserId && reviewAccess !== "none") reviewStore().list(repositoryUserId).then(l => live && setHasRecords(l.length > 0)).catch(() => {}); return () => { live = false; }; },[repositoryUserId,reviewAccess]);
 const toggle = async (on: boolean) => { setReviewMsg(""); if(!on) { disableReviewMode(); return; } setChecking(true); try { await enableReviewMode(); } catch(e) { setReviewMsg(e instanceof Error ? e.message : "Não foi possível ativar."); } finally { setChecking(false); } };
 return <div className="space-y-6"><Back /><FlowTitle>Preferências</FlowTitle><p className="text-sm">Versão do aplicativo: {APP_VERSION}</p>
 <RoutePreferencesSummary manifest={pkg?.manifest} preferences={prefs.routePreferences} search={routePreferencesSearch("preferencias")} />
 {isScreenReaderText(pkg?.manifest) && <p role="note">Este mapa contém somente texto. Use o leitor de tela do aparelho; as gravações do SigaBem ficam indisponíveis enquanto ele estiver ativo.</p>}
 <fieldset className="preferences-audio space-y-3"><legend className="font-bold mb-2">Como ouvir as instruções</legend>{([["app_audio","Áudios do SigaBem","Gravações importadas ao entrar ou trocar instruções durante o percurso. Você pode pausar ou ouvir novamente."],["screen_reader","Meu leitor de tela","Usa o leitor configurado no aparelho. O SigaBem não toca gravações nem cria outra voz."]] as const).map(([value,label,hint]) => <label className="choice-row flex gap-3 items-start cursor-pointer" key={value}><input type="radio" name="output" disabled={isScreenReaderText(pkg?.manifest) && value === "app_audio"} checked={prefs.outputMode === value} onChange={() => setPrefs({...prefs,outputMode:value,audioChoiceMade:true})} /><span><span className="block font-semibold">{label}</span><span className="block text-sm text-muted-foreground">{hint}</span></span></label>)}</fieldset>
 <fieldset className="support-band space-y-2"><legend className="font-bold mb-2">Detalhe padrão das instruções</legend>{([["trecho","Por trecho"],["detalhado","Segmento a segmento"]] as const).map(([value,label]) => <label key={value} className="tap flex gap-3 items-center"><input type="radio" name="detail" checked={prefs.detailMode === value} onChange={() => setPrefs({...prefs,detailMode:value})} />{label}</label>)}</fieldset>
 <fieldset className="preference-size"><legend className="font-bold mb-2">Tamanho do texto</legend><div className="control-grid">{([100,125,150,200] as FontScale[]).map(value => <label key={value} className="tap flex items-center gap-2 rounded-md border-2 p-2"><input type="radio" name="scale" checked={prefs.fontScale === value} onChange={() => setPrefs({...prefs,fontScale:value})} />{value}%</label>)}</div></fieldset>
 <label className="tap flex items-center gap-3 font-semibold"><input type="checkbox" checked={prefs.highContrast} onChange={e => setPrefs({...prefs,highContrast:e.target.checked})} />Alto contraste</label>
 <p className="text-sm text-muted-foreground">Velocidade do leitor: ajuste no seu aparelho. Ajuste de velocidade das gravações: em breve.</p>
 {reviewEnabled && reviewAccess === "write" && repositoryUserId && <section className="space-y-2" aria-labelledby="sender-preferences-title"><h2 id="sender-preferences-title" className="font-bold">Nome nos envios</h2>
  {repositoryUserId ? <><label htmlFor="preferences-sender" className="font-semibold block">Nome</label><input id="preferences-sender" className="w-full border-2 rounded-md p-2 bg-card" maxLength={80} value={sender.name} aria-describedby="preferences-sender-hint" onChange={e => { sender.setName(e.target.value); setNameMsg(""); }} /><p id="preferences-sender-hint" className="text-sm">Nome usado para identificar seus envios de anotações. Fica neste aparelho, separado por conta; você pode editar antes de enviar.</p><Button type="button" variant="outline" onClick={() => { if (!displayName(sender.name)) { setNameMsg("Informe um nome antes de salvar."); return; } setNameMsg(sender.remember() ? "Nome salvo neste aparelho para esta conta." : "Não foi possível guardar o nome neste aparelho. Tente novamente."); }}>Salvar nome</Button>{nameMsg && <p role="status">{nameMsg}</p>}</> : <p className="text-sm">O nome para envios fica disponível com uma conta no modo anotado. A navegação normal não exige entrar em uma conta.</p>}
 </section>}
 {(reviewAccess === "write" || (reviewAccess === "read" && hasRecords)) && <section className="support-band space-y-3" aria-labelledby="review-mode"><h2 id="review-mode" className="font-bold">Modo anotado (equipe autorizada)</h2>
  <p className="text-sm">O modo normal é o padrão. O modo anotado permite registrar observações de campo durante o percurso. As anotações ficam só neste aparelho; você pode baixar um arquivo local. Envio remoto: {HOMOLOGATION_MESSAGE} Ao reabrir o app, volta ao modo normal.</p>
  {reviewAccess === "write" ? <label className="tap flex items-center gap-3 font-semibold"><input type="checkbox" checked={reviewEnabled} disabled={checking} onChange={e => void toggle(e.target.checked)} />{checking ? "Confirmando acesso…" : "Ativar modo anotado"}</label> : <p role="status">Sem conexão ou acesso não confirmado. Criar e editar anotações exige internet nesta etapa; suas anotações guardadas continuam aqui.</p>}
  {reviewMsg && <p role="alert" className="text-destructive">{reviewMsg}</p>}
  <Button asChild variant="outline" className="w-full"><Link to="/anotacoes">Minhas anotações</Link></Button></section>}
 <Button className="w-full" variant="outline" onClick={async () => { if(await confirm("Restaurar preferências?", "Mapas, progresso do trajeto e nome para envios serão mantidos.", "Restaurar preferências", "Manter preferências")) setPrefs({...DEFAULT_PREFS}); }}><RotateCcw aria-hidden />Restaurar preferências</Button></div>;
}

