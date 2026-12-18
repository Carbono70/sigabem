import type { Work } from "./db";

export function creationTime(value: unknown): number | null {
  if (typeof value !== "string" || !value.trim()) return null;
  const time = Date.parse(value);
  return Number.isFinite(time) ? time : null;
}
export function executionDate(value: unknown) {
  const time = creationTime(value);
  if (time === null) return "Data de criação não disponível";
  const date = new Date(time), pad = (n: number) => String(n).padStart(2, "0");
  return `${pad(date.getDate())}/${pad(date.getMonth() + 1)}/${date.getFullYear()} ${pad(date.getHours())}:${pad(date.getMinutes())}:${pad(date.getSeconds())}`;
}
export function newestExecutions(items: Work[]) {
  return [...items].sort((a, b) => (creationTime(b.execution.captured_at) ?? -Infinity) - (creationTime(a.execution.captured_at) ?? -Infinity));
}
export function executionState(state: Work["state"]) {
  return state === "draft" ? "Rascunho" : state === "prepared" ? "ZIP preparado" : "Finalizada";
}
