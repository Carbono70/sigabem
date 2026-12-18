/** Local preparation only. Never serialize this model into an exchange payload. */
import { conditionIssues } from "./condition-validation";
export type CaptureMode = "full" | "express";
export type TraversalMode = "single" | "sequence";
export type OrientedSegment = { id: string; revision: string | number; label: string; direction: "A-B" | "B-A" };
export type TraversalPlan = { version: 1; captureMode: CaptureMode; traversalMode: TraversalMode; segments: OrientedSegment[] };
export type LocalScreen = { kind: "locate" | "film" | "review" } | { kind: "start" | "end" | "conditions"; segment: number };
export type Passage = { id: string; position: number; media_id: string; media_t_ms: number; observed_at: string; kind: "begin" | "next" | "finish" };
export type LocalTake = { id: string; media_id: string; state: "recording" | "stopped" | "interrupted"; position: number; events: Passage[]; pending?: Passage | undefined; accepted: boolean };
export type SegmentEvidence = { startContext?: string; startAlert?: string; startBlock?: "alert" | "directional"; endContext?: string; endAlert?: string; endBlock?: "alert" | "directional"; answers: Record<string, string>; note?: string; occurrences?: import("./contract").Execution["occurrences"]; photoIds?: string[]; dimensionText?: string | undefined };
export type TraversalDraft = {
  id: string; execution_id: string; version: 1; revision: number; plan: TraversalPlan;
  located: boolean; screen: LocalScreen; takes: LocalTake[]; selectedTake?: string | undefined;
  evidence: Record<string, SegmentEvidence>; state: "draft" | "ready";
  sensors?: import("./sensors").Sensors;
};
export function validatePlan(plan: TraversalPlan) {
  if (plan.version !== 1 || !["full", "express"].includes(plan.captureMode) || !["single", "sequence"].includes(plan.traversalMode)) throw Error("Plano local incompatível");
  const count = plan.segments.length;
  if (plan.traversalMode === "single" ? count !== 1 : count < 2 || count > 100) throw Error("Sequência exige 2 a 100 segmentos");
  if (new Set(plan.segments.map(s => s.id)).size !== count || plan.segments.some(s => !s.id.trim() || !["A-B", "B-A"].includes(s.direction))) throw Error("Segmentos únicos e orientados são obrigatórios");
}
export function screens(plan: TraversalPlan): LocalScreen[] {
  if (plan.captureMode === "express") return [{ kind: "locate" }, { kind: "film" }, { kind: "review" }];
  if (plan.traversalMode === "single") return [{ kind: "locate" }, { kind: "start", segment: 0 }, { kind: "film" }, { kind: "end", segment: 0 }, { kind: "conditions", segment: 0 }, { kind: "review" }];
  return [{ kind: "locate" }, { kind: "film" }, ...plan.segments.flatMap((_, segment): LocalScreen[] => [{ kind: "start", segment }, { kind: "end", segment }, { kind: "conditions", segment }]), { kind: "review" }];
}
export function screenKey(screen: LocalScreen) { return `${screen.kind}:${"segment" in screen ? screen.segment : ""}`; }
export function selectedTake(draft: TraversalDraft) { return draft.takes.find(t => t.id === draft.selectedTake); }
export function videoIssue(draft: TraversalDraft) {
  if (draft.takes.some(t => t.pending && t.state !== "interrupted")) return "Passagem não salva; tente novamente antes de continuar.";
  if (draft.takes.some(t => t.state === "recording")) return "Encerre a gravação antes de continuar.";
  const take = selectedTake(draft);
  if (!take || take.state !== "stopped" || !take.accepted || take.events.at(-1)?.kind !== "finish") return "Grave o percurso completo e aceite o vídeo; tomadas interrompidas não continuam após reabrir.";
  return null;
}
export function segmentIssues(draft: TraversalDraft, index: number, kind: "start" | "end" | "conditions") {
  const segment = draft.plan.segments[index];
  if (!segment) return ["Segmento ausente"];
  const evidence = draft.evidence[segment.id];
  if (kind === "conditions") return conditionIssues({ ...evidence?.answers, ...(evidence?.dimensionText !== undefined ? { tile_size_cm: evidence.dimensionText } : {}) }).map(i => i.message);
  const block = kind === "start" ? evidence?.startBlock : evidence?.endBlock;
  const context = kind === "start" ? evidence?.startContext : evidence?.endContext;
  const alert = kind === "start" ? evidence?.startAlert : evidence?.endAlert;
  return [...(!block ? ["Escolha Alerta ou Direcional."] : []), ...(!context ? ["Aceite a foto do caminho."] : []), ...(block === "alert" && !alert ? ["Aceite a foto dos blocos de alerta."] : [])];
}
export function reviewIssues(draft: TraversalDraft) {
  const issues = draft.located ? [] : ["Confirme a localização explicitamente."];
  const video = videoIssue(draft); if (video) issues.push(video);
  if (draft.plan.captureMode === "full") draft.plan.segments.forEach((s, i) => {
    for (const kind of ["start", "end", "conditions"] as const) issues.push(...segmentIssues(draft, i, kind).map(issue => `${s.label}: ${issue}`));
  });
  return issues;
}
export function navigationIssues(draft: TraversalDraft, target: LocalScreen) {
  const list = screens(draft.plan), current = list.findIndex(s => screenKey(s) === screenKey(draft.screen)), next = list.findIndex(s => screenKey(s) === screenKey(target));
  if (next < 0) return ["Etapa incompatível"];
  if (draft.takes.some(t => t.state === "recording" || (t.pending && t.state !== "interrupted"))) return ["Encerre a tomada e salve as passagens antes de mudar de etapa."];
  if (next <= current) return [];
  if (target.kind === "review") return reviewIssues(draft);
  const issues: string[] = [];
  for (const screen of list.slice(0, next)) {
    if (screen.kind === "locate" && !draft.located) issues.push("Confirme a localização explicitamente.");
    if (screen.kind === "film") { const issue = videoIssue(draft); if (issue) issues.push(issue); }
    if ("segment" in screen) issues.push(...segmentIssues(draft, screen.segment, screen.kind));
  }
  return issues;
}
export function intervals(take: LocalTake) {
  return take.events.slice(0, -1).flatMap((event, i) => {
    const end = take.events[i + 1];
    return end ? [{ position: i, media_id: take.media_id, start_ms: event.media_t_ms, end_ms: end.media_t_ms }] : [];
  });
}
