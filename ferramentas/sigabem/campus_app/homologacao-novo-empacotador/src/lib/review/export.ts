// Field-review export (sigabem-field-review v1): builds a ZIP the user downloads or shares
// manually. No upload, no recipient choice, no credentials — the file never contains account
// ids, emails or tokens, and authorship is stated as unverified.
import { zipSync } from "fflate";
import { sha256Hex, type StoredPackage } from "../package/importer";
import { APP_ID, APP_VERSION } from "../package/compatibility";
import { isSafeEntryPath } from "../package/schema";
import type { ReviewContext } from "./model";
import type { ReviewAnnotation } from "./model";
import type { StoredSchemeBytes } from "./store";
import type { ReviewLocation } from "./location";
import { displayName, reviewFileName } from "./sender";

export const EXPORT_LIMITS = {
  maxZipBytes: 50 * 1024 * 1024,
  maxExpandedBytes: 200 * 1024 * 1024,
  maxFiles: 2000,
} as const;

export const EXPORT_LIMITATIONS = [
  "O nome informado identifica o remetente quando presente, não comprova autoria dos relatos; não há e-mail, id de conta ou credenciais.",
  "Áudios do mapa não estão incluídos; apenas referências com status not_included.",
  "Fotos são os arquivos originais e podem conter metadados do aparelho (por exemplo, localização).",
  "Marcações no esquema são áreas de célula ou pontos aproximados; não são coordenadas de GPS.",
  "A exportação não comprova a conclusão do percurso (completed=false).",
  "Anotações antigas podem não ter identidade de sessão nem hash do mapa (contexto legado).",
] as const;

const MIME_EXT: Record<string, string> = {
  "image/jpeg": "jpg", "image/png": "png", "image/webp": "webp", "image/gif": "gif",
};

/** Check file signatures, not just the declared MIME; this is not full image decoding. */
export function photoSignatureMatches(data: Uint8Array, mime: string): boolean {
  const starts = (bytes: number[]) => bytes.every((b, i) => data[i] === b);
  const ascii = (offset: number, text: string) => [...text].every((c, i) => data[offset + i] === c.charCodeAt(0));
  if (mime === "image/png") return starts([137, 80, 78, 71, 13, 10, 26, 10]);
  if (mime === "image/jpeg") return starts([255, 216, 255]);
  if (mime === "image/gif") return ascii(0, "GIF87a") || ascii(0, "GIF89a");
  if (mime === "image/webp") return data.length >= 16 && ascii(0, "RIFF") && ascii(8, "WEBP") && ["VP8 ", "VP8L", "VP8X"].some(t => ascii(12, t));
  return false;
}

/** Explicit nested allowlist: unknown stored properties never enter the envelope. */
function exportContext(c: ReviewContext) {
  const audio = (ref: { audio_id?: string; audio_sha256?: string; audio_text_hash?: string }) => ({
    ...(ref.audio_id ? { audio_id: ref.audio_id } : {}),
    ...(ref.audio_sha256 ? { audio_sha256: ref.audio_sha256 } : {}),
    ...(ref.audio_text_hash ? { audio_text_hash: ref.audio_text_hash } : {}),
  });
  return {
    package_id: c.package_id, package_version: c.package_version, map_name: c.map_name ?? null,
    route_id: c.route_id, route_title: c.route_title, reading_mode: c.reading_mode,
    ...(c.origin_name ? { origin_name: c.origin_name } : {}), ...(c.destination_name ? { destination_name: c.destination_name } : {}),
    section: c.section ? { id: c.section.id, title: c.section.title, ...(c.section.ordinal ? { ordinal: c.section.ordinal } : {}), text: c.section.text ?? null, ...audio(c.section) } : null,
    instructions: c.instructions.map(i => ({ id: i.id, text: i.text, landmark: i.landmark ?? null, segment_id: i.segment_id ?? null, ...audio(i) })),
    consult_index: c.consult_index, confirmed_index: c.confirmed_index, captured_at: c.captured_at,
    session_id: c.session_id ?? null, source_sha256: c.source_sha256 ?? null,
    campus_id: c.campus_id ?? null, source_revision: c.source_revision ?? null,
    scheme: c.scheme ? { scheme_id: c.scheme.scheme_id, scheme_version: c.scheme.scheme_version, scheme_sha256: c.scheme.scheme_sha256, path: c.scheme.path } : null,
  };
}

function exportLocation(l: ReviewLocation | null) {
  if (!l) return null;
  return {
    schema_version: l.schema_version, scheme_id: l.scheme_id, scheme_version: l.scheme_version,
    scheme_sha256: l.scheme_sha256,
    coordinate_system: { id: l.coordinate_system.id, axis_order: [...l.coordinate_system.axis_order] },
    extent: [...l.extent], orientation: { north: l.orientation.north, normalization_origin: l.orientation.normalization_origin, route_direction: l.orientation.route_direction },
    grid: { columns: l.grid.columns, rows: l.grid.rows, fixed: l.grid.fixed },
    method: l.method, cell: l.cell, position_normalized: l.position_normalized ? [...l.position_normalized] : null,
    uncertainty: l.uncertainty.kind === "cell_area" ? { kind: "cell_area", normalized_bounds: [...l.uncertainty.normalized_bounds] } : { kind: "approximate_point" },
    source_geometry_refs: [...l.source_geometry_refs], description: l.description,
  };
}

export interface ExportSummary {
  count: number;
  photos: number;
  photoBytes: number;
  mapLabel: string;
  /** Set when the selection mixes maps/versions: export must be refused until the user selects one group. */
  mixed: boolean;
}
export function exportSummary(items: readonly ReviewAnnotation[]): ExportSummary {
  const first = items[0];
  const sourceHashes = new Set(items.flatMap(a => a.context.source_sha256 ? [a.context.source_sha256.toLowerCase()] : []));
  const mixed = sourceHashes.size > 1 || items.some(a => a.context.package_id !== first?.context.package_id || a.context.package_version !== first?.context.package_version);
  return {
    count: items.length,
    photos: items.reduce((n, a) => n + a.photos.length, 0),
    photoBytes: items.reduce((n, a) => n + a.photos.reduce((m, p) => m + p.size, 0), 0),
    mapLabel: first ? `${first.context.map_name ?? first.context.package_id} · versão ${first.context.package_version}` : "",
    mixed,
  };
}

export interface ExportInput {
  annotations: ReviewAnnotation[];
  /** Active map, used only to enrich audio references when its exact source hash matches the snapshot. */
  pkg: StoredPackage | null;
  getSchemeBytes: (sha256: string) => Promise<StoredSchemeBytes | null>;
  now?: Date;
  reviewId?: string;
  /** Optional for legacy API compatibility; current UI requires a declared sender for sending. */
  senderName?: string;
}
export type ExportResult =
  | { ok: true; bytes: Uint8Array; fileName: string; reviewId: string; photos: number }
  | { ok: false; errors: string[] };

interface OutFile { bytes: Uint8Array; mime: string }

/** Builds the export ZIP. Pure besides hashing/photo reads; never writes anywhere. */
export async function buildReviewExport(input: ExportInput): Promise<ExportResult> {
  const errors: string[] = [];
  const items = [...input.annotations].sort((a, b) => a.created_at.localeCompare(b.created_at) || a.id.localeCompare(b.id));
  if (!items.length) return { ok: false, errors: ["Selecione ao menos uma anotação."] };
  const first = items[0];
  if (!first) return { ok: false, errors: ["Selecione ao menos uma anotação."] };
  const owner = first.user_id;
  if (items.some(a => a.user_id !== owner)) return { ok: false, errors: ["A seleção mistura contas diferentes."] };
  const summary = exportSummary(items);
  if (summary.mixed) return { ok: false, errors: ["A seleção mistura mapas ou versões diferentes. Selecione as anotações de um único mapa e versão."] };

  const now = input.now ?? new Date();
  const sender = displayName(input.senderName);
  if (input.senderName !== undefined && !sender) return { ok: false, errors: ["Informe seu nome para identificar o envio."] };
  const reviewId = input.reviewId ?? crypto.randomUUID();
  const sessionIds = new Set(items.map(a => a.context.session_id ?? null));
  const sessionId = sessionIds.size === 1 ? (first.context.session_id ?? null) : null;

  const files = new Map<string, OutFile>();
  const add = (path: string, bytes: Uint8Array, mime: string) => {
    if (!isSafeEntryPath(path) || path.startsWith("/") || path.includes("\\")) { errors.push("Caminho inseguro na exportação."); return; }
    if (files.has(path)) { errors.push(`Caminho duplicado na exportação: ${path}.`); return; }
    files.set(path, { bytes, mime });
  };
  const enc = new TextEncoder();

  // Photos: original bytes, validated MIME, safe unique paths. Missing/unreadable files reject the export.
  const photoRefs = new Map<string, { id: string; path: string; mime: string; bytes: number; sha256: string; name: string }>();
  for (const a of items) {
    for (const p of a.photos) {
      const ext = MIME_EXT[p.type];
      if (!ext) { errors.push(`Foto "${p.name}" tem tipo não suportado (${p.type || "desconhecido"}).`); continue; }
      let data: Uint8Array;
      try {
        data = new Uint8Array(await p.blob.arrayBuffer());
      } catch {
        errors.push(`Foto "${p.name}" não pôde ser lida. Selecione menos registros ou refaça a anotação.`);
        continue;
      }
      if (!data.length) { errors.push(`Foto "${p.name}" está vazia ou ausente.`); continue; }
      if (!photoSignatureMatches(data, p.type)) { errors.push(`Foto "${p.name}": os bytes não correspondem ao tipo declarado (${p.type}). Exportação recusada.`); continue; }
      const path = `photos/${crypto.randomUUID()}.${ext}`;
      const sha256 = await sha256Hex(data);
      add(path, data, p.type);
      photoRefs.set(`${a.id}:${p.id}`, { id: p.id, path, mime: p.type, bytes: data.length, sha256, name: p.name });
    }
  }
  if (errors.length) return { ok: false, errors };

  // Schemes captured with context or referenced by markings: original validated bytes, deduped by hash.
  const schemeRefs = new Map<string, { scheme_id: string; scheme_version: string; sha256: string; path: string }>();
  for (const a of items) {
    const refs = [a.context.scheme, a.location_scheme].filter((ref) => ref != null);
    for (const loc of refs) {
    const sha = loc.scheme_sha256.toLowerCase();
    if (!/^[0-9a-f]{64}$/.test(sha)) { errors.push("Hash de esquema inválido."); continue; }
    if (schemeRefs.has(sha)) continue;
    const stored = await input.getSchemeBytes(sha);
    if (!stored?.bytes?.length) {
      errors.push(`Esquema ${loc.scheme_id} (${loc.scheme_version}) não está mais guardado neste aparelho; a marcação da anotação não seria verificável.`);
      continue;
    }
    if ((await sha256Hex(stored.bytes)) !== sha) {
      errors.push(`Esquema ${loc.scheme_id} guardado foi alterado; exportação recusada.`);
      continue;
    }
    if (stored.scheme_id !== loc.scheme_id || stored.scheme_version !== loc.scheme_version) { errors.push("Identidade do esquema guardado não confere com o contexto."); continue; }
    const path = `review/${sha}.json`;
    add(path, stored.bytes, "application/json");
    schemeRefs.set(sha, { scheme_id: loc.scheme_id, scheme_version: loc.scheme_version, sha256: sha, path });
    }
  }
  if (errors.length) return { ok: false, errors };

  // Audio references: never included in this stage, always explicit.
  const audioRefs = new Map<string, { audio_id: string; status: "not_included"; reason: string; sha256?: string; text_hash?: string }>();
  for (const a of items) {
    const pkg = input.pkg;
    const source = a.context.source_sha256?.toLowerCase();
    const pkgHash = (pkg?.sourceSha256 ?? pkg?.distribution?.sha256)?.toLowerCase();
    const samePkg = source && source === pkgHash && pkg?.manifest.package_id === a.context.package_id && pkg.manifest.package_version === a.context.package_version ? pkg.manifest : null;
    const refs = [a.context.section, ...a.context.instructions];
    for (const ref of refs) {
      const id = ref?.audio_id;
      if (!id) continue;
      const known = samePkg?.audio.find(x => x.id === id);
      const sha256 = ref.audio_sha256 ?? known?.sha256;
      const text_hash = ref.audio_text_hash ?? known?.text_hash;
      // Preserve distinct captured identities; do not assign one note's hash to another.
      const key = JSON.stringify([id, sha256 ?? null, text_hash ?? null]);
      audioRefs.set(key, {
        audio_id: id, status: "not_included", reason: "Áudios do mapa não são incluídos nesta etapa.",
        ...(sha256 ? { sha256 } : {}), ...(text_hash ? { text_hash } : {}),
      });
    }
  }

  const review = {
    format: "sigabem-field-review",
    schema_version: 1,
    review_id: reviewId,
    session_id: sessionId,
    created_at: now.toISOString(),
    completed: false,
    exporter: { app_id: APP_ID, app_version: APP_VERSION },
    ...(sender ? { author: { display_name: sender, verification: "declared/unverified", role: "sender" } } : {}),
    source_bundle: {
      package_id: first.context.package_id,
      version: first.context.package_version,
      sha256: items.every(a => a.context.source_sha256?.toLowerCase() === first.context.source_sha256?.toLowerCase()) ? first.context.source_sha256 ?? null : null,
      source_revision: first.context.source_revision ?? null,
      campus_id: first.context.campus_id ?? null,
      map_name: first.context.map_name ?? null,
    },
    annotations: items.map(a => ({
      annotation_id: a.id,
      created_at: a.created_at,
      updated_at: a.updated_at,
      category: a.category,
      description: a.description,
      ...(a.location_text ? { location_text: a.location_text } : {}),
      persistence: a.persistence,
      context: exportContext(a.context),
      location: exportLocation(a.location_scheme),
      photo_refs: a.photos.map(p => photoRefs.get(`${a.id}:${p.id}`)),
    })),
    resources: {
      schemes: [...schemeRefs.values()],
      audio: [...audioRefs.values()],
    },
    limitations: [...EXPORT_LIMITATIONS],
  };
  add("review.json", enc.encode(JSON.stringify(review, null, 2)), "application/json");

  const cat: Record<string, string> = { poi_condition: "Ponto de interesse", map_error: "Erro no mapa (categoria anterior)", script: "Erro no roteiro", audio: "Problemas no áudio", observation: "Outros" };
  const lines = [
    "SigaBem — Anotações de campo (sigabem-field-review v1)",
    `Exportado em ${now.toLocaleString("pt-BR")} · ${items.length} anotação(ões) · ${summary.photos} foto(s)`,
    `Mapa: ${review.source_bundle.map_name ?? review.source_bundle.package_id} · versão ${review.source_bundle.version}`,
    `Hash do mapa (SHA-256): ${review.source_bundle.sha256 ?? "desconhecido (anotação anterior a este registro)"}`,
    sender ? `Remetente (nome informado): ${sender}. Não comprova autoria dos relatos.` : "Nome do remetente não informado (exportação legada). Autoria não verificada.",
    "",
    ...items.flatMap((a, n) => [
      `${n + 1}. [${cat[a.category] ?? a.category}] ${a.context.route_title}${a.context.section ? ` · ${a.context.section.title}` : ""}`,
      `   ${a.description}`,
      ...(a.location_text ? [`   Onde: ${a.location_text}`] : []),
      ...(a.location_scheme ? [`   Marcação no esquema: célula ${a.location_scheme.cell} (${a.location_scheme.uncertainty.kind === "cell_area" ? "área da célula" : "ponto aproximado"})`] : []),
      ...(a.photos.length ? [`   Fotos: ${a.photos.map(p => photoRefs.get(`${a.id}:${p.id}`)?.path ?? p.name).join(", ")}`] : []),
      "",
    ]),
    "Limitações:",
    ...EXPORT_LIMITATIONS.map(l => `- ${l}`),
  ];
  add("relatorio.txt", enc.encode(lines.join("\n")), "text/plain; charset=utf-8");

  if (schemeRefs.size) {
    add("review/index.json", enc.encode(JSON.stringify({ schema_version: 1, schemes: [...schemeRefs.values()] }, null, 2)), "application/json");
  }

  // Integrity manifest covers every file but itself (no circular hash).
  const integrity: { schema_version: 1; files: { path: string; bytes: number; mime: string; sha256: string }[] } = { schema_version: 1, files: [] };
  for (const [path, f] of files) integrity.files.push({ path, bytes: f.bytes.length, mime: f.mime, sha256: await sha256Hex(f.bytes) });
  add("integridade.json", enc.encode(JSON.stringify(integrity, null, 2)), "application/json");

  if (errors.length) return { ok: false, errors };
  if (files.size > EXPORT_LIMITS.maxFiles) return { ok: false, errors: [`A exportação teria ${files.size} arquivos; o limite é ${EXPORT_LIMITS.maxFiles}. Selecione menos registros.`] };
  const expanded = [...files.values()].reduce((n, f) => n + f.bytes.length, 0);
  if (expanded > EXPORT_LIMITS.maxExpandedBytes) return { ok: false, errors: ["Conteúdo da exportação acima de 200 MB. Selecione menos registros."] };

  const zipped = zipSync(Object.fromEntries([...files.entries()].map(([path, f]) => [path, f.bytes])), { level: 6 });
  if (zipped.length > EXPORT_LIMITS.maxZipBytes) return { ok: false, errors: ["Arquivo final acima de 50 MB. Selecione menos registros."] };
  return { ok: true, bytes: zipped, fileName: reviewFileName(sender || "sem-nome", now, reviewId), reviewId, photos: summary.photos };
}

