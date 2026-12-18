// Sender is a declared display name, never an email-derived identity or proof of authorship.
export const SENDER_MAX_LENGTH = 80;
export function displayName(value: unknown): string {
  return typeof value === "string" ? value.normalize("NFC").replace(/[\p{Cc}\p{Cf}]/gu, "").trim().slice(0, SENDER_MAX_LENGTH) : "";
}
export function metadataDisplayName(metadata: unknown): string {
  if (!metadata || typeof metadata !== "object") return "";
  const m = metadata as Record<string, unknown>;
  return displayName(m["display_name"]) || displayName(m["full_name"]) || displayName(m["name"]);
}
export function safeSenderName(value: string): string {
  const cleaned = displayName(value).normalize("NFKC").replace(/[<>:"/\\|?*\p{Cc}\p{Cf}]/gu, "-").replace(/\s+/gu, "-").replace(/^[. -]+|[. -]+$/g, "").slice(0, 60);
  return cleaned ? (/^(con|prn|aux|nul|com[1-9]|lpt[1-9])(?:\.|$)/i.test(cleaned) ? `nome-${cleaned}` : cleaned) : "nome";
}
export function reviewFileName(name: string, now: Date, id: string): string {
  const iso = now.toISOString();
  const stamp = `${iso.slice(0, 10).replaceAll("-", "")}-${iso.slice(11, 19).replaceAll(":", "")}Z`;
  const short = id.replace(/[^a-zA-Z0-9]/g, "").slice(0, 8) || "revisao";
  return `sigabem-anotacoes-${safeSenderName(name)}-${stamp}-${short}.zip`;
}
export function loadSender(owner: string): string {
  try { return displayName(localStorage.getItem(`sigabem.review.sender.${owner}`)); } catch { return ""; }
}
export function saveSender(owner: string, name: string): boolean {
  if (!owner) return false;
  try { localStorage.setItem(`sigabem.review.sender.${owner}`, displayName(name)); return true; } catch { return false; /* Optional preference; never block draft saving. */ }
}
