import { createFileRoute, Link, useBlocker, useNavigate } from "@tanstack/react-router";
import { useEffect, useMemo, useRef, useState } from "react";
import { Camera, Images, Save, Trash2, Send, MapPin, ListChecks, Volume2, MessageSquare } from "lucide-react";
import { Button } from "@/components/ui/button";
import { FlowTitle } from "@/components/flow-ui";
import { useApp } from "@/lib/app-state";
import { pageHead } from "@/lib/page-head";
import { acceptPhotos, buildAnnotation, draftErrors, PHOTO_LIMITS, REVIEW_CATEGORIES, LEGACY_CATEGORY, REVIEW_PERSISTENCE, reviewSchemeEntry, type ReviewAnnotation, type ReviewContext, type ReviewDraft } from "@/lib/review/model";
import { reviewStore } from "@/lib/review/store";
import { locationErrors } from "@/lib/review/location";
import type { ReviewScheme } from "@/lib/review/scheme";
import { SchemeMarker } from "@/components/review-scheme";
import { prepareReviewFile, ReviewSendPanel, SenderField, type PreparedReview } from "@/components/review-send";
import { useSender } from "@/lib/review/use-sender";
import { displayName } from "@/lib/review/sender";
import { ReviewContextLine } from "@/components/review-context";
import { HOMOLOGATION_MESSAGE } from "@/lib/homologation";

export const Route = createFileRoute("/anotacoes/editar")({
  validateSearch: (s: Record<string, unknown>): { id?: string } => (typeof s["id"] === "string" && s["id"] ? { id: s["id"] } : {}),
  head: () => pageHead("Anotação", "Registro local de observação de campo no modo anotado."),
  component: Editor,
});
const empty: ReviewDraft = { category: "", description: "", location_text: "", persistence: "unknown", location: null, photos: [] };
const signature = (d: ReviewDraft) => JSON.stringify([d.category, d.description, d.location_text, d.persistence, d.location, d.photos.map(p => p.id)]);

function Editor() {
  const { id } = Route.useSearch(); const navigate = useNavigate();
  const { ready, pkg, prefs, repositoryUserId, reviewAccess, reviewEnabled, reviewCapture, setReviewCapture, confirm } = useApp();
  const sender = useSender(repositoryUserId);
  const [prepared, setPrepared] = useState<PreparedReview | null>(null);
  const preparedRef = useRef<PreparedReview | null>(null); preparedRef.current = prepared;
  const generation = useRef(0);
  const savingRef = useRef(false);
  const accessRef = useRef(reviewAccess); accessRef.current = reviewAccess;
  const mayExport = () => accessRef.current !== "none";
  useEffect(() => () => { generation.current++; if (preparedRef.current) URL.revokeObjectURL(preparedRef.current.url); }, []);
  const [previous, setPrevious] = useState<ReviewAnnotation | null>(null);
  const [context, setContext] = useState<ReviewContext | null>(null);
  const [draft, setDraft] = useState<ReviewDraft>(empty);
  const [baseline, setBaseline] = useState(signature(empty));
  const [loading, setLoading] = useState(true);
  const [errors, setErrors] = useState<Partial<Record<"category" | "description", string>>>({});
  const [photoErrors, setPhotoErrors] = useState<string[]>([]);
  const [status, setStatus] = useState(""); const [failure, setFailure] = useState(""); const [saving, setSaving] = useState(false);
  const dirtyRef = useRef(false); dirtyRef.current = signature(draft) !== baseline;
  const userRef = useRef(repositoryUserId); userRef.current = repositoryUserId;
  const [loadedOwner, setLoadedOwner] = useState<string | null>(null);

  useEffect(() => {
    let live = true; generation.current++; savingRef.current = false; setSaving(false); if (preparedRef.current) URL.revokeObjectURL(preparedRef.current.url); setPrepared(null); setLoading(true); setFailure(""); setStatus(""); setErrors({}); setPhotoErrors([]);
    // Clear everything from a previous account before loading for the current one.
    setLoadedOwner(null); setPrevious(null); setContext(null); setDraft(empty); setBaseline(signature(empty));
    if (!repositoryUserId) { setLoading(false); return; }
    const who = repositoryUserId;
    if (id) {
      reviewStore().get(who, id).then(a => {
        if (!live || userRef.current !== who) return; setPrevious(a); setContext(a?.context ?? null); setLoadedOwner(who);
        if (a) { const d: ReviewDraft = { category: a.category, description: a.description, location_text: a.location_text ?? "", persistence: a.persistence, location: a.location_scheme ?? null, photos: a.photos }; setDraft(d); setBaseline(signature(d)); }
      }).catch(() => live && setFailure("Não foi possível abrir a anotação guardada.")).finally(() => live && setLoading(false));
    } else { setContext(reviewCapture); setLoadedOwner(who); setLoading(false); }
    return () => { live = false; };
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [id, repositoryUserId]);

  const urls = useMemo(() => draft.photos.map(p => ({ id: p.id, url: URL.createObjectURL(p.blob) })), [draft.photos]);
  useEffect(() => () => urls.forEach(u => URL.revokeObjectURL(u.url)), [urls]);

  // Validated scheme for the annotated route, only from the active map when it is the same version.
  const [schemeData, setSchemeData] = useState<{ scheme: ReviewScheme; sha256: string; bytes: Uint8Array } | null>(null);
  useEffect(() => {
    setSchemeData(null);
    if (!pkg || !context || (context.source_sha256 && context.source_sha256.toLowerCase() !== (pkg.sourceSha256 ?? pkg.distribution?.sha256)?.toLowerCase()) || pkg.manifest.package_id !== context.package_id || pkg.manifest.package_version !== context.package_version) return;
    const entry = reviewSchemeEntry(pkg.review, context.route_id);
    const stored = entry ? pkg.review?.schemes[entry.path] : undefined;
    if (entry && stored && context.scheme?.scheme_sha256.toLowerCase() === entry.sha256.toLowerCase()) setSchemeData({ scheme: stored.scheme, sha256: entry.sha256.toLowerCase(), bytes: stored.bytes });
  }, [pkg, context]);
  const highlight = useMemo(() => {
    const ids = new Set<string>();
    if (!schemeData || !context) return ids;
    if (context.section) {
      const sectionId = context.section.id;
      const sec = schemeData.scheme.sections.find(s => s.id === sectionId);
      sec?.instruction_ids.forEach(iid => {
        const ins = schemeData.scheme.instructions.find(i => i.id === iid);
        if (ins?.segment_id) ids.add(ins.segment_id);
      });
    }
    context.instructions.forEach(i => { if (i.segment_id) ids.add(i.segment_id); });
    return ids;
  }, [schemeData, context]);

  useBlocker({
    shouldBlockFn: async () => savingRef.current || (dirtyRef.current ? !(await confirm("Sair sem salvar?", "As alterações desta anotação ainda não foram salvas neste aparelho.", "Sair sem salvar", "Continuar editando")) : false),
    enableBeforeUnload: () => dirtyRef.current || savingRef.current,
  });

  useEffect(() => { if (prepared) document.getElementById("review-file-ready")?.focus(); }, [prepared]);
  useEffect(() => {
    if (preparedRef.current) { URL.revokeObjectURL(preparedRef.current.url); setPrepared(null); }
  }, [draft, sender.name]);
  const canWrite = reviewAccess === "write" && (id ? true : reviewEnabled);
  
  if (!ready || loading || (repositoryUserId && loadedOwner !== repositoryUserId && !failure)) return <p role="status">Carregando…</p>;
  if (reviewAccess === "none" || !repositoryUserId) return <div className="space-y-4"><FlowTitle>Anotação indisponível</FlowTitle><p role="status">{HOMOLOGATION_MESSAGE}</p><Button asChild variant="outline"><Link to="/preferencias">Ir para Preferências</Link></Button></div>;
  if (failure && !context) return <div className="space-y-4"><FlowTitle>Anotação</FlowTitle><p role="alert" className="text-destructive">{failure}</p><Button asChild variant="outline"><Link to="/anotacoes">Minhas anotações</Link></Button></div>;
  if (!context) return <div className="space-y-4"><FlowTitle>Nenhum trecho selecionado</FlowTitle><p>{id ? "Esta anotação não está guardada para sua conta neste aparelho." : "Abra uma nova anotação pelo botão “Anotar este trecho” durante o percurso."}</p><Button asChild variant="outline"><Link to="/anotacoes">Minhas anotações</Link></Button></div>;

  const set = (patch: Partial<ReviewDraft>) => { if (saving) return; setDraft(d => ({ ...d, ...patch })); setStatus(""); };
  const addPhotos = (files: FileList | null) => {
    if (!files?.length) return; const list = Array.from(files);
    const { accepted, errors: errs } = acceptPhotos(draft.photos, list);
    setPhotoErrors(errs);
    set({ photos: [...draft.photos, ...accepted.flatMap(i => { const f = list[i]; return f ? [{ id: crypto.randomUUID(), name: f.name, type: f.type, size: f.size, blob: f as Blob }] : []; })] });
  };
  const save = async (send = false) => {
    if (savingRef.current) return;
    if (send && !displayName(sender.name)) { setFailure("Informe seu nome para identificar o envio."); document.getElementById("review-sender")?.focus(); return; }
    const errs = draftErrors(draft); setErrors(errs); setFailure("");
    if (Object.keys(errs).length) { document.getElementById(errs.category ? "review-category" : "review-description")?.focus(); return; }
    if (!canWrite) { setFailure("Criação e edição exigem conexão e acesso confirmado ao repositório."); return; }
    if (draft.location && locationErrors(draft.location).length) { setFailure("A marcação no esquema é inválida. Limpe a marcação ou marque novamente."); return; }
    const who = repositoryUserId; const savedDraft = draft; const epoch = generation.current;
    const current = () => userRef.current === who && generation.current === epoch;
    savingRef.current = true; setSaving(true);
    if (preparedRef.current) URL.revokeObjectURL(preparedRef.current.url); setPrepared(null);
    let committed = false;
    try {
      const a = buildAnnotation(savedDraft, { previous: previous ?? undefined, context, userId: who, id: crypto.randomUUID(), now: new Date() });
      // Keep the immutable scheme bytes with the annotation so a later map change cannot rewrite the marking.
      if (schemeData && (a.context.scheme?.scheme_sha256 ?? a.location_scheme?.scheme_sha256)?.toLowerCase() === schemeData.sha256) {
        await reviewStore().putScheme({ sha256: schemeData.sha256, scheme_id: schemeData.scheme.scheme_id, scheme_version: schemeData.scheme.scheme_version, route_id: schemeData.scheme.route_id, package_id: context.package_id, package_version: context.package_version, bytes: schemeData.bytes });
      }
      if (!current() || accessRef.current !== "write") throw new Error("Acesso alterado. Tente novamente.");
      await reviewStore().put(a);
      committed = true;
      if (!current()) return; // account changed or logged out during the commit
      setPrevious(a); setBaseline(signature(savedDraft)); dirtyRef.current = false; setStatus("Anotação salva neste aparelho.");
      if (send) {
        sender.remember();
        const file = await prepareReviewFile({ annotations: [a], pkg, senderName: sender.name, getSchemeBytes: sha => reviewStore().getScheme(sha) });
        if (!current() || !mayExport()) { URL.revokeObjectURL(file.url); return; }
        setPrepared(file); setStatus("Anotação salva. Arquivo pronto; nada enviado automaticamente.");
      } else if (!id) { setReviewCapture(null); savingRef.current = false; void navigate({ to: "/anotacoes/editar", search: { id: a.id }, replace: true }); }
    } catch (e) {
      if (!current()) return;
      if (committed) { setFailure(`Anotação salva, mas não foi possível preparar o arquivo. ${e instanceof Error ? e.message : "Tente novamente."}`); return; }
      setFailure(`Não foi possível salvar. ${e instanceof Error ? e.message : ""} O texto continua no formulário; a versão anterior guardada foi mantida.`.trim());
    } finally { if (current()) { savingRef.current = false; setSaving(false); } }
  };
  const remove = (pid: string, name: string) => { set({ photos: draft.photos.filter(p => p.id !== pid) }); setStatus(`Foto ${name} removida do formulário. Salve para confirmar.`); };
  const describedBy = (k: "category" | "description", hint?: string) => [hint, errors[k] ? `${k}-error` : ""].filter(Boolean).join(" ") || undefined;

  return <div className="space-y-4 review-editor">
    <ReviewContextLine context={context} enlargedText={prefs?.fontScale > 100} />
    {!canWrite && <p role="status" className="font-semibold">{reviewAccess === "read" ? "Sem conexão ou acesso não confirmado: você pode ver, mas não editar nesta etapa." : "Ative o modo anotado em Preferências para editar."}</p>}
    <form className="space-y-5" onSubmit={e => { e.preventDefault(); void save(false); }} noValidate>
      <fieldset className="space-y-2" disabled={!canWrite || saving}><legend id="review-category" tabIndex={-1} className="font-bold mb-2">Categoria (obrigatória)</legend>
        <div className="review-categories">{[...REVIEW_CATEGORIES, ...(previous?.category === "map_error" ? [LEGACY_CATEGORY] : [])].map(([value, label, hint]) => { const Icon = { poi_condition: MapPin, script: ListChecks, audio: Volume2, observation: MessageSquare, map_error: MapPin }[value]; return <label key={value} className="review-category"><input type="radio" name="category" checked={draft.category === value} aria-describedby={describedBy("category", `hint-${value}`)} onChange={() => set({ category: value })} /><span><Icon aria-hidden /><span className="block font-semibold text-sm">{label}</span><span id={`hint-${value}`} className="block text-sm">{hint}</span></span></label>; })}</div>
        {errors.category && <p id="category-error" className="text-destructive">{errors.category}</p>}
      </fieldset>
      <div className="space-y-2"><label htmlFor="review-description" className="font-bold block">Descrição da anotação (obrigatória)</label>
        <textarea id="review-description" className="w-full rounded-md border-2 p-3 min-h-32 bg-card" value={draft.description} disabled={!canWrite || saving} aria-invalid={!!errors.description} aria-describedby={describedBy("description")} onChange={e => set({ description: e.target.value })} />
        {errors.description && <p id="description-error" className="text-destructive">{errors.description}</p>}
      </div>
      <section className="space-y-2" aria-labelledby="review-where"><h2 id="review-where" className="font-bold">Onde fica</h2>
        {schemeData ? (
          <div className="space-y-3">
            <p id="review-location-hint" className="text-sm">Marque no esquema (opcional) e descreva abaixo. A célula selecionada é uma área; não é GPS.</p>
            <SchemeMarker scheme={schemeData.scheme} schemeSha256={schemeData.sha256} highlightSegmentIds={highlight} value={draft.location} disabled={!canWrite || saving} description={draft.location_text.trim()} onChange={loc => set({ location: loc })} />
          </div>
        ) : (
          <p id="review-location-hint" className="text-sm">
            {draft.location
              ? `Marcação guardada: célula ${draft.location.cell} (${draft.location.uncertainty.kind === "cell_area" ? "área da célula" : "ponto aproximado"}), esquema ${draft.location.scheme_id} ${draft.location.scheme_version}. O mapa ativo mudou; a marcação original foi preservada.`
              : pkg?.reviewError ?? "Este mapa ainda não inclui o esquema para marcação. Descreva a localização abaixo."}
          </p>
        )}
        {draft.location && !schemeData && <Button type="button" variant="outline" disabled={!canWrite || saving} onClick={() => set({ location: null })}>Limpar marcação</Button>}
        <label htmlFor="review-location" className="font-semibold block">Descrição da localização (opcional)</label>
        <p id="review-location-example" className="text-sm">Ex.: ao lado do bueiro</p>
        <input id="review-location" className="w-full rounded-md border-2 p-3 min-h-12 bg-card" value={draft.location_text} disabled={!canWrite || saving} aria-describedby="review-location-hint review-location-example" onChange={e => set({ location_text: e.target.value })} />
      </section>
      <fieldset className="space-y-2" disabled={!canWrite || saving}><legend className="font-bold mb-2">A situação é</legend>
        {REVIEW_PERSISTENCE.map(([value, label]) => <label key={value} className="tap flex items-center gap-3"><input type="radio" name="persistence" checked={draft.persistence === value} onChange={() => set({ persistence: value })} />{label}</label>)}
      </fieldset>
      <fieldset className="space-y-3" disabled={!canWrite || saving}><legend className="font-bold mb-2">Fotos (opcional)</legend>
        <p id="photo-limits" className="text-sm">Até {PHOTO_LIMITS.maxFiles} fotos, {PHOTO_LIMITS.maxFileBytes / 1048576} MB cada, {PHOTO_LIMITS.maxTotalBytes / 1048576} MB no total. Ficam só neste aparelho.</p>
        <div className="control-grid">
          <label className="photo-pick tap inline-flex items-center gap-2 rounded-md border-2 px-4 font-semibold cursor-pointer"><Camera aria-hidden />Tirar foto<input type="file" accept="image/*" capture="environment" className="sr-only" aria-describedby="photo-limits" onChange={e => { addPhotos(e.target.files); e.target.value = ""; }} /></label>
          <label className="photo-pick tap inline-flex items-center gap-2 rounded-md border-2 px-4 font-semibold cursor-pointer"><Images aria-hidden />Escolher fotos<input type="file" accept="image/*" multiple className="sr-only" aria-describedby="photo-limits" onChange={e => { addPhotos(e.target.files); e.target.value = ""; }} /></label>
        </div>
        {photoErrors.length > 0 && <ul role="alert" className="text-destructive list-disc pl-6">{photoErrors.map(e => <li key={e}>{e}</li>)}</ul>}
        <ul className="grid gap-3" style={{ gridTemplateColumns: "repeat(auto-fit, minmax(9rem, 1fr))" }}>{draft.photos.map((p, n) => { const url = urls.find(u => u.id === p.id)?.url; return <li key={p.id} className="space-y-2">{url && <img src={url} alt={`Foto ${n + 1}: ${p.name}`} className="w-full aspect-square object-cover rounded-md border-2" />}<Button type="button" variant="outline" className="w-full" disabled={!canWrite || saving} onClick={() => remove(p.id, p.name)}><Trash2 aria-hidden />Remover<span className="sr-only"> foto {n + 1}</span></Button></li>; })}</ul>
      </fieldset>
      <SenderField name={sender.name} setName={sender.setName} disabled={saving || !canWrite} />
      {failure && <p role="alert" className="text-destructive">{failure}</p>}
      {status && <p role="status" className="font-semibold">{status}</p>}
      <div className="control-grid"><Button type="submit" variant="outline" disabled={!canWrite || saving}><Save aria-hidden />{saving ? "Salvando…" : "Salvar para depois"}</Button><Button type="button" disabled={!canWrite || saving} onClick={() => void save(true)}><Send aria-hidden />Enviar agora</Button></div>
    </form>
    {prepared && <ReviewSendPanel prepared={prepared} message={setStatus} cancel={() => { URL.revokeObjectURL(prepared.url); setPrepared(null); setStatus("Arquivo fechado. A anotação continua salva; nada foi enviado."); }} />}
  </div>;
}

