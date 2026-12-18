import {departureCoverageErrors,type DepartureCoverage} from './departure-coverage';
import {accessChoiceErrors,type ProducerAccessChoices} from './access-choices';
// Contract validation for "campus-accessible-navigation" bundles, schema_version 1|2.
// Unknown/extra fields are preserved; missing optional fields never mean "false".
import { isScreenReaderText, checkCompatibility, compareAppVersions, hasModernFeature, type Compatibility, type VoiceInfo } from "./compatibility";
import { localityErrors, type LocalityNavigation } from './localities';
import { navigationTextErrors,type NavigationTexts } from './navigation-texts';
import {transitionErrors,type GuidanceTransitions} from './guidance-transitions';
import { AUDIO_PLAYLISTS_FEATURE, audioPlaylistErrors, type AudioPlaylists } from './audio-playlists';
import { producerRankingErrors, type ProducerRanking } from './producer-ranking';
import { phaseTimingErrors, type NavigationPhaseTiming } from './navigation-phase-timing';

/** Any non-empty id declared in the current map's manifest.pois (no global whitelist since app 0.8.0). */
export type PoiId = string;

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
  /** Optional imported overview recording; must reference a physical clip or playlist. */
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
  synthesis?: unknown;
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
  departure_preparation_coverage?: DepartureCoverage;
  producer_access_choices?: ProducerAccessChoices;
  producer_route_ranking?: ProducerRanking;
  navigation_phase_timing?: NavigationPhaseTiming;
  audio_playlists?: AudioPlaylists;
  guidance_transitions?: GuidanceTransitions;
  navigation_texts?: NavigationTexts;
  locality_navigation?: LocalityNavigation;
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
  return isSafeEntryPath(p) && typeof p === "string" && p.startsWith("audio/") && /\.(wav|mp3)$/i.test(p) && !p.endsWith("/");
}

export function validateManifest(input: unknown): ValidationResult {
  const compatibility = checkCompatibility(input);
  if (!compatibility.ok) return { ok: false, errors: [compatibility.message] };
  return validateManifestStructure(input);
}

/** Read-only diagnostics; never used to accept an import or start a session.
 * Compatibility shape/capability checks still gate structural inspection. A missing
 * voice descriptor is reported alongside independent content errors, without
 * inventing a descriptor or mutating the draft.
 */
export function inspectManifest(input: unknown): { valid:boolean; errors:string[]; structure_check_ran:boolean } {
  const compatibility=checkCompatibility(input);
  const shape=checkCompatibility(input,{compatibilityOnly:true});
  if(!shape.ok)return {valid:false,errors:[shape.message],structure_check_ran:false};
  const structure=validateManifestStructure(input);
  return {valid:compatibility.ok&&structure.ok,
    errors:[...(!compatibility.ok?[compatibility.message]:[]),...(!structure.ok?structure.errors:[])],
    structure_check_ran:true};
}

/** Diagnostic stages only. No call site may use this to accept an import. */
export function manifestDiagnosticStages(input:unknown){
  const compatibility=checkCompatibility(input);
  const shape=checkCompatibility(input,{compatibilityOnly:true});
  const structure=shape.ok?validateManifestStructure(input):null;
  return {accepted:compatibility.ok&&structure?.ok===true,
    compatibility_errors:compatibility.ok?[]:compatibility.reasons,
    compatibility_without_voice_ok:shape.ok,
    structural_errors:structure&&!structure.ok?structure.errors:[],
    structural_check_ran:structure!==null};
}

function validateManifestStructure(input: unknown): ValidationResult {
  const e: string[] = [];
  if (!isObj(input)) return { ok: false, errors: ["O conteúdo não é um objeto JSON."] };
  const m = input;
  if (isScreenReaderText(m)) {
    if (!Array.isArray(m.audio) || m.audio.length) e.push("Pacote para leitor de tela exige audio vazio.");
    if (m.voice_info !== undefined || m.audio_playlists !== undefined) e.push("Pacote textual não pode declarar voz ou playlists.");
    if (m.compatibility.required_features.some((f: string) => ["recorded-audio-v1","voice-info-v1","mp3-audio-v1","recorded-audio-playlists-v1"].includes(f))) e.push("Pacote textual declara recurso de gravação incompatível.");
    const referenceKeys = new Set(["audio_id","audio_ids","overview_audio_id","farewell_audio_id"]);
    const pending: unknown[] = [m.routes,m.sections,m.instructions,m.navigation_texts,m.guidance_transitions];
    while (pending.length) {
      const value = pending.pop();
      if (Array.isArray(value)) { for (const child of value) pending.push(child); }
      else if (isObj(value)) for (const [key, item] of Object.entries(value)) {
        if (referenceKeys.has(key)) e.push("Pacote textual não pode conter referência de áudio: " + key);
        else if (item && typeof item === "object") pending.push(item);
      }
    }
  }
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
  ids(audio, "audio");
  // Build this invocation's descriptor index once; never retain references across revalidation.
  const audioEntries = audio.filter(isObj) as AudioEntry[];
  const audioDescriptors = new Map<string, AudioEntry | { id: string; text: string; text_hash: string }>();
  for (const entry of audioEntries) {
    if (isStr(entry.id) && !audioDescriptors.has(entry.id)) audioDescriptors.set(entry.id, entry);
  }
  if (isObj(m.audio_playlists) && Array.isArray(m.audio_playlists.entries)) {
    for (const entry of m.audio_playlists.entries) {
      if (isObj(entry) && isStr(entry.id) && !audioDescriptors.has(entry.id)
        && typeof entry.text === "string" && typeof entry.text_hash === "string" && /^[0-9a-fA-F]{64}$/.test(entry.text_hash)) {
        audioDescriptors.set(entry.id, { id: entry.id, text: entry.text, text_hash: entry.text_hash });
      }
    }
  }
  const audioRef = (reference: unknown) => typeof reference === "string" && audioDescriptors.has(reference);
  const segIds = ids(segments, "segments");
  void routeIds;

  pois.forEach((p, i) => {
    if (!isObj(p)) return;
    if (typeof p.id === "string" && p.id.trim() === "") e.push(`pois[${i}]: id vazio.`);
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
    if (r.overview_audio_id !== undefined && r.overview_audio_id !== null && !audioRef(r.overview_audio_id))
      e.push(`${w}: overview_audio_id inexistente.`);
    if (r.farewell_text !== undefined && typeof r.farewell_text !== "string") e.push(`${w}: farewell_text deve ser texto.`);
    if (r.farewell_audio_id !== undefined && (typeof r.farewell_audio_id !== "string" || !audioRef(r.farewell_audio_id)))
      e.push(`${w}: farewell_audio_id inexistente ou inválido.`);
  });

  sections.forEach((s, i) => {
    if (!isObj(s)) return;
    if (!isStr(s.title)) e.push(`sections[${i}]: título ausente.`);
    refs(s.instruction_ids, instrIds, `sections[${i}]`, "instruction_ids");
    if (s.text !== undefined && typeof s.text !== "string") e.push(`sections[${i}]: text deve ser texto.`);
    if (s.audio_id !== undefined && (typeof s.audio_id !== "string" || !audioRef(s.audio_id)))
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
    if (it.audio_id !== undefined && it.audio_id !== null && !audioRef(it.audio_id))
      e.push(`${w}: audio_id inexistente.`);
  });

  const paths = new Set<string>();
  audio.forEach((a, i) => {
    if (!isObj(a)) return;
    const w = `audio[${i}]`;
    if (!isSafeAudioPath(a.path)) e.push(`${w}: caminho de áudio inseguro ou inválido.`);
    else if (paths.has(a.path as string)) e.push(`${w}: caminho de áudio duplicado.`);
    else paths.add(a.path as string);
    const mp3 = typeof a.path === "string" && /\.mp3$/i.test(a.path);
    if (mp3 && !hasModernFeature(m as Manifest, "mp3-audio-v1")) e.push(`${w}: MP3 exige mp3-audio-v1 e min_app_version >= 0.10.0.`);
    if ((mp3 && a.mime_type !== "audio/mpeg") || (!mp3 && a.mime_type !== undefined && a.mime_type !== "audio/wav")) e.push(`${w}: mime_type incoerente com a extensão.`);
    if (typeof a.text_hash !== "string" || !/^[0-9a-fA-F]{64}$/.test(a.text_hash)) e.push(`${w}: text_hash inválido.`);
    if (a.text !== undefined && typeof a.text !== "string") e.push(`${w}: text deve ser texto.`);
    if (typeof a.sha256 !== "string" || !/^[0-9a-fA-F]{64}$/.test(a.sha256)) e.push(`${w}: sha256 inválido.`);
  });

  e.push(...audioPlaylistErrors(m.audio_playlists, audioEntries, m.compatibility));
  if (m.compatibility?.required_features?.includes(AUDIO_PLAYLISTS_FEATURE) && m.audio_playlists === undefined) e.push('recorded-audio-playlists-v1 declarado sem playlists.');
  e.push(...navigationTextErrors(m.navigation_texts, routes.filter(isObj), audioEntries, pois.filter(isObj), m.audio_playlists, { textOnly: isScreenReaderText(m) }));
  e.push(...transitionErrors(m.guidance_transitions,m as Manifest));
  if(m.guidance_transitions!==undefined&&(!m.compatibility?.required_features?.includes('guidance-transitions-v1')||compareAppVersions(m.compatibility?.min_app_version??'','0.17.0')===null||compareAppVersions(m.compatibility?.min_app_version??'','0.17.0')===-1))e.push('Transições exigem guidance-transitions-v1 e aplicativo >= 0.17.0.');
  if(m.compatibility?.required_features?.includes('guidance-transitions-v1')&&m.guidance_transitions===undefined)e.push('guidance-transitions-v1 declarado sem dados.');
  if(m.navigation_texts!==undefined&&(!m.compatibility?.required_features?.includes('navigation-texts-v1')||compareAppVersions(m.compatibility?.min_app_version??'','0.15.0')===null||compareAppVersions(m.compatibility?.min_app_version??'','0.15.0')===-1))e.push('Textos exigem navigation-texts-v1 e aplicativo >= 0.15.0.');
  if(m.compatibility?.required_features?.includes('navigation-texts-v1')&&m.navigation_texts===undefined)e.push('navigation-texts-v1 declarado sem textos.');
  e.push(...localityErrors(m.locality_navigation, pois.filter(isObj) as { id: string }[]));
  if (m.locality_navigation !== undefined && (!m.compatibility?.required_features?.includes('locality-navigation-v1') || compareAppVersions(m.compatibility?.min_app_version ?? '', '0.12.0') === null || compareAppVersions(m.compatibility?.min_app_version ?? '', '0.12.0') === -1)) e.push('Localidades exigem locality-navigation-v1 e min_app_version >= 0.12.0.');
  if (m.compatibility?.required_features?.includes('locality-navigation-v1') && m.locality_navigation === undefined) e.push('Recurso locality-navigation-v1 declarado sem dados de localidades.');
  const unitsDeclared=m.compatibility?.required_features?.includes('locality-units-v1');
  if (m.locality_navigation?.schema_version >= 2 && (!unitsDeclared || compareAppVersions(m.compatibility?.min_app_version ?? '', '0.13.0') === null || compareAppVersions(m.compatibility?.min_app_version ?? '', '0.13.0') === -1)) e.push('Unidades exigem locality-units-v1 e min_app_version >= 0.13.0.');
  if (unitsDeclared && ![2,3].includes(m.locality_navigation?.schema_version)) e.push('Recurso locality-units-v1 exige locality_navigation v2/v3.');
  const rolesDeclared=m.compatibility?.required_features?.includes('locality-roles-v1');
  if (m.locality_navigation?.schema_version === 3 && (!rolesDeclared || compareAppVersions(m.compatibility?.min_app_version ?? '', '0.14.0') === null || compareAppVersions(m.compatibility?.min_app_version ?? '', '0.14.0') === -1)) e.push('Papéis independentes exigem locality-roles-v1 e min_app_version >= 0.14.0.');
  if (rolesDeclared && m.locality_navigation?.schema_version !== 3) e.push('Recurso locality-roles-v1 exige locality_navigation v3.');
  e.push(...accessChoiceErrors(m as Manifest));
  e.push(...producerRankingErrors(m.producer_route_ranking,routes.filter(isObj) as Route[],m.compatibility));
  e.push(...departureCoverageErrors(m as Manifest));
  e.push(...phaseTimingErrors(m.navigation_phase_timing,m.compatibility,m.navigation_texts!==undefined));
  return e.length ? { ok: false, errors: e } : { ok: true, manifest: m as unknown as Manifest };
}

