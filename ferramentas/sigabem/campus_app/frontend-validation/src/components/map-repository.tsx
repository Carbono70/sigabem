import { useEffect, useState } from "react";
import { Link } from "@tanstack/react-router";
import { Download, RefreshCw, X, Check, Library, Upload } from "lucide-react";
import { supabase } from "@/integrations/supabase/client";
import { canPublish } from "@/lib/publisher-api";
import { Button } from "@/components/ui/button";
import { IconBadge } from "@/components/flow-ui";
import { useApp } from "@/lib/app-state";
import { catalogCompatibility, sortCatalog } from "@/lib/package/catalog-compatibility";
import { releaseAvailability, type Availability } from "@/lib/package/repository";
import { MAP_CATALOG_URL } from "@/lib/repository-config";
import { RepositoryLogin } from "./repository-login";

const labels: Record<Availability, string> = {
  same: "Nenhuma nova versão para este mapa.", newer: "Nova versão disponível.", older: "Versão anterior disponível; seu mapa não precisa ser substituído.",
  unknown: "Versão disponível. Não foi possível determinar se é mais recente que seu mapa local.", different: "Disponível para baixar.", conflict: "Dados de versão inconsistentes. Download indisponível.",
};
export function MapRepository() {
  const { pkg, catalog, catalogState, catalogError, checkUpdates, downloadMap, download, cancelDownload, keepCurrentMap, repositoryAuth, signOutRepository,partialDownloads,discardPartial } = useApp();
  const busy = download.phase !== "idle";
  const [publisher, setPublisher] = useState(false);
  useEffect(() => {
    // Live server-side check; the link is a convenience, the publish page and RPCs re-verify.
    let live = true; setPublisher(false);
    if (repositoryAuth !== "signed-in") return;
    void Promise.resolve().then(()=>supabase.auth.getSession()).then(({ data }) => data.session?.access_token ? canPublish(data.session.access_token) : false).then(ok => { if (live) setPublisher(ok); }).catch(() => undefined);
    return () => { live = false; };
  }, [repositoryAuth]);
  return <section className="support-band space-y-3" aria-labelledby="repository-heading">
    <IconBadge tone="lilac"><Library aria-hidden className="size-6" /></IconBadge>
    <h2 id="repository-heading" className="text-xl font-bold">Repositório de mapas</h2>
    <p className="text-sm">Mapas já baixados continuam neste aparelho, mesmo offline, após sair ou com a sessão expirada.</p>
    <p className="text-sm">Ao sair, as partes de downloads incompletos são apagadas; o mapa ativo é mantido.</p>
    {repositoryAuth === "signed-out" ? <RepositoryLogin /> : <Button variant="outline" className="w-full" onClick={() => void signOutRepository()}>Sair do repositório</Button>}
    {publisher && <Button asChild variant="outline" className="w-full"><Link to="/repositorio/publicar"><Upload aria-hidden />Publicar mapa</Link></Button>}
    {catalogState === "unconfigured" ? <p>Repositório ainda não disponível; use um arquivo local.</p> : repositoryAuth === "signed-in" ? <>
      <Button variant="outline" className="w-full" disabled={catalogState === "checking" || busy} onClick={() => void checkUpdates(true)}><RefreshCw aria-hidden />Verificar atualizações</Button>
      {catalogState === "checking" && <p role="status">Conferindo catálogo… Seu mapa atual continua disponível.</p>}
      {catalogError && <p role="status">{catalogError}</p>}
      {catalog && catalogState !== "ready" && <p className="text-sm">Última consulta abaixo; disponibilidade não confirmada agora.</p>}
      {catalogState === "ready" && catalog?.maps.length === 0 && <p>Nenhum mapa disponível no catálogo.</p>}
      {(catalog ? sortCatalog(catalog.maps) : []).map(r => {
        const availability = releaseAvailability(pkg, r, MAP_CATALOG_URL);
        const compatibility = catalogCompatibility(r);
        return <article key={r.package_id} className="border-t border-input pt-3 space-y-2 break-words">
          <h3 className="font-bold">{r.map_name}</h3>
          <p>Versão {r.package_version} · {(r.bytes / (1024 * 1024)).toLocaleString("pt-BR", { maximumFractionDigits: 2 })} MB</p>
          <p className="font-semibold">{compatibility.state === "compatible" ? "Compatível" : compatibility.state === "incompatible" ? "Incompatível" : "Compatibilidade a verificar"}</p><p className="text-sm">{compatibility.message}</p>
          <p className="font-semibold">{r.publication_status === "interface_test" ? "Teste da interface — em revisão, não aprovado para orientação." : `Status informado: ${r.publication_status}`}</p>
          {r.description && <p>{r.description}</p>}
          <p>{catalogState === "ready" ? labels[availability] : "Consulta anterior; verifique a conexão para conferir versões."}</p>
          {availability !== "same" && <Button className="w-full" disabled={busy || catalogState !== "ready" || availability === "conflict" || compatibility.state === "incompatible"} onClick={() => void downloadMap(r)}><Download aria-hidden />{partialDownloads?.includes(r.release_id??"") ? "Retomar download" : availability === "newer" ? "Atualizar mapa" : "Baixar mapa"}</Button>}
          {partialDownloads?.includes(r.release_id??"") && <Button variant="outline" className="w-full" disabled={busy} onClick={()=>void discardPartial(r)}><X aria-hidden />Descartar download parcial</Button>}
        </article>;
      })}
      {pkg && <Button variant="outline" className="w-full" disabled={busy} onClick={keepCurrentMap}><Check aria-hidden />Manter mapa atual</Button>}
    </> : null}
    {busy && <><p role="status">{download.message}</p><progress className="w-full" aria-label="Download do mapa" value={download.received} max={download.total} /><p className="text-sm">{Math.floor(download.received / 1024)} de {Math.ceil(download.total / 1024)} KB</p>{download.phase !== "consent" && <Button variant="outline" className="w-full" onClick={cancelDownload}><X aria-hidden />Cancelar download</Button>}</>}
    {!busy && download.message && <p role={download.error ? "alert" : "status"}>{download.message}</p>}
  </section>;
}
