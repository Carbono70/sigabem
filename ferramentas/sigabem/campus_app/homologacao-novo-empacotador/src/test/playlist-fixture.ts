import { strToU8, zipSync } from "fflate";
import { sha256Hex } from "../lib/package/importer";
import type { Manifest } from "../lib/package/schema";
import { syntheticManifest } from "./navigation-fixture";

/** Small fictitious clips for contract tests only; no speech or editorial approval. */
export const encode = (text: string) => new TextEncoder().encode(text);
export const hashText = (text: string) => sha256Hex(encode(text));
export function wav() {
  const bytes = new Uint8Array(44);
  bytes.set(strToU8("RIFF"), 0);
  bytes.set(strToU8("WAVEfmt "), 8);
  return bytes;
}

export async function playlistFixture(): Promise<Manifest> {
  const m = syntheticManifest();
  m.instructions.forEach(instruction => { delete instruction.audio_id; });
  const physical = [
    { id: "clip-a", path: "audio/a.wav", text: "Alpha", duration_seconds: 30, bytes: wav() },
    { id: "clip-b", path: "audio/b.wav", text: "Beta", duration_seconds: 29.9, bytes: wav() },
  ];
  m.audio = await Promise.all(physical.map(async clip => ({
    id: clip.id, path: clip.path, text: clip.text, text_hash: await hashText(clip.text),
    sha256: await sha256Hex(clip.bytes), duration_seconds: clip.duration_seconds, synthesis: { fixture: "synthetic" },
  })));
  const text = "Alpha\n\tBeta  Alpha";
  m.audio_playlists = { contract_version: "recorded-audio-playlists-v1", schema_version: 1, entries: [{
    id: "playlist-main", text, text_hash: await hashText(text), duration_seconds: 89.9,
    parts: [
      { audio_id: "clip-a", separator_after: "\n\t" },
      { audio_id: "clip-b", separator_after: "  " },
      { audio_id: "clip-a", separator_after: "" },
    ],
  }] };
  m.compatibility = { app_id: "sigabem", min_app_version: "0.17.1", required_features: ["recorded-audio-playlists-v1"] };
  m.instructions[0]!.audio_id = "playlist-main";
  m.sections[0]!.audio_id = "playlist-main";
  m.routes[0]!.overview_audio_id = "playlist-main";
  m.routes[0]!.farewell_audio_id = "playlist-main";
  return m;
}

export async function playlistZip(m: Manifest) {
  return zipSync({
    "manifest.json": encode(JSON.stringify(m)),
    "audio/a.wav": wav(), "audio/b.wav": wav(),
  });
}

