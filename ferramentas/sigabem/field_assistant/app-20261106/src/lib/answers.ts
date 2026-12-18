import type { Answers } from "./contract";

export type QuestionKey = "exists" | "alignment" | "tactile" | "tactile_condition" | "accessibility" | "coverage";

export const QUESTIONS: { key: QuestionKey; label: string; options: { value: string; label: string }[] }[] = [
  {
    key: "exists",
    label: "O caminho existe no local?",
    options: [
      { value: "yes", label: "Sim" },
      { value: "partial", label: "Parcialmente" },
      { value: "no", label: "Não" },
      { value: "unknown", label: "Não sei" },
    ],
  },
  {
    key: "alignment",
    label: "O traçado no mapa está alinhado com o real?",
    options: [
      { value: "yes", label: "Sim" },
      { value: "adjust", label: "Precisa ajuste" },
      { value: "unknown", label: "Não sei" },
    ],
  },
  {
    key: "tactile",
    label: "Há piso tátil?",
    options: [
      { value: "full", label: "Em todo o trecho" },
      { value: "partial", label: "Em parte" },
      { value: "no", label: "Não" },
      { value: "unknown", label: "Não sei" },
    ],
  },
  {
    key: "tactile_condition",
    label: "Condição do piso tátil",
    options: [
      { value: "good", label: "Bom" },
      { value: "damaged", label: "Danificado" },
      { value: "blocked", label: "Obstruído" },
      { value: "unknown", label: "Não sei" },
    ],
  },
  {
    key: "accessibility",
    label: "Acessibilidade do percurso",
    options: [
      { value: "clear", label: "Livre" },
      { value: "barriers", label: "Com barreiras" },
      { value: "unknown", label: "Não sei" },
    ],
  },
  {
    key: "coverage",
    label: "Quanto do segmento você percorreu?",
    options: [
      { value: "full", label: "Todo" },
      { value: "partial", label: "Parte" },
      { value: "unknown", label: "Não sei" },
    ],
  },
];

export const BARRIER_OPTIONS = [
  { value: "steps", label: "Degraus" },
  { value: "steep_slope", label: "Rampa íngreme" },
  { value: "obstacle", label: "Obstáculo" },
  { value: "uneven_surface", label: "Piso irregular" },
  { value: "narrow", label: "Passagem estreita" },
  { value: "no_curb_ramp", label: "Sem rebaixo de guia" },
  { value: "other", label: "Outra" },
];

/** Perguntas visíveis dadas as respostas atuais (regras condicionais do contrato). */
export function visibleQuestions(a: Answers): QuestionKey[] {
  if (a.exists === "no" || a.exists === "unknown") return ["exists", "coverage"];
  const keys: QuestionKey[] = ["exists", "alignment", "tactile"];
  if (!(a.tactile === "no" || a.tactile === "unknown")) keys.push("tactile_condition");
  keys.push("accessibility", "coverage");
  return keys;
}

/** Remove respostas suprimidas. Nunca preenche nada implicitamente. */
export function normalizeAnswers(a: Answers): Answers {
  const vis = new Set<string>(visibleQuestions(a));
  const out: Answers = {};
  for (const k of Object.keys(a) as (keyof Answers)[]) {
    if (k === "barriers") continue;
    if (vis.has(k) && a[k] !== undefined) (out as Record<string, unknown>)[k] = a[k];
  }
  if (vis.has("accessibility") && a.accessibility === "barriers" && a.barriers && a.barriers.length)
    out.barriers = [...a.barriers];
  return out;
}

export function missingAnswers(a: Answers): QuestionKey[] {
  return visibleQuestions(a).filter((k) => a[k] === undefined);
}

export function isComplete(a: Answers): boolean {
  return missingAnswers(a).length === 0;
}
