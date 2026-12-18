import { useEffect, useState, type ReactNode } from "react";
import { ArrowLeft, ArrowRight, Check, Square, RotateCcw } from "lucide-react";
import { Button } from "../ui/button";
import { useScreenTop } from "@/lib/screen-top";
import { screens, screenKey, reviewIssues, selectedTake, type LocalScreen, type OrientedSegment, type SegmentEvidence, type TraversalDraft } from "@/lib/tactile/traversal-model";
import { TraversalController } from "@/lib/tactile/traversal-controller";
type Props = {
  controller: TraversalController;
  /** Stable slots: filming stays mounted across segment passages. Parent owns Capture cleanup. */
  camera: ReactNode;
  filmTools?: ReactNode;
  renderMap: (segment: OrientedSegment) => ReactNode;
  renderEvidence: (screen: LocalScreen, value: SegmentEvidence, save: (value: SegmentEvidence) => Promise<void>) => ReactNode;
  startTake: () => Promise<void>;
  confirmVideo: (mediaId: string) => Promise<void>;
  renderVideo: (mediaId: string) => ReactNode;
  onReady: (draft: TraversalDraft) => void;
  beforeReady?: () => Promise<void>;
  beforeNavigate?: (target: LocalScreen) => Promise<void>;
};
const titles = { locate: "Localizar", film: "Filmar", start: "Início", end: "Fim", conditions: "Condições", review: "Revisar" };
/** Shared traversal surface; parent supplies actual capture, evidence and explicit version adapter. */
export function PreparedTraversal(props: Props) {
  const [, refresh] = useState(0);
  const [message, setMessage] = useState("");
  const c = props.controller, draft = c.draft, screen = draft.screen;
  const take = draft.takes.at(-1);
  const index = "segment" in screen ? screen.segment : take?.position ?? 0;
  const segment = draft.plan.segments[index];
  const flow = screens(draft.plan), at = flow.findIndex(s => screenKey(s) === screenKey(screen));
  useScreenTop(`${draft.id}:${screenKey(screen)}`);
  useEffect(() => c.subscribe(() => refresh(n => n + 1)), [c]);
  async function run(action: () => Promise<void>) {
    setMessage("");
    try { await action(); } catch (error) { setMessage(error instanceof Error ? error.message : String(error)); }
    refresh(n => n + 1);
  }
  async function navigate(target: LocalScreen) { await props.beforeNavigate?.(target); await c.navigate(target); }
  if (!segment) return <p role="alert">Segmento indisponível.</p>;
  const pending = (take?.state !== "interrupted" && take?.pending) || c.saveFailed;
  return <section className="mx-auto max-w-3xl space-y-4 p-4">
    <h1 className="text-2xl font-bold">{titles[screen.kind]}</h1>
    <p>{segment.label} · {segment.direction} · {index + 1}/{draft.plan.segments.length}</p>
    <nav aria-label="Etapas do percurso" className="flex flex-wrap gap-2">
      {flow.map((s, i) => <Button key={screenKey(s)} variant={i === at ? "chosen" : "choice"} size="tap" aria-current={i === at ? "step" : undefined} onClick={() => void run(() => navigate(s))}>{titles[s.kind]}{"segment" in s ? ` ${s.segment + 1}` : ""}</Button>)}
    </nav>
    {screen.kind === "film" && props.filmTools}
    {(screen.kind === "locate" || screen.kind === "film") && props.renderMap(segment)}
    <div hidden={screen.kind !== "film"}>{props.camera}</div>
    {screen.kind === "locate" && <Button variant="field" size="xl" className="w-full" onClick={() => void run(async () => { await c.confirmLocation(); const next = flow[1]; if (next) await c.navigate(next); })}><Check />Localizei o início</Button>}
    {screen.kind === "film" && <div className="space-y-3">
      {take?.state === "recording" ? <>
        <Button variant="field" size="xl" className="w-full" disabled={c.busy || !!pending} onClick={() => void run(() => c.pass())}>{index === draft.plan.segments.length - 1 ? <Square /> : <ArrowRight />}{index === draft.plan.segments.length - 1 ? "Encerrar percurso" : "Próximo segmento"}</Button>
        <Button variant="outline" size="xl" onClick={() => void run(() => c.stop())}><Square />Parar filmagem</Button>
      </> : <Button variant="field" size="xl" disabled={c.busy || !!pending} onClick={() => void run(async () => { await props.startTake(); await c.begin(); })}><RotateCcw />{take ? "Gravar novamente" : "Gravar"}</Button>}
      {take && take.state !== "recording" && props.renderVideo(take.media_id)}
      {take?.state === "stopped" && <Button variant={take.accepted ? "success" : "field"} size="xl" disabled={c.busy || !!pending || take.accepted} onClick={() => void run(async () => { await props.confirmVideo(take.media_id); await c.accept(take.id); })}><Check />{take.accepted ? "Vídeo aceito" : "Aceitar vídeo"}</Button>}
      {take?.state === "interrupted" && <p role="status">Tomada interrompida preservada. Grave uma nova tomada completa.</p>}
    </div>}
    {"segment" in screen && props.renderEvidence(screen, c.evidence(segment.id), value => c.saveEvidence(segment.id, value))}
    {screen.kind === "review" && <>
      <p>{draft.plan.captureMode === "express" ? "Vistoria expressa" : "Vistoria completa"} · {draft.plan.segments.length} segmento(s)</p>
      {selectedTake(draft) && props.renderVideo(selectedTake(draft)?.media_id ?? "")}
      {reviewIssues(draft).map(issue => <p key={issue} role="status">{issue}</p>)}
      <Button variant="field" size="xl" onClick={() => void run(async () => { await props.beforeReady?.(); await c.ready(); props.onReady(c.draft); })}><Check />Salvar vistoria</Button>
    </>}
    {(message || c.error) && <p role="alert">{message || c.error}</p>}
    {pending && <Button variant="outline" size="xl" onClick={() => void run(() => c.retry())}><RotateCcw />Tentar salvar novamente</Button>}
    <footer className="flex justify-between gap-3">
      {flow[at - 1] && <Button variant="outline" size="xl" onClick={() => { const previous = flow[at - 1]; if (previous) void run(() => navigate(previous)); }}><ArrowLeft />Voltar</Button>}
      {screen.kind !== "locate" && flow[at + 1] && <Button variant="field" size="xl" onClick={() => { const next = flow[at + 1]; if (next) void run(() => navigate(next)); }}><ArrowRight />{screen.kind === "end" ? "Informar condições" : "Continuar"}</Button>}
    </footer>
  </section>;
}
