import * as db from "./db";
import { hashBlob } from "./contract";
export type MediaDiagnostic = {
  id: string; label: string; status: "verified" | "missing_hash" | "divergent" | "inconsistent" | "unavailable";
  detail: string; expectedHash?: string; actualHash?: string; expectedBytes?: number; actualBytes?: number;
  expectedChunks?: number; actualChunks?: number;
};
export async function inspectMedia(id: string, label: string, signal?: AbortSignal): Promise<MediaDiagnostic> {
  const m = await db.get<db.MediaItem>("media", id);
  if (!m) return { id, label, status: "unavailable", detail: "Registro da mídia ausente; não há integridade comprovada." };
  const parts = (await db.mediaChunks(id)).sort((a,b) => a.seq-b.seq);
  const actualBytes = parts.reduce((n,c) => n+c.blob.size,0);
  const base = { id, label, ...(m.hash ? { expectedHash: m.hash } : {}), expectedBytes: m.bytes, actualBytes, expectedChunks: m.chunks, actualChunks: parts.length };
  if (m.state !== "saved" || !parts.length || parts.length !== m.chunks || parts.some((c,i) => c.seq !== i) || actualBytes !== m.bytes)
    return { ...base, status: "inconsistent", detail: `Tamanho/partes inconsistentes ou mídia não encerrada: ${actualBytes}/${m.bytes} bytes; ${parts.length}/${m.chunks} partes. Não tente corrigir o hash.` };
  const actualHash = await hashBlob(new Blob(parts.map(c=>c.blob)), signal);
  if (!m.hash) return { ...base, actualHash, status: "missing_hash", detail: "Hash de referência ausente (não é divergência comprovada). O cálculo atual não comprova os bytes originais." };
  if (actualHash !== m.hash) return { ...base, actualHash, status: "divergent", detail: "Hash divergente: os bytes atuais não correspondem à referência salva. Repetir não corrige esta divergência." };
  return { ...base, actualHash, status: "verified", detail: "Tamanho, sequência de partes e hash correspondem à referência salva." };
}
export async function diagnoseExecution(id: string) {
  const w = await db.get<db.Work>("executions", id);
  if (!w) throw Error("Vistoria ausente");
  let photo = 0, video = 0;
  const diagnostics: MediaDiagnostic[] = [];
  for (const m of w.execution.media)
    diagnostics.push(await inspectMedia(m.id, m.kind === "video" ? `Vídeo ${++video}` : `Foto ${++photo}`));
  return diagnostics;
}
/** Preservation only: never declares these bytes verified or alters frozen evidence. */
export async function preservationBlob(id: string) {
  const parts = (await db.mediaChunks(id)).sort((a,b)=>a.seq-b.seq);
  if (!parts.length) throw Error("Não há partes locais disponíveis para baixar");
  return new Blob(parts.map(c=>c.blob), { type: parts[0]?.blob.type || "application/octet-stream" });
}
