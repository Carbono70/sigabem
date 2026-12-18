import type { Mission, Observation, PhotoRecord, PhotoTarget } from "./contract";
import { angDiff, DIRECTION_TOLERANCE_DEG } from "./geo";

/** Observações vigentes: as que não foram substituídas por outra (supersedes_id). */
export function currentObservations(obs: Observation[]): Observation[] {
  const superseded = new Set(obs.map((o) => o.supersedes_id).filter(Boolean) as string[]);
  return obs.filter((o) => !superseded.has(o.id));
}

export function validationProgress(m: Mission, obs: Observation[]) {
  const cur = currentObservations(obs.filter((o) => o.mission_id === m.id));
  const recorded = new Set(cur.map((o) => o.segment_id));
  const verified = new Set(cur.filter(isFullyVerified).map((o) => o.segment_id));
  const total = m.segments.length;
  return {
    recorded: m.segments.filter((s) => recorded.has(s.id)).length,
    verified: m.segments.filter((s) => verified.has(s.id)).length,
    total,
  };
}

/**
 * Totalmente verificado (alinhado à revisão do mapa): caminho existe, traçado correto,
 * percorrido por inteiro, piso tátil e acessibilidade com respostas conclusivas.
 * Ausência confirmada, parciais, "adjust" e "unknown" continuam coletados, mas não validados.
 */
export function isFullyVerified(o: Observation): boolean {
  const a = o.answers;
  if (a.exists !== "yes" || a.alignment !== "yes" || a.coverage !== "full") return false;
  if (a.tactile !== "full" && a.tactile !== "no") return false;
  if (a.accessibility !== "clear" && a.accessibility !== "barriers") return false;
  if (a.tactile === "full" && !(a.tactile_condition === "good" || a.tactile_condition === "damaged" || a.tactile_condition === "blocked")) return false;
  return true;
}

export type DirStatus = "covered" | "review" | "missing";

export function directionStatus(
  target: PhotoTarget,
  dir: number,
  photos: PhotoRecord[],
  reviews: Map<string, "accepted" | "rejected">,
): DirStatus {
  const cands = photos.filter((p) => p.target_id === target.id && p.requested_direction === dir && reviews.get(p.id) !== "rejected");
  if (cands.some((p) => reviews.get(p.id) === "accepted")) return "covered";
  // Os rumos pedidos são azimutes verdadeiros do mapa: só comparamos automaticamente com norte verdadeiro.
  if (cands.some((p) => p.north_reference === "true" && p.direction_deg !== null && angDiff(p.direction_deg, dir) <= DIRECTION_TOLERANCE_DEG)) return "covered";
  if (cands.length) return "review";
  return "missing";
}

export function photoProgress(m: Mission, photos: PhotoRecord[], reviews: Map<string, "accepted" | "rejected">) {
  let done = 0, review = 0, total = 0;
  const mp = photos.filter((p) => p.mission_id === m.id);
  for (const t of m.photo_targets) {
    for (const d of t.directions) {
      total++;
      const s = directionStatus(t, d, mp, reviews);
      if (s === "covered") done++;
      else if (s === "review") review++;
    }
  }
  return { done, review, total };
}
