// Contract validation for "campus-accessible-navigation" bundles, schema_version 1|2.
// Unknown/extra fields are preserved; missing optional fields never mean "false".
import { checkCompatibility, type Compatibility, type VoiceInfo } from "./compatibility";

export type PoiId = "A" | "B" | "C";
export const POI_IDS: PoiId[] = ["A", "B", "C"];

type Extra = { [k: string]: unknown };

export interface Poi extends Extra {
  id: PoiId;
  name: string;
  description?: string | null;
  source_id?: string;
  coordinates?: unknown;
  /** null/undefined = unknown, never false. */
  active?: boolean | null;
  destination?: boolean | null;
}
export interface Condition extends Extra {
  code: string;
  status: string;
}
export interface Route extends Extra {
  id: string;
  origin: PoiId;
  destination: PoiId;
  title: string;
  status: "draft" | "approved";
  eligible: boolean;
  distance_m: number | null;
  distance_method: string | null;
  estimated_time_minutes: number | null;
  recommendation_reason: string | null;
  overview: string;
  conditions: Condition[];
  section_ids: string[];
  instruction_ids: string[];
  segment_ids: string[];
  segment_numbers?: number[];
  /** Optional: route may be rehearsed only when manifest publication_status is "interface_test". */
  interface_test?: boolean;
  /** Optional imported overview recording; must reference audio[]. */
  overview_audio_id?: string | null;
  farewell_text?: string;
  farewell_audio_id?: string;
}
export interface Section extends Extra {
  id: string;
  title: string;
  instruction_ids: string[];
  text?: string;
  audio_id?: string;
}
export interface Instruction extends Extra {
  id: string;
  text: string;
  section_id?: string;
  segment_id?: string;
  landmark?: string | null;
  confirmable: boolean;
  audio_id?: string | null;
}
export interface AudioEntry extends Extra {
  id: string;
  path: string;
  text?: string;
  text_hash: string;
  sha256: string;
  mime_type?: string;
  duration_seconds?: number;
}
export interface Segment extends Extra {
  id: string;
}
export interface MapInfo extends Extra {
  location?: string;
  created_at?: string;
  description?: string;
  institution?: string;
}
export interface Manifest extends Extra {
  format: "campus-accessible-navigation";
  schema_version: 1 | 2;
  compatibility?: Compatibility;
  voice_info?: VoiceInfo;
  package_id: string;
  package_version: string;
  campus_id: string;
  map_name?: string | null;
  title?: string | null;
  map_info?: MapInfo;
  source_revision: number | string;
  generated_at: string;
  publication_status: string;
  pois: Poi[];
  routes: Route[];
  sections: Section[];
  instructions: Instruction[];
  audio: AudioEntry[];
  segments: Segment[];
}

export type ValidationResult = { ok: true; manifest: Manifest } | { ok: false; errors: string[] };

// eslint-disable-next-line @typescript-eslint/no-explicit-any
const isObj = (v: unknown): v is any =>
  typeof v === "object" && v !== null && !Array.isArray(v);
const isStr = (v: unknown): v is string => typeof v === "string" && v.length > 0;
const isStrArr = (v: unknown): v is string[] => Array.isArray(v) && v.every((x) => typeof x === "string");
const numOrNull = (v: unknown) => v === null || (typeof v === "number" && Number.isFinite(v) && v >= 0);
const strOrNull = (v: unknown) => v === null || typeof v === "string";

/** ISO calendar date or timestamp with explicit timezone; reject normalized invalid dates. */
export function isIsoCreationDate(value: string): boolean {
  const match = /^(\d{4})-(\d{2})-(\d{2})(?:T(?:[01]\d|2[0-3]):[0-5]\d:[0-5]\d(?:\.\d+)?(?:Z|[+-](?:[01]\d|2[0-3]):[0-5]\d))?$/.exec(value);
  if (!match) return false;
  const year = Number(match[1]), month = Number(match[2]), day = Number(match[3]);
  const leap = year % 4 === 0 && (year % 100 !== 0 || year % 400 === 0);
  const days = [31,leap ? 29 : 28,31,30,31,30,31,31,30,31,30,31];
  return month >= 1 && month <= 12 && day >= 1 && day <= (days[month-1] ?? 0);
}

/** Safe relative ZIP entry path: no absolute, drive, backslash, NUL, "." or ".." segments. */
export function isSafeEntryPath(p: unknown): boolean {
  if (typeof p !== "string" || p.length === 0 || p.length > 255) return false;
  if (p.includes("\0") || p.includes("\\")) return false;
  if (p.startsWith("/") || /^[a-zA-Z]:/.test(p)) return false;
  const trimmed = p.endsWith("/") ? p.slice(0, -1) : p;
  return trimmed.split("/").every((s) => s !== "" && s !== "." && s !== "..");
}

export function isSafeAudioPath(p: unknown): boolean {
  return isSafeEntryPath(p) && typeof p === "string" && p.startsWith("audio/") && /\.wav$/i.test(p) && !p.endsWith("/");
}

export function validateManifest(input: unknown): ValidationResult {
  const e: string[] = [];
  const compatibility = checkCompatibility(input);
  if (!compatibility.ok) return { ok: false, errors: [compatibility.message] };
  if (!isObj(input)) return { ok: false, errors: ["O conteúdo não é um objeto JSON."] };
  const m = input;
  for (const key of ["map_name", "title"]) {
    if (m[key] !== undefined && m[key] !== null && typeof m[key] !== "string") e.push(`Campo "${key}" deve ser texto ou null.`);
  }
  if (m.map_info !== undefined) {
    if (!isObj(m.map_info)) e.push('Campo "map_info" deve ser objeto.');
    else {
      for (const key of ["location", "created_at", "description", "institution"]) {
        const value = m.map_info[key];
        if (value !== undefined && typeof value !== "string") e.push(`map_info.${key} deve ser texto.`);
      }
      if (typeof m.map_info.created_at === "string" && !isIsoCreationDate(m.map_info.created_at)) e.push("map_info.created_at deve ser data ISO válida.");
    }
  }
  if (m.format !== "campus-accessible-navigation") e.push('Campo "format" inválido.');
  const sr = m.source_revision;
  if (!((typeof sr === "number" && Number.isInteger(sr) && sr >= 0) || isStr(sr)))
    e.push('Campo "source_revision" deve ser inteiro não negativo ou texto não vazio.');
  for (const k of ["package_id", "package_version", "campus_id", "generated_at", "publication_status"]) {
    if (!isStr(m[k])) e.push(`Campo "${k}" ausente ou inválido.`);
  }
  for (const k of ["pois", "routes", "sections", "instructions", "audio", "segments"]) {
    if (!Array.isArray(m[k])) e.push(`Lista "${k}" ausente.`);
  }
  if (e.length) return { ok: false, errors: e };

  const ids = (list: unknown[], label: string) => {
    const set = new Set<string>();
    list.forEach((it, i) => {
      if (!isObj(it) || !isStr(it.id)) { e.push(`${label}[${i}]: id ausente.`); return; }
      if (set.has(it.id)) e.push(`${label}: id duplicado "${it.id}".`);
      set.add(it.id);
    });
    return set;
  };
  const pois = m.pois as unknown[];
  const routes = m.routes as unknown[];
  const sections = m.sections as unknown[];
  const instructions = m.instructions as unknown[];
  const audio = m.audio as unknown[];
  const segments = m.segments as unknown[];
  const poiIds = ids(pois, "pois");
  const routeIds = ids(routes, "routes");
  const sectionIds = ids(sections, "sections");
  const instrIds = ids(instructions, "instructions");
  const audioIds = ids(audio, "audio");
  const segIds = ids(segments, "segments");
  void routeIds;

  pois.forEach((p, i) => {
    if (!isObj(p)) return;
    if (!POI_IDS.includes(p.id as PoiId)) e.push(`pois[${i}]: id deve ser A, B ou C.`);
    if (!isStr(p.name)) e.push(`pois[${i}]: nome ausente.`);
    if (p.description !== undefined && p.description !== null && typeof p.description !== "string") e.push(`pois[${i}]: description deve ser texto ou null.`);
    if (p.active !== undefined && p.active !== null && typeof p.active !== "boolean") e.push(`pois[${i}]: "active" deve ser booleano ou null.`);
    if (p.destination !== undefined && p.destination !== null && typeof p.destination !== "boolean") e.push(`pois[${i}]: "destination" deve ser booleano ou null.`);
  });

  const refs = (arr: unknown, set: Set<string>, where: string, what: string) => {
    if (!isStrArr(arr)) { e.push(`${where}: "${what}" deve ser lista de ids.`); return; }
    arr.forEach((id) => !set.has(id) && e.push(`${where}: referência inexistente em ${what} "${id}".`));
  };

  routes.forEach((r, i) => {
    if (!isObj(r)) return;
    const w = `routes[${i}]`;
    if (!poiIds.has(r.origin as string)) e.push(`${w}: origem inexistente.`);
    if (!poiIds.has(r.destination as string)) e.push(`${w}: destino inexistente.`);
    if (!isStr(r.title)) e.push(`${w}: título ausente.`);
    if (r.status !== "draft" && r.status !== "approved") e.push(`${w}: status inválido.`);
    if (typeof r.eligible !== "boolean") e.push(`${w}: "eligible" deve ser booleano.`);
    if (!numOrNull(r.distance_m)) e.push(`${w}: distance_m inválido.`);
    if (!strOrNull(r.distance_method)) e.push(`${w}: distance_method inválido.`);
    if (!numOrNull(r.estimated_time_minutes)) e.push(`${w}: estimated_time_minutes inválido.`);
    if (!strOrNull(r.recommendation_reason)) e.push(`${w}: recommendation_reason inválido.`);
    if (typeof r.overview !== "string") e.push(`${w}: visão geral ausente.`);
    if (!Array.isArray(r.conditions) || !r.conditions.every((c: unknown) => isObj(c) && isStr(c.code) && typeof c.status === "string"))
      e.push(`${w}: conditions inválidas.`);
    refs(r.section_ids, sectionIds, w, "section_ids");
    refs(r.instruction_ids, instrIds, w, "instruction_ids");
    refs(r.segment_ids, segIds, w, "segment_ids");
    if (r.segment_numbers !== undefined && !(Array.isArray(r.segment_numbers) && r.segment_numbers.every((n: unknown) => typeof n === "number")))
      e.push(`${w}: segment_numbers inválido.`);
    if (r.interface_test !== undefined && typeof r.interface_test !== "boolean") e.push(`${w}: "interface_test" deve ser booleano.`);
    if (r.overview_audio_id !== undefined && r.overview_audio_id !== null && !audioIds.has(r.overview_audio_id as string))
      e.push(`${w}: overview_audio_id inexistente.`);
    if (r.farewell_text !== undefined && typeof r.farewell_text !== "string") e.push(`${w}: farewell_text deve ser texto.`);
    if (r.farewell_audio_id !== undefined && (typeof r.farewell_audio_id !== "string" || !audioIds.has(r.farewell_audio_id)))
      e.push(`${w}: farewell_audio_id inexistente ou inválido.`);
  });

  sections.forEach((s, i) => {
    if (!isObj(s)) return;
    if (!isStr(s.title)) e.push(`sections[${i}]: título ausente.`);
    refs(s.instruction_ids, instrIds, `sections[${i}]`, "instruction_ids");
    if (s.text !== undefined && typeof s.text !== "string") e.push(`sections[${i}]: text deve ser texto.`);
    if (s.audio_id !== undefined && (typeof s.audio_id !== "string" || !audioIds.has(s.audio_id)))
      e.push(`sections[${i}]: audio_id inexistente ou inválido.`);
  });

  instructions.forEach((it, i) => {
    if (!isObj(it)) return;
    const w = `instructions[${i}]`;
    if (typeof it.text !== "string") e.push(`${w}: texto ausente.`);
    if (typeof it.confirmable !== "boolean") e.push(`${w}: "confirmable" deve ser booleano.`);
    if (it.section_id !== undefined && !sectionIds.has(it.section_id as string)) e.push(`${w}: section_id inexistente.`);
    if (it.segment_id !== undefined && !segIds.has(it.segment_id as string)) e.push(`${w}: segment_id inexistente.`);
    if (it.landmark !== undefined && !strOrNull(it.landmark)) e.push(`${w}: landmark inválido.`);
    if (it.audio_id !== undefined && it.audio_id !== null && !audioIds.has(it.audio_id as string))
      e.push(`${w}: audio_id inexistente.`);
  });

  const paths = new Set<string>();
  audio.forEach((a, i) => {
    if (!isObj(a)) return;
    const w = `audio[${i}]`;
    if (!isSafeAudioPath(a.path)) e.push(`${w}: caminho de áudio inseguro ou inválido.`);
    else if (paths.has(a.path as string)) e.push(`${w}: caminho de áudio duplicado.`);
    else paths.add(a.path as string);
    if (typeof a.text_hash !== "string" || !/^[0-9a-fA-F]{64}$/.test(a.text_hash)) e.push(`${w}: text_hash inválido.`);
    if (a.text !== undefined && typeof a.text !== "string") e.push(`${w}: text deve ser texto.`);
    if (typeof a.sha256 !== "string" || !/^[0-9a-fA-F]{64}$/.test(a.sha256)) e.push(`${w}: sha256 inválido.`);
  });

  return e.length ? { ok: false, errors: e } : { ok: true, manifest: m as unknown as Manifest };
}

