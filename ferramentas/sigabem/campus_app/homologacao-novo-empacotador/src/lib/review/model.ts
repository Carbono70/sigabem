// Annotated mode (field review): pure model, no I/O.
// Annotations stay on this device; export is a manual, user-initiated ZIP (see export.ts).
import type { Manifest, Route } from "../package/schema";
import type { StoredReviewResources } from "../package/importer";
import type { Session } from "../navigation";
import { getRouteGroups, getRouteSteps } from "../navigation";
import type { ReviewLocation } from "./location";
import type { ReviewIndexEntry } from "./scheme";

export type CatalogState = "unconfigured" | "checking" | "ready" | "error" | "offline" | "signed-out" | "denied" | "expired";
/** write = verified repository reader online; read = may view own local records only; none = nothing. */
export type ReviewAccess = "write" | "read" | "none";

export function reviewAccess(input: { userId: string | null; verifiedUserId: string | null; catalogState: CatalogState; online: boolean }): ReviewAccess {
  const { userId, verifiedUserId, catalogState, online } = input;
  if (!userId || ["signed-out", "denied", "expired", "unconfigured"].includes(catalogState)) return "none";
  // A login alone never grants writing: the private-catalog read must have succeeded for this same user.
  if (online && verifiedUserId === userId && (catalogState === "ready" || catalogState === "checking")) return "write";
  return "read";
}

export const REVIEW_CATEGORIES = [
  ["poi_condition", "Ponto de interesse", "Defeito, bueiro, obstáculo…"],
  ["script", "Erro no roteiro", "Omissão, pontos inexistentes…"],
  ["audio", "Problemas no áudio", "Dicção, inteligibilidade…"],
  ["observation", "Outros", "Situação não prevista"],
] as const;
export const LEGACY_CATEGORY = ["map_error", "Erro no mapa (categoria anterior)", "Categoria preservada deste registro"] as const;
export const reviewCategoryLabel = (id: string) => id === "map_error" ? LEGACY_CATEGORY[1] : REVIEW_CATEGORIES.find(([v]) => v === id)?.[1] ?? id;
export type ReviewCategory = (typeof REVIEW_CATEGORIES)[number][0] | "map_error";
export const REVIEW_PERSISTENCE = [["permanent", "Permanente"], ["temporary", "Temporário"], ["unknown", "Não sei"]] as const;
export type ReviewPersistence = (typeof REVIEW_PERSISTENCE)[number][0];

export interface ReviewInstructionRef { id: string; text: string; landmark?: string; segment_id?: string; audio_id?: string; audio_sha256?: string; audio_text_hash?: string }
/** Reference to the immutable validated scheme captured with the annotation. */
export interface ReviewSchemeRef { scheme_id: string; scheme_version: string; scheme_sha256: string; path: string }
export interface ReviewContext {
  package_id: string; package_version: string; map_name?: string;
  route_id: string; route_title: string;
  origin_name?: string; destination_name?: string;
  reading_mode: "trecho" | "detalhado";
  section?: { id: string; title: string; ordinal?: number; text?: string; audio_id?: string; audio_sha256?: string; audio_text_hash?: string };
  instructions: ReviewInstructionRef[];
  consult_index: number; confirmed_index: number;
  captured_at: string;
  /** Identity of the collection session; absent (exported as null) in records from before this field existed. */
  session_id?: string | null;
  /** SHA-256 of the exact map file in use when the note was taken; null = unknown, never inferred. */
  source_sha256?: string | null;
  campus_id?: string | null;
  source_revision?: number | string | null;
  /** Validated scheme available for this route at capture time; null = map without scheme. */
  scheme?: ReviewSchemeRef | null;
}
export interface ReviewPhoto { id: string; name: string; type: string; size: number; blob: Blob }
export interface ReviewAnnotation {
  id: string; user_id: string; created_at: string; updated_at: string;
  category: ReviewCategory; description: string; location_text?: string; persistence: ReviewPersistence;
  context: ReviewContext;
  /** Optional marking on the map scheme (review-location-v1); null = text-only location. */
  location_scheme: ReviewLocation | null;
  photos: ReviewPhoto[];
}

function deepFreeze<T>(value: T): T {
  if (value && typeof value === "object" && !Object.isFrozen(value)) { Object.freeze(value); for (const v of Object.values(value)) deepFreeze(v); }
  return value;
}

export interface CaptureExtra {
  /** SHA-256 of the exact map file (ZIP or JSON) in use; null when unknown. */
  sourceSha256?: string | null;
  /** Identity of the current collection session; null for sessions created before this field. */
  sessionId?: string | null;
  /** Validated scheme available for this route; null when the map has none. */
  scheme?: ReviewSchemeRef | null;
}

/** Immutable snapshot of what the user is reading now. Returns null when the capture would be ambiguous (full-script mode). */
export function captureReviewContext(m: Manifest, r: Route, s: Session, audioIds: ReadonlySet<string>, now = new Date(), extra: CaptureExtra = {}): ReviewContext | null {
  if (s.mode === "completo" || s.packageId !== m.package_id || s.packageVersion !== m.package_version || s.routeId !== r.id) return null;
  const steps = getRouteSteps(m, r); const groups = getRouteGroups(m, r);
  const mode = s.mode === "trecho" && groups.length ? "trecho" : "detalhado";
  const group = groups.find(g => g.indices.includes(s.consultIndex));
  const picked = mode === "trecho" && group ? group.indices.flatMap(i => (steps[i] ? [steps[i]] : [])) : steps.slice(s.consultIndex, s.consultIndex + 1);
  if (!picked.length) return null;
  const audio = (id: string | null | undefined) => {
    if (!id || !audioIds.has(id)) return {};
    const known = m.audio.find(a => a.id === id);
    return { audio_id: id, ...(known ? { audio_sha256: known.sha256, audio_text_hash: known.text_hash } : {}) };
  };
  const originName = m.pois.find(p => p.id === r.origin)?.name;
  const destinationName = m.pois.find(p => p.id === r.destination)?.name;
  return deepFreeze({
    package_id: m.package_id, package_version: m.package_version, ...(m.map_name ? { map_name: m.map_name } : {}),
    route_id: r.id, route_title: r.title, reading_mode: mode,
    ...(originName ? { origin_name: originName } : {}),
    ...(destinationName ? { destination_name: destinationName } : {}),
    ...(group ? { section: { id: group.id, title: group.title, ordinal: groups.indexOf(group) + 1, ...(group.text?.trim() ? { text: group.text } : {}), ...audio(group.audio_id) } } : {}),
    instructions: picked.map(i => ({ id: i.id, text: i.text, ...(i.landmark ? { landmark: i.landmark } : {}), ...(i.segment_id ? { segment_id: i.segment_id } : {}), ...audio(i.audio_id) })),
    consult_index: s.consultIndex, confirmed_index: s.confirmedIndex, captured_at: now.toISOString(),
    session_id: extra.sessionId ?? null,
    source_sha256: extra.sourceSha256 ?? null,
    campus_id: m.campus_id ?? null,
    source_revision: m.source_revision ?? null,
    scheme: extra.scheme ?? null,
  } satisfies ReviewContext);
}

/** Scheme entry for a route, only when the stored package carried fully validated review resources. */
export function reviewSchemeEntry(review: StoredReviewResources | undefined, routeId: string | undefined): ReviewIndexEntry | null {
  if (!review || !routeId) return null;
  return review.index.schemes.find(s => s.route_id === routeId) ?? null;
}

/** Whether the editor can offer scheme marking for this route; text-only otherwise (legacy maps keep working). */
export function reviewLocationSupport(m: Manifest | undefined, review: StoredReviewResources | undefined, routeId?: string): { kind: "text-only" } | { kind: "scheme"; entry: ReviewIndexEntry } {
  const entry = m && reviewSchemeEntry(review, routeId);
  return entry ? { kind: "scheme", entry } : { kind: "text-only" };
}

export const PHOTO_LIMITS = { maxFiles: 6, maxFileBytes: 8 * 1024 * 1024, maxTotalBytes: 30 * 1024 * 1024 } as const;
const mb = (n: number) => `${Math.round(n / 1024 / 1024)} MB`;
export function acceptPhotos(existing: readonly ReviewPhoto[], incoming: readonly { name: string; type: string; size: number }[]) {
  const errors: string[] = []; const accepted: number[] = [];
  let count = existing.length; let total = existing.reduce((a, p) => a + p.size, 0);
  incoming.forEach((f, i) => {
    if (!/^image\//.test(f.type)) { errors.push(`${f.name}: não é uma imagem.`); return; }
    if (f.size > PHOTO_LIMITS.maxFileBytes) { errors.push(`${f.name}: acima de ${mb(PHOTO_LIMITS.maxFileBytes)} por foto.`); return; }
    if (count >= PHOTO_LIMITS.maxFiles) { errors.push(`${f.name}: limite de ${PHOTO_LIMITS.maxFiles} fotos por anotação.`); return; }
    if (total + f.size > PHOTO_LIMITS.maxTotalBytes) { errors.push(`${f.name}: total de fotos passaria de ${mb(PHOTO_LIMITS.maxTotalBytes)}.`); return; }
    count++; total += f.size; accepted.push(i);
  });
  return { accepted, errors };
}

export interface ReviewDraft { category: ReviewCategory | ""; description: string; location_text: string; persistence: ReviewPersistence; location: ReviewLocation | null; photos: ReviewPhoto[] }
export function draftErrors(d: ReviewDraft): Partial<Record<"category" | "description", string>> {
  return { ...(!d.category ? { category: "Escolha uma categoria." } : {}), ...(!d.description.trim() ? { description: "Descreva o que você observou." } : {}) };
}
export function buildAnnotation(d: ReviewDraft, base: { previous?: ReviewAnnotation | undefined; context: ReviewContext; userId: string; id: string; now: Date }): ReviewAnnotation {
  if (Object.keys(draftErrors(d)).length) throw new Error("Anotação incompleta.");
  const p = base.previous; const now = base.now.toISOString();
  if (p && p.user_id !== base.userId) throw new Error("Anotação de outro usuário.");
  return {
    id: p?.id ?? base.id, user_id: base.userId, created_at: p?.created_at ?? now, updated_at: now,
    category: d.category as ReviewCategory, description: d.description.trim(),
    ...(d.location_text.trim() ? { location_text: d.location_text.trim() } : {}), persistence: d.persistence,
    context: p?.context ?? base.context, location_scheme: d.location, photos: [...d.photos],
  };
}

