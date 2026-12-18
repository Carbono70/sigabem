import { compareAppVersions, type Compatibility } from "./compatibility";
import type { AudioEntry, Manifest } from "./schema";

export const AUDIO_PLAYLISTS_FEATURE = "recorded-audio-playlists-v1";
export const AUDIO_PLAYLISTS_MIN_APP_VERSION = "0.17.1";
export const PLAYLIST_DURATION_TOLERANCE_SECONDS = 0.05;

type Extra = Record<string, unknown>;
export interface AudioPlaylistPart extends Extra {
  audio_id: string;
  separator_after: string;
}
export interface AudioPlaylistEntry extends Extra {
  id: string;
  text: string;
  text_hash: string;
  parts: AudioPlaylistPart[];
  duration_seconds: number;
}
export interface AudioPlaylists extends Extra {
  contract_version: typeof AUDIO_PLAYLISTS_FEATURE;
  schema_version: 1;
  entries: AudioPlaylistEntry[];
}
export interface LogicalAudioDescriptor {
  id: string;
  text?: string;
  text_hash: string;
}
export interface ResolvedAudioClip { id: string; blob: Blob }
export interface ResolvedAudioReference { id: string; clips: ResolvedAudioClip[] }

const object = (value: unknown): value is Record<string, unknown> =>
  typeof value === "object" && value !== null && !Array.isArray(value);
const id = (value: unknown): value is string => typeof value === "string" && value.length > 0;
const sha = (value: unknown): value is string => typeof value === "string" && /^[0-9a-fA-F]{64}$/.test(value);
const positiveDuration = (value: unknown): value is number =>
  typeof value === "number" && Number.isFinite(value) && value > 0;

/** Physical and playlist descriptors share one global, case-sensitive ID namespace. */
export function logicalAudioEntry(
  audio: readonly AudioEntry[],
  playlists: unknown,
  reference: string,
): LogicalAudioDescriptor | undefined {
  const physical = audio.find(entry => entry.id === reference);
  if (physical) return physical;
  if (!object(playlists) || !Array.isArray(playlists["entries"])) return undefined;
  const playlist = playlists["entries"].find(entry => object(entry) && entry["id"] === reference);
  if (!object(playlist) || typeof playlist["text"] !== "string" || !sha(playlist["text_hash"])) return undefined;
  return { id: reference, text: playlist["text"], text_hash: playlist["text_hash"] };
}

export function hasLogicalAudio(manifest: Manifest, reference: string | null | undefined): boolean {
  return !!reference && !!logicalAudioEntry(manifest.audio, manifest.audio_playlists, reference);
}

/** Resolve only complete references. A missing physical Blob invalidates the whole sequence. */
export function resolveAudioReference(
  manifest: Manifest,
  reference: string | null | undefined,
  audio: Record<string, Blob> | undefined,
): ResolvedAudioReference | undefined {
  if (!reference || !audio) return undefined;
  const physical = manifest.audio.find(entry => entry.id === reference);
  if (physical) {
    const blob = audio[physical.id];
    return blob ? { id: reference, clips: [{ id: physical.id, blob }] } : undefined;
  }
  const playlist = manifest.audio_playlists?.entries.find(entry => entry.id === reference);
  if (!playlist) return undefined;
  const clips: ResolvedAudioClip[] = [];
  for (const part of playlist.parts) {
    if (manifest.audio_playlists?.entries.some(entry => entry.id === part.audio_id)) return undefined;
    const clip = manifest.audio.find(entry => entry.id === part.audio_id);
    const blob = clip ? audio[clip.id] : undefined;
    if (!clip || !blob) return undefined;
    clips.push({ id: clip.id, blob });
  }
  return clips.length ? { id: reference, clips } : undefined;
}

/** Synchronous shape, namespace, composition, reference and declared-duration validation. */
export function audioPlaylistErrors(
  raw: unknown,
  audio: readonly AudioEntry[],
  compatibility: Compatibility | undefined,
): string[] {
  if (raw === undefined) return [];
  const errors: string[] = [];
  const fail = (message: string) => errors.push(`audio_playlists: ${message}`);
  if (!object(raw) || raw["contract_version"] !== AUDIO_PLAYLISTS_FEATURE || raw["schema_version"] !== 1 || !Array.isArray(raw["entries"])) {
    return ["audio_playlists: contrato inválido."];
  }
  const declared = compatibility?.required_features.includes(AUDIO_PLAYLISTS_FEATURE) === true;
  const minimum = compareAppVersions(compatibility?.min_app_version ?? "", AUDIO_PLAYLISTS_MIN_APP_VERSION);
  if (!declared || minimum === null || minimum < 0) fail(`exige ${AUDIO_PLAYLISTS_FEATURE} e min_app_version >= ${AUDIO_PLAYLISTS_MIN_APP_VERSION}.`);

  const physicalIds = new Set<string>();
  for (const clip of audio) {
    if (id(clip.id)) physicalIds.add(clip.id);
    if (typeof clip.text !== "string") fail(`clipe físico "${String(clip.id)}" exige texto.`);
    if (!positiveDuration(clip.duration_seconds)) fail(`clipe físico "${String(clip.id)}" exige duration_seconds finito maior que zero.`);
  }

  const playlistIds = new Set<string>();
  for (const [index, value] of raw["entries"].entries()) {
    if (!object(value) || !id(value["id"])) { fail(`entries[${index}] sem id válido.`); continue; }
    const playlistId = value["id"];
    if (physicalIds.has(playlistId)) fail(`ID duplicado entre clipe e playlist "${playlistId}".`);
    if (playlistIds.has(playlistId)) fail(`ID de playlist duplicado "${playlistId}".`);
    playlistIds.add(playlistId);
  }

  for (const [index, value] of raw["entries"].entries()) {
    if (!object(value)) continue;
    const where = `entries[${index}]`;
    if (typeof value["text"] !== "string") fail(`${where}: text deve ser texto.`);
    if (!sha(value["text_hash"])) fail(`${where}: text_hash inválido.`);
    if (!positiveDuration(value["duration_seconds"])) fail(`${where}: duration_seconds deve ser finito e maior que zero.`);
    if (!Array.isArray(value["parts"]) || value["parts"].length === 0) { fail(`${where}: parts deve conter ao menos um clipe físico.`); continue; }

    let duration = 0;
    let compositionValid = true;
    let textOffset = 0;
    let textMatches = true;
    for (const [partIndex, part] of value["parts"].entries()) {
      if (!object(part) || !id(part["audio_id"])) { fail(`${where}.parts[${partIndex}]: audio_id ausente.`); compositionValid = false; continue; }
      if (typeof part["separator_after"] !== "string" || !/^[ \t\r\n]*$/.test(part["separator_after"])) {
        fail(`${where}.parts[${partIndex}]: separator_after deve conter somente espaços, tabs ou quebras de linha.`);
        compositionValid = false;
      }
      if (playlistIds.has(part["audio_id"])) {
        fail(`${where}.parts[${partIndex}]: playlists não podem referenciar playlists.`);
        compositionValid = false;
        continue;
      }
      const clip = audio.find(entry => entry.id === part["audio_id"]);
      if (!clip) {
        fail(`${where}.parts[${partIndex}]: clipe físico inexistente "${part["audio_id"]}".`);
        compositionValid = false;
        continue;
      }
      if (typeof clip.text === "string" && typeof part["separator_after"] === "string") {
        // Compare exact bounded slices in the declared target; never allocate the expanded reconstruction.
        if (textMatches && typeof value["text"] === "string") {
          const clipEnd = textOffset + clip.text.length;
          const separatorEnd = clipEnd + part["separator_after"].length;
          if (clipEnd > value["text"].length || !value["text"].startsWith(clip.text, textOffset)
            || separatorEnd > value["text"].length || !value["text"].startsWith(part["separator_after"], clipEnd)) textMatches = false;
          else textOffset = separatorEnd;
        }
      } else compositionValid = false;
      if (positiveDuration(clip.duration_seconds)) duration += clip.duration_seconds;
      else compositionValid = false;
    }
    if (compositionValid && typeof value["text"] === "string" && (!textMatches || textOffset !== value["text"].length)) fail(`${where}: texto não corresponde exatamente aos clipes e separadores.`);
    if (compositionValid && positiveDuration(value["duration_seconds"])) {
      const scale = Math.max(1, Math.abs(duration), Math.abs(value["duration_seconds"]));
      // Absorb only floating-point rounding at the inclusive 0.05 s boundary (at most 1 ns).
      const roundingAllowance = Math.min(1e-9, Number.EPSILON * scale * 4);
      if (Math.abs(duration - value["duration_seconds"]) > PLAYLIST_DURATION_TOLERANCE_SECONDS + roundingAllowance) {
        fail(`${where}: duration_seconds difere da soma dos clipes em mais de 0,05 s.`);
      }
    }
  }
  return errors;
}

