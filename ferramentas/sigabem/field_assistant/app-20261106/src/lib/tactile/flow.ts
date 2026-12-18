import type { Work } from "./db";
import type { Execution } from "./contract";

export const FLOW = ["Localizar", "Início", "Filmar", "Fim", "Condições", "Revisar"] as const;
/** Local provenance only; never part of results.json. */
export function completeStage(w: Work, stage: number): Work {
  if (w.state !== "draft" || !w.complete_flow) return w;
  return { ...w, complete_flow: { version: 1, completed: [...new Set([...w.complete_flow.completed, stage])] } };
}
/** Presentation only: do not migrate or rewrite frozen exchange snapshots. */
export function compactWork(w: Work): Work {
  if (w.presentation_version === 2) return w;
  const stage = [0, 4, 1, 2, 3, 5][w.stage] ?? 0;
  return { ...w, stage, presentation_version: 2 };
}
export const CATEGORIES = {
  manhole: "Bueiro",
  drain: "Ralo",
  utility_cover: "Caixa / tampa",
  missing_tile: "Piso faltante",
  incorrect_tile: "Bloco incorreto",
  obstruction: "Obstrução",
  joint: "Junta",
  damage: "Dano",
  dirt: "Sujeira",
  other: "Outro",
} as const;
export const CONDITION_OPTIONS = [
  ["good", "Boa"], ["regular", "Regular"], ["bad", "Ruim"],
  ["blocked", "Obstruído"], ["unknown", "Não informado"],
] as const;
export function normalizeNominalDimension(text: string): string | null {
  const value = text.trim().replace(",", ".");
  if (!/^(?:\d+)(?:\.\d+)?$/.test(value) || Number(value) < 5 || Number(value) > 100)
    return null;
  return String(Number(value));
}
export function nominalAnswers(answers: Execution["answers"], source: string, value: string) {
  const next: Record<string, string> = { ...answers, tile_size_source: source };
  delete next["tile_size_cm"];
  if (
    source !== "unknown" &&
    /^(?:\d+)(?:\.\d+)?$/.test(value) &&
    Number(value) >= 5 &&
    Number(value) <= 100
  )
    next["tile_size_cm"] = value;
  return next;
}
export function markedOccurrence(
  media_id: string,
  seconds: number,
): Execution["occurrences"][number] {
  return {
    description: "Ocorrência marcada durante a filmagem",
    media_id,
    seconds: Math.max(0, seconds),
  };
}
export function withoutExcludedClips(
  e: Execution,
  excluded: { id: string; excluded_reason?: string }[],
): Execution {
  return {
    ...e,
    media: e.media.filter((v) => !excluded.some((x) => x.id === v.id)),
    occurrences: e.occurrences.map((o) => {
      const item = excluded.find((v) => v.id === o.media_id);
      if (!item) return o;
      const { media_id, seconds, ...rest } = o;
      return {
        ...rest,
        description: `${o.description}\nClipe excluído da remessa: ${media_id}; instante ${seconds === undefined ? "desconhecido" : `${seconds} s`}; motivo: ${item.excluded_reason ?? "não informado"}.`,
      };
    }),
  };
}
export function knownPace(
  sample: { speed_m_s?: number; accuracy_m?: number; timestamp: string } | null,
  now = Date.now(),
) {
  return (
    !!sample &&
    Number.isFinite(sample.speed_m_s) &&
    Number.isFinite(sample.accuracy_m) &&
    (sample.accuracy_m ?? Infinity) <= 10 &&
    now - Date.parse(sample.timestamp) >= 0 &&
    now - Date.parse(sample.timestamp) <= 15000
  );
}

