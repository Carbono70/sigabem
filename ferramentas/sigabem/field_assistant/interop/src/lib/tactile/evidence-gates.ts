import type { Execution, Mission } from "./contract";
import type { MediaItem, Work } from "./db";
import { walkingAlert } from "./presentation";

export type EvidenceChoices = { version: 1; selected: Record<string, string | null> };
export function roleKey(point: "A" | "B", purpose: "context" | "alert") {
  return `${point}:${purpose}`;
}
export function chosenPhoto(work: Work, media: MediaItem[], point: "A" | "B", purpose: "context" | "alert") {
  const items = media.filter(v => v.record.endpoint === point && v.record.purpose === purpose && v.state === "saved" && !v.excluded_reason);
  const key = roleKey(point, purpose);
  if (work.evidence_choices && key in work.evidence_choices.selected)
    return items.find(v => v.id === work.evidence_choices?.selected[key]);
  return items.at(-1);
}
export function endpointProblem(work: Work, mission: Mission, media: MediaItem[], point: "A" | "B") {
  if (!work.evidence_choices || work.state !== "draft") return null;
  const value = walkingAlert(mission, work.execution, point);
  if (value !== "present" && value !== "absent") return "Responda se há blocos de alerta neste extremo.";
  if (value === "present" && chosenPhoto(work, media, point, "alert")?.record.legibility !== "confirmed")
    return "Fotografe e aceite os blocos de alerta, ou anexe uma foto original.";
  if (chosenPhoto(work, media, point, "context")?.record.legibility !== "confirmed")
    return "Fotografe e aceite a foto do caminho, ou anexe uma foto original.";
  return null;
}
export function videoProblem(work: Work, media: MediaItem[]) {
  if (!work.evidence_choices || work.state !== "draft") return null;
  if (media.some(v => v.state !== "saved" && !v.excluded_reason))
    return "Evidência não encerrada; recupere ou exclua com motivo antes de continuar.";
  const id = work.evidence_choices.selected["video"];
  if (!media.some(v => v.id === id && v.state === "saved" && v.record.kind === "video" && v.record.legibility === "confirmed"))
    return "Reproduza o vídeo e aceite um clipe para continuar.";
  return null;
}
export function navigationProblem(work: Work, mission: Mission, media: MediaItem[], target: number) {
  const start = work.execution.direction === "B-A" ? "B" : "A";
  const end = start === "A" ? "B" : "A";
  if (target > 1) {
    const problem = endpointProblem(work, mission, media, start);
    if (problem) return { stage: 1, problem };
  }
  if (target > 2) {
    const problem = videoProblem(work, media);
    if (problem) return { stage: 2, problem };
  }
  if (target > 3) {
    const problem = endpointProblem(work, mission, media, end);
    if (problem) return { stage: 3, problem };
  }
  return null;
}
