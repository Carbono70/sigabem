import { createFileRoute, Link } from "@tanstack/react-router";
import { useEffect, useId, useRef, useState } from "react";
import { FolderOpen, Upload, X, ShieldCheck, LogOut } from "lucide-react";
import { supabase } from "@/integrations/supabase/client";
import { Button } from "@/components/ui/button";
import { Back, FlowTitle } from "@/components/flow-ui";
import { pageHead } from "@/lib/page-head";
import { RepositoryLogin } from "@/components/repository-login";
import { LIMITS, parsePackageFile, sha256Hex, ImportError, type StoredPackage } from "@/lib/package/importer";
import { mapCounts, mapLocation } from "@/lib/map-info";
import { canPublish, publishBundle, releaseRequest, PUBLISH_MAX_BYTES, type ReleaseRequest, type PublishPhase, PublishError } from "@/lib/publisher-api";

export const Route = createFileRoute("/repositorio/publicar")({
  head: () => pageHead("Publicar mapa", "Área restrita a publicadores autorizados do repositório privado de mapas do SigaBem."),
  component: PublishPage,
});

type Access = "checking" | "signed-out" | "denied" | "allowed" | "offline";
interface Checked { file: File; pkg: StoredPackage; release: ReleaseRequest }

function PublishPage() {
  const inputId = useId();
  const [access, setAccess] = useState<Access>("checking");
  const [checked, setChecked] = useState<Checked | null>(null);
  const [busy, setBusy] = useState<"" | "validating" | "uploading">("");
  const [sent, setSent] = useState(0);
  const [phase, setPhase] = useState<PublishPhase | "">("");
  const [message, setMessage] = useState<{ text: string; error: boolean } | null>(null);
  const [description, setDescription] = useState("");
  const controller = useRef<AbortController | null>(null);

  const refresh = async () => {
    const { data } = await supabase.auth.getSession();
    const token = data.session?.access_token;
    if (!token) { setAccess("signed-out"); return; }
    setAccess("checking");
    try { setAccess(await canPublish(token) ? "allowed" : "denied"); } catch { setAccess("offline"); }
  };
  useEffect(() => {
    void refresh();
    const { data } = supabase.auth.onAuthStateChange(event => { if (event === "SIGNED_IN" || event === "SIGNED_OUT" || event === "USER_UPDATED") void refresh(); });
    return () => data.subscription.unsubscribe();
  }, []);

  async function validate(file: File) {
    setChecked(null); setMessage(null); setBusy("validating");
    try {
      if (file.size > LIMITS.maxCompressedBytes) throw new Error("Arquivo acima de 256 MiB. Nada foi enviado.");
      const bytes = new Uint8Array(await file.arrayBuffer());
      const pkg = await parsePackageFile(file.name, bytes);
      if (pkg.source !== "zip") throw new Error("A publicação exige o ZIP completo com áudios. Nada foi enviado.");
      const release = releaseRequest(pkg, await sha256Hex(bytes), bytes.length);
      setChecked({ file, pkg, release });
    } catch (e) {
      setMessage({ text: `${e instanceof ImportError ? e.errors.join(" ") : (e as Error).message} Nada foi enviado.`, error: true });
    } finally { setBusy(""); }
  }

  async function send() {
    if (!checked) return;
    const { data } = await supabase.auth.getSession();
    const token = data.session?.access_token;
    if (!token) { setAccess("signed-out"); return; }
    setBusy("uploading"); setSent(0); setMessage(null);
    controller.current = new AbortController();
    try {
      const release = { ...checked.release, ...(description.trim() ? { description: description.trim() } : {}) };
      const result = await publishBundle(checked.file, release, token, { onProgress: setSent, onPhase: setPhase, signal: controller.current.signal });
      setMessage({ text: result.status === "already_published"
        ? `Esta versão já estava publicada (sequência ${result.release_sequence}). Nada foi alterado.`
        : `Publicado: ${release.map_name}, versão ${release.package_version}, sequência ${result.release_sequence}. Leitores autorizados já podem baixá-lo. Seu mapa ativo neste aparelho não foi alterado.`, error: false });
      setChecked(null);
    } catch (e) {
      const code = e instanceof PublishError ? e.code : "";
      const tail = code === "finalize_uncertain" ? " Seu mapa ativo neste aparelho não foi alterado."
        : code === "upload_cancelled" ? " Seu mapa ativo não foi alterado."
        : " O catálogo e seu mapa ativo não foram alterados.";
      setMessage({ text: `${(e as Error).message}${tail}`, error: true });
    } finally { setBusy(""); setPhase(""); controller.current = null; }
  }

  const m = checked?.pkg.manifest;
  const counts = checked ? mapCounts(checked.pkg.manifest) : null;
  return <div className="space-y-5">
    <Back to="/mapa" />
    <FlowTitle>Publicar mapa</FlowTitle>
    <p className="text-sm">Área restrita a publicadores autorizados. O arquivo enviado não é ativado neste aparelho.</p>
    {access === "checking" && <p role="status">Conferindo autorização…</p>}
    {access === "offline" && <section className="support-band space-y-3"><p role="alert">Não foi possível conferir a autorização. Verifique a conexão.</p><Button variant="outline" className="w-full" onClick={() => void refresh()}>Tentar novamente</Button><Button variant="outline" className="w-full" onClick={() => void supabase.auth.signOut()}><LogOut aria-hidden />Sair</Button></section>}
    {access === "signed-out" && <section className="support-band space-y-3"><RepositoryLogin /></section>}
    {access === "denied" && <section className="support-band space-y-3" role="alert"><p>Sua conta não está autorizada a publicar mapas. O acesso de leitura ao repositório não inclui publicação.</p><Button variant="outline" className="w-full" onClick={() => void supabase.auth.signOut()}><LogOut aria-hidden />Sair e entrar com outra conta</Button><Button asChild variant="outline" className="w-full"><Link to="/mapa">Voltar para Mapas</Link></Button></section>}
    {access === "allowed" && <>
      <section className="import-band space-y-3">
        <h2 className="text-xl font-bold">1. Escolher e validar o ZIP</h2>
        <p className="text-sm">A validação completa (esquema, compatibilidade, áudios e hash) acontece neste aparelho antes de qualquer envio.</p>
        <Button asChild variant="outline" className="w-full"><label htmlFor={inputId} className="cursor-pointer"><FolderOpen aria-hidden />{busy === "validating" ? "Validando arquivo…" : "Escolher ZIP"}</label></Button>
        <input id={inputId} type="file" className="sr-only" accept=".zip,application/zip" disabled={!!busy} onChange={e => { const f = e.target.files?.[0]; e.target.value = ""; if (f) void validate(f); }} />
      </section>
      {checked && m && counts && <section className="map-band space-y-3" aria-labelledby="publish-summary">
        <h2 id="publish-summary" className="text-xl font-bold"><ShieldCheck aria-hidden className="inline size-6" /> 2. Resumo validado</h2>
        <dl className="package-info grid gap-x-4 gap-y-1">
          <dt className="font-semibold">Nome</dt><dd>{checked.release.map_name}</dd>
          <dt className="font-semibold">Identificador</dt><dd>{m.package_id}</dd>
          <dt className="font-semibold">Versão</dt><dd>{m.package_version}</dd>
          <dt className="font-semibold">Local</dt><dd>{mapLocation(m)}</dd>
          <dt className="font-semibold">Voz</dt><dd>{m.voice_info?.name ?? "Não informada"}</dd>
          <dt className="font-semibold">Quantidades</dt><dd>{counts.pois} pontos, {counts.routes} rotas, {checked.pkg.audioVerifiedCount} áudios verificados</dd>
          <dt className="font-semibold">Status</dt><dd>{m.publication_status === "interface_test" ? "Teste da interface (não aprovado para orientação)" : m.publication_status}</dd>
          <dt className="font-semibold">Tamanho</dt><dd>{(checked.release.bytes / (1024 * 1024)).toLocaleString("pt-BR", { maximumFractionDigits: 2 })} MB</dd>
          <dt className="font-semibold">SHA-256</dt><dd className="font-mono text-sm">{checked.release.sha256}</dd>
        </dl>
        <label className="block">Descrição no catálogo (opcional)
          <textarea className="mt-1 w-full rounded-md border-2 border-input bg-card p-2" maxLength={1000} rows={3} value={description} disabled={!!busy} onChange={e => setDescription(e.target.value)} />
        </label>
        <Button className="w-full cta-button" disabled={!!busy} onClick={() => void send()}><Upload aria-hidden />{busy === "uploading" ? (phase === "finalizing" ? "Publicando…" : "Enviando…") : "Enviar e publicar"}</Button>
        {busy === "uploading" && <>
          <progress className="w-full" aria-label="Envio do mapa" value={sent} max={checked.release.bytes} />
          <p role="status">{Math.floor(sent / 1024)} de {Math.ceil(checked.release.bytes / 1024)} KB enviados</p>
          {phase === "finalizing"
            ? <p role="status">Finalizando a publicação no servidor. Esta etapa não pode ser cancelada.</p>
            : <Button variant="outline" className="w-full" onClick={() => controller.current?.abort()}><X aria-hidden />Cancelar envio</Button>}
        </>}
      </section>}
      <Button variant="outline" className="w-full" disabled={!!busy} onClick={() => void supabase.auth.signOut()}><LogOut aria-hidden />Sair</Button>
    </>}
    {message && <p role={message.error ? "alert" : "status"} className={message.error ? "text-destructive" : "font-semibold"}>{message.text}</p>}
  </div>;
}
