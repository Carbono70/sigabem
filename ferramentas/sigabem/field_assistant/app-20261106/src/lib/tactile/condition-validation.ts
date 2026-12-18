export const CONDITION_FIELDS = {
  wetness: "Umidade", condition: "Conservação", cleanliness: "Limpeza",
  interruptions: "Continuidade", alert_colour: "Cor dos blocos de alerta",
  directional_colour: "Cor dos blocos direcionais", joints: "Juntas",
  tile_size_source: "Origem da dimensão",
} as const;
const allowed: Partial<Record<keyof typeof CONDITION_FIELDS, readonly string[]>> = {
  wetness: ["dry", "damp", "wet", "mixed", "unknown"],
  condition: ["good", "regular", "bad", "blocked", "unknown"],
  cleanliness: ["clean", "partly_dirty", "very_dirty", "unknown"],
  interruptions: ["yes", "no", "unknown"], joints: ["good", "irregular", "damaged", "unknown"],
  tile_size_source: ["mission", "measured", "reported", "unknown"],
};
export type ConditionIssue = { key: string; label: string; message: string };
export function conditionIssues(answers: Record<string, string>): ConditionIssue[] {
  const issues: ConditionIssue[] = [];
  for (const [key, label] of Object.entries(CONDITION_FIELDS)) {
    const value = answers[key];
    const options = allowed[key as keyof typeof CONDITION_FIELDS];
    if (!value?.trim()) issues.push({ key, label, message: `Responda ${label.toLowerCase()} ou escolha Não sei informar.` });
    else if (options ? !options.includes(value) : value.length > 80)
      issues.push({ key, label, message: `Confira ${label.toLowerCase()}.` });
  }
  const source = answers["tile_size_source"];
  if (["mission", "measured", "reported"].includes(source ?? "")) {
    const text = answers["tile_size_cm"]?.trim().replace(",", ".") ?? "";
    if (!/^\d+(?:\.\d+)?$/.test(text) || Number(text) < 5 || Number(text) > 100)
      issues.push({ key: "tile_size_cm", label: "Dimensão no avanço", message: "Informe uma dimensão de 5 a 100 cm, com decimal válido." });
  }
  return issues;
}
