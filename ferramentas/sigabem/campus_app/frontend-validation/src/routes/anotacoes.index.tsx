import { createFileRoute, Link } from "@tanstack/react-router";
import { useEffect, useMemo, useRef, useState } from "react";
import { Download, Pencil, Share2, Trash2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { FlowTitle } from "@/components/flow-ui";
import { useApp } from "@/lib/app-state";
import { pageHead } from "@/lib/page-head";
import { reviewCategoryLabel, type ReviewAnnotation } from "@/lib/review/model";
import { reviewStore } from "@/lib/review/store";
import { buildReviewExport, exportSummary } from "@/lib/review/export";
import { SenderField } from "@/components/review-send";
import { useSender } from "@/lib/review/use-sender";
import { useOwnedLoad } from "@/lib/review/use-owned";

export const Route = createFileRoute("/anotacoes/")({ head: () => pageHead("Minhas anotações", "Anotações de campo guardadas somente neste aparelho."), component: List });
const label = reviewCategoryLabel;

interface Prepared { file: File; url: string; reviewId: string; key: string }

function List() {
  const { ready, pkg, repositoryUserId, reviewAccess, confirm } = useApp();
  const sender = useSender(repositoryUserId);
  const owner = reviewAccess === "none" ? null : repositoryUserId;
  const { loaded, data: items, error: loadError, reload, isCurrent } = useOwnedLoad(owner, u => reviewStore().list(u));
  const accessRef = useRef(reviewAccess); accessRef.current = reviewAccess;
  const [msg, setMsg] = useState(""); const [error, setError] = useState("");
  const [selected, setSelected] = useState<ReadonlySet<string>>(new Set());
  const [prepared, setPrepared] = useState<Prepared | null>(null);
  const [preparing, setPreparing] = useState(false);
  const preparedRef = useRef<Prepared | null>(null); preparedRef.current = prepared;

  // A prepared file is only valid for the exact selection/content/account that produced it.
  const selectionKey = useMemo(
    () => JSON.stringify([owner, sender.name, [...selected].sort(), (items ?? []).filter(a => selected.has(a.id)).map(a => `${a.id}:${a.updated_at}`)]),
    [owner, sender.name, selected, items],
  );
  const invalidate = () => { if (preparedRef.current) { URL.revokeObjectURL(preparedRef.current.url); setPrepared(null); } };
  useEffect(() => () => { if (preparedRef.current) URL.revokeObjectURL(preparedRef.current.url); }, []);
  useEffect(() => { setSelected(new Set()); invalidate(); setMsg(""); setError(""); }, [owner]);
  useEffect(() => { if (prepared && prepared.key !== selectionKey) invalidate(); }, [selectionKey, prepared]);

  if (!ready) return <p role="status">Carregando…</p>;
  if (!owner) return <div className="space-y-4"><FlowTitle>Minhas anotações</FlowTitle><p>Entre no repositório de mapas com uma conta autorizada para ver suas anotações.</p><Button asChild variant="outline"><Link to="/mapa">Ir para Mapas</Link></Button></div>;
  if (!loaded || !items) return loadError ? <p role="alert" className="text-destructive">Não foi possível ler as anotações deste aparelho.</p> : <p role="status">Carregando…</p>;

  const chosen = items.filter(a => selected.has(a.id));
  const summary = exportSummary(chosen);
  const toggle = (id: string, on: boolean) => { invalidate(); setSelected(s => { const next = new Set(s); if (on) next.add(id); else next.delete(id); return next; }); setMsg(""); };
  const toggleAll = (on: boolean) => { invalidate(); setSelected(on ? new Set(items.map(a => a.id)) : new Set()); setMsg(""); };

  const remove = async (a: ReviewAnnotation) => {
    const who = owner;
    if (!(await confirm("Excluir anotação?", "A anotação e as fotos serão apagadas deste aparelho. Isso não pode ser desfeito.", "Excluir", "Manter anotação"))) return;
    // Re-check with current refs: the account or permission may have changed while the dialog was open.
    if (!isCurrent(who) || accessRef.current !== "write") { setError("Acesso alterado. Nada foi excluído."); return; }
    try { await reviewStore().remove(who, a.id); if (isCurrent(who)) { invalidate(); setMsg("Anotação excluída."); await reload(); } } catch { if (isCurrent(who)) setError("Não foi possível excluir. A anotação foi mantida."); }
  };

  const prepare = async () => {
    const who = owner; setPreparing(true); setError(""); setMsg(""); invalidate();
    try {
      const result = await buildReviewExport({ annotations: chosen, pkg, senderName: sender.name, getSchemeBytes: sha => reviewStore().getScheme(sha) });
      if (!isCurrent(who)) return; // account changed while building: discard silently
      if (!result.ok) { setError(result.errors.join(" ")); return; }
      const file = new File([result.bytes as unknown as ArrayBuffer], result.fileName, { type: "application/zip" });
      sender.remember();
      setPrepared({ file, url: URL.createObjectURL(file), reviewId: result.reviewId, key: selectionKey });
      setMsg("Arquivo pronto. Baixe ou compartilhe você mesmo; nada foi enviado automaticamente.");
    } catch {
      if (isCurrent(who)) setError("Não foi possível preparar o arquivo. Nada foi exportado.");
    } finally { if (isCurrent(who)) setPreparing(false); }
  };

  // Called directly from the click with the already-prepared file, so the browser keeps user activation.
  const share = () => {
    const file = preparedRef.current?.file;
    if (!file) return;
    navigator.share({ files: [file], title: "Anotações de campo — SigaBem" }).catch((e: unknown) => {
      if (e instanceof DOMException && e.name === "AbortError") { setMsg("Compartilhamento cancelado. O arquivo continua pronto para baixar ou compartilhar."); return; }
      setError("Não foi possível compartilhar. Baixe o arquivo e envie manualmente.");
    });
  };
  const canShare = !!prepared && typeof navigator.canShare === "function" && navigator.canShare({ files: [prepared.file] });

  return <div className="space-y-5">
    <Button asChild variant="ghost" size="sm" className="justify-start px-0"><Link to="/preferencias">Voltar a Preferências</Link></Button>
    <FlowTitle>Minhas anotações</FlowTitle>
    <p className="text-sm">Guardadas só neste aparelho e navegador, ligadas à sua conta. Para enviar à equipe, selecione as anotações, prepare o arquivo e compartilhe você mesmo (por exemplo, anexando no WhatsApp ou e-mail). Nada é enviado automaticamente.</p>
    {reviewAccess !== "write" && <p role="status" className="font-semibold">Sem conexão ou acesso não confirmado: você pode ver e exportar suas anotações, mas não criar, editar ou excluir nesta etapa.</p>}
    {msg && <p role="status">{msg}</p>}{error && <p role="alert" className="text-destructive">{error}</p>}
    {items.length === 0 ? <p>Nenhuma anotação guardada.</p> : <>
      <section className="support-band space-y-3" aria-labelledby="export-title">
        <h2 id="export-title" className="font-bold">Exportar para a equipe</h2>
        <label className="tap flex items-center gap-3"><input type="checkbox" checked={selected.size === items.length && items.length > 0} onChange={e => toggleAll(e.target.checked)} />Selecionar todas</label>
        <p className="text-sm" role="status">
          {chosen.length === 0 ? "Nenhuma anotação selecionada." : summary.mixed
            ? "A seleção mistura mapas ou versões diferentes. Selecione as anotações de um único mapa e versão."
            : `${summary.count} selecionada(s) · ${summary.photos} foto(s) · ${summary.mapLabel}`}
        </p>
        <SenderField name={sender.name} setName={sender.setName} disabled={preparing} />
        {!prepared ? (
          <Button className="w-full" disabled={!chosen.length || summary.mixed || preparing} onClick={() => void prepare()}>
            {preparing ? "Preparando…" : "Preparar arquivo"}
          </Button>
        ) : (
          <div className="control-grid">
            <Button asChild className="w-full"><a href={prepared.url} download={prepared.file.name}><Download aria-hidden />Baixar arquivo</a></Button>
            {canShare && <Button variant="outline" className="w-full" onClick={share}><Share2 aria-hidden />Compartilhar</Button>}
            <Button variant="ghost" className="w-full" onClick={invalidate}>Descartar arquivo preparado</Button>
          </div>
        )}
        {prepared && <p className="text-sm text-muted-foreground">O arquivo inclui o nome informado do remetente, sem comprovar autoria dos relatos e sem identificadores da conta. As fotos são os arquivos originais e podem conter metadados do aparelho.</p>}
      </section>
      <ul className="space-y-3">{items.map(a => <li key={a.id} className="rounded-lg border-2 bg-card p-4 space-y-2">
        <label className="tap flex items-center gap-3 font-bold"><input type="checkbox" checked={selected.has(a.id)} onChange={e => toggle(a.id, e.target.checked)} />{label(a.category)}</label>
        <p className="whitespace-pre-wrap">{a.description}</p>
        <p className="text-sm text-muted-foreground">{a.context.route_title}{a.context.section ? ` · ${a.context.section.title}` : ""} · {new Date(a.updated_at).toLocaleString("pt-BR")}{a.photos.length ? ` · ${a.photos.length} foto(s)` : ""}{a.location_scheme ? ` · célula ${a.location_scheme.cell}` : ""}</p>
        <div className="control-grid">
          <Button asChild variant="outline"><Link to="/anotacoes/editar" search={{ id: a.id }}><Pencil aria-hidden />{reviewAccess === "write" ? "Abrir" : "Ver"}<span className="sr-only">: {label(a.category)}</span></Link></Button>
          {reviewAccess === "write" && <Button variant="outline" onClick={() => void remove(a)}><Trash2 aria-hidden />Excluir<span className="sr-only">: {label(a.category)}</span></Button>}
        </div></li>)}</ul>
    </>}
  </div>;
}
