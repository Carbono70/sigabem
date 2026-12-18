export const COLOURS = ["vermelho", "amarelo", "azul", "laranja", "verde", "lilás", "rosa/pink", "marrom", "preto", "cinza escuro", "branco", "bege"] as const;
export function colourMode(value: string) {
  return value === "misturados" ? "mixed" : COLOURS.some(c=>c===value) ? "palette" : value === "" || value === "unknown" ? "unknown" : "custom";
}
export function customColour(value: string) { return value.slice(0,80); }
export function colourLabel(value: string | undefined) {
  return !value?.trim() ? "Sem resposta" : value === "unknown" ? "Não sei informar" : value === "misturados" ? "Misturados" : value;
}
