import * as db from "./db";
import { hashBlob, LIMITS } from "./contract";
import { sha256 } from "@noble/hashes/sha2.js";
import { bytesToHex } from "@noble/hashes/utils.js";
export type MediaDiagnostic = {
  id: string; label: string; status: "verified" | "missing_hash" | "divergent" | "inconsistent" | "unavailable";
  detail: string; expectedHash?: string; actualHash?: string; expectedBytes?: number; actualBytes?: number;
  expectedChunks?: number; actualChunks?: number;
  recovery?: Recovery;
};
export const PART = 1024 * 1024;
/** Explicit cap: alternative reads are attempted only for photos within the photo limit. */
export const RECOVERY_LIMIT = LIMITS.photo;
export type Recovery = {
  status: "recovered" | "not_recovered" | "not_attempted";
  method?: "whole_source_part" | "repositioned_parts";
  part_bytes_read?: number[];
  detail: string;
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
  {
    const d = await inspectMedia(m.id, m.kind === "video" ? `Vídeo ${++video}` : `Foto ${++photo}`);
    if (d.status === "divergent" || d.status === "inconsistent") d.recovery = (await recoverPhoto(m.id)).recovery;
    diagnostics.push(d);
  }
  return diagnostics;
}
/** Preservation only: never declares these bytes verified or alters frozen evidence. */
export async function preservationBlob(id: string) {
  const parts = (await db.mediaChunks(id)).sort((a,b)=>a.seq-b.seq);
  if (!parts.length) throw Error("Não há partes locais disponíveis para baixar");
  return new Blob(parts.map(c=>c.blob), { type: parts[0]?.blob.type || "application/octet-stream" });
}
/**
 * Conservative read-only recovery for photos stored as slices that WebKit later returns whole.
 * Reads each part's bytes directly (never trusting blob.size) and accepts a candidate only when its
 * real length equals the saved byte count AND its SHA-256 equals the ORIGINAL saved hash.
 */
export async function recoverPhoto(id: string, signal?: AbortSignal): Promise<{ recovery: Recovery; blob?: Blob }> {
  const m = await db.get<db.MediaItem>("media", id);
  const kind = m?.record.kind;
  if (!m || kind === "video") return { recovery: { status: "not_attempted", detail: "Recuperação alternativa só se aplica a fotos." } };
  if (!m.hash || m.state !== "saved") return { recovery: { status: "not_attempted", detail: "Sem hash original salvo; nada pode ser comprovado." } };
  if (m.bytes > RECOVERY_LIMIT) return { recovery: { status: "not_attempted", detail: `Foto acima do limite de recuperação (${RECOVERY_LIMIT} bytes).` } };
  const parts = (await db.mediaChunks(id)).sort((a, b) => a.seq - b.seq);
  if (parts.length !== m.chunks || parts.some((c, i) => c.seq !== i))
    return { recovery: { status: "not_attempted", detail: "Partes ausentes ou fora de sequência." } };
  const out = new Uint8Array(m.bytes), read: number[] = [];
  let whole: Uint8Array | null = null, repositionable = true;
  for (let i = 0; i < parts.length; i++) {
    signal?.throwIfAborted();
    const bytes = new Uint8Array(await parts[i]!.blob.arrayBuffer());
    read.push(bytes.length);
    const start = i * PART, len = Math.min(PART, m.bytes - start);
    if (!whole && bytes.length === m.bytes && bytesToHex(sha256(bytes)) === m.hash) whole = bytes;
    if (len <= 0) repositionable = false;
    else if (bytes.length === len) out.set(bytes, start);
    else if (bytes.length === m.bytes) out.set(bytes.subarray(start, start + len), start);
    else repositionable = false;
  }
  const candidates: [NonNullable<Recovery["method"]>, Uint8Array | null][] = [["whole_source_part", whole], ["repositioned_parts", repositionable ? out : null]];
  for (const [method, bytes] of candidates) {
    if (!bytes || bytes.length !== m.bytes || bytesToHex(sha256(bytes)) !== m.hash) continue;
    const blob = new Blob([bytes as BlobPart], { type: parts[0]?.blob.type || "application/octet-stream" });
    if (blob.size !== m.bytes || (await hashBlob(blob, signal)) !== m.hash) continue;
    return { blob, recovery: { status: "recovered", method, part_bytes_read: read,
      detail: `Original recuperável — leitura alternativa verificada (${method === "whole_source_part" ? "parte contém o arquivo inteiro" : "partes reposicionadas"}): ${m.bytes} bytes e hash iguais à referência original salva. Registro, hash e partes não foram alterados.` } };
  }
  return { recovery: { status: "not_recovered", part_bytes_read: read, detail: "Nenhuma leitura alternativa reproduz exatamente o tamanho e o hash originais; bloqueio mantido." } };
}
/** Bytes to export: verified originals, or a recovered candidate matching the original reference. */
export async function exportableBytes(id: string, label: string, signal?: AbortSignal) {
  const diagnosis = await inspectMedia(id, label, signal);
  if (diagnosis.status === "verified") return { diagnosis, blob: await db.mediaBlob(id) };
  if (diagnosis.status === "divergent" || diagnosis.status === "inconsistent") {
    const r = await recoverPhoto(id, signal);
    diagnosis.recovery = r.recovery;
    if (r.blob) return { diagnosis, blob: r.blob };
  }
  return { diagnosis, blob: null };
}

