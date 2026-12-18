import { createFileRoute, Link } from "@tanstack/react-router";
import { useId, useState } from "react";
import { CircleHelp, FolderOpen, ShieldCheck, RotateCcw, ArrowRight, Map } from "lucide-react";
import { useApp } from "@/lib/app-state";
import { verifyStoredPackage, ImportError } from "@/lib/package/importer";
import { Button } from "@/components/ui/button";
import { Back, FlowTitle, IconBadge } from "@/components/flow-ui";
import { pageHead } from "@/lib/page-head";
import { MapRepository } from "@/components/map-repository";
import { MapInformation } from "@/components/map-information";
export const Route = createFileRoute("/mapa")({ head: () => pageHead("Mapas", "Importe, confira ou restaure seu mapa local com caminhos, roteiros e áudios."), component: Maps });
function Maps() {
 const { ready,pkg,previous,hasPrevious,packageError,importFile,restorePrevious } = useApp(); const id = useId(); const [busy,setBusy] = useState(false); const [status,setStatus] = useState(""); const [error,setError] = useState(false);
 const run = async (fn: () => Promise<void>) => { setBusy(true); setStatus(""); setError(false); try { await fn(); } catch(e) { setError(true); setStatus(e instanceof ImportError ? e.errors.join(" ") : (e as Error).message); } finally { setBusy(false); } };
 return <div className="space-y-5"><Back /><FlowTitle>Mapas</FlowTitle><p className="text-sm">O mapa inclui os caminhos, roteiros e áudios.</p><Link to="/ajuda" hash="carregar" className="help-inline tap"><CircleHelp aria-hidden className="size-5" />Como carregar um mapa?</Link>{!ready ? <p role="status">Carregando…</p> : <>
  {packageError && <p role="alert" className="text-destructive">{packageError} Os dados guardados não foram apagados. Importe outro mapa ou restaure o anterior.</p>}
  {pkg ? <section className="map-band space-y-3"><IconBadge tone="amber"><Map className="size-6" /></IconBadge><MapInformation pkg={pkg} /><p className="text-sm text-muted-foreground">Guardado neste aparelho</p><Button asChild className="w-full"><Link to="/pontos" search={{origin:"",destination:""}}>Usar este mapa<ArrowRight aria-hidden /></Link></Button><Button variant="outline" className="w-full" disabled={busy} onClick={() => void run(async () => { await verifyStoredPackage(pkg); setStatus("Integridade conferida. Isso não comprova autoria nem segurança do percurso."); })}><ShieldCheck aria-hidden />Verificar integridade</Button></section> : <p>Nenhum mapa compatível disponível neste aparelho.</p>}
 <section className="import-band space-y-3"><h2 className="text-xl font-bold">{pkg ? "Escolher outro mapa" : "Importar mapa"}</h2><p className="text-sm">Obtenha o ZIP com a equipe responsável pelo mapa. Escolha o arquivo neste aparelho; ele não é enviado a um servidor. JSON anterior também é aceito.</p><Button asChild className="w-full" variant={pkg ? "outline" : "default"}><label htmlFor={id} className="cursor-pointer"><FolderOpen aria-hidden />{busy ? "Verificando arquivo…" : "Importar mapa"}</label></Button><input id={id} type="file" className="sr-only" accept=".zip,.json,application/zip,application/json" disabled={busy} onChange={e => { const file = e.target.files?.[0]; e.target.value = ""; if(file) void run(async () => { const p = await importFile(file); setStatus(p ? `Mapa versão ${p.manifest.package_version} ativado. Escolha os pontos para continuar.` : "Troca cancelada. Mapa e trajeto mantidos."); }); }} /></section>
  {hasPrevious && <section className="support-band space-y-2"><h2 className="text-xl font-bold">Mapa anterior</h2>{previous && <MapInformation pkg={previous} />}<Button variant="outline" className="w-full" disabled={busy} onClick={() => void run(async () => { await restorePrevious(); setStatus("Operação concluída. Confira o mapa ativo acima."); })}><RotateCcw aria-hidden />Restaurar mapa anterior</Button></section>}
 {status && <p role={error ? "alert" : "status"} className={error ? "text-destructive" : "font-semibold"}>{status}</p>}
  <MapRepository /><p className="text-sm text-muted-foreground">O mapa guardado pode ser usado sem consultar a rede.</p></>}</div>;
}
