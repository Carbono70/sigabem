import { zipSync, strToU8 } from "fflate";
import type { Manifest } from "../lib/package/schema";
import { sha256Hex } from "../lib/package/importer";

/** Fictitious regression fixture; never import into application modules. */
export function syntheticManifest(): Manifest {
  const route = {
    origin: "A" as const, destination: "B" as const, status: "approved" as const, eligible: true,
    distance_m: null, distance_method: null, estimated_time_minutes: null, recommendation_reason: null,
    overview: "Roteiro sintético de validação.", conditions: [], section_ids: ["s1", "s2"],
    instruction_ids: ["i1", "i2", "i3", "i4", "i5"], segment_ids: [],
  };
  return {
    format: "campus-accessible-navigation", schema_version: 1, package_id: "synthetic-regression",
    package_version: "7", campus_id: "synthetic", source_revision: 7,
    generated_at: "2026-01-01T00:00:00Z", publication_status: "lab",
    pois: [{ id: "A", name: "Sintético A", active: null, destination: null }, { id: "B", name: "Sintético B", active: true, destination: true }, { id: "C", name: "Sintético C", active: false }],
    routes: [
      { ...route, id: "grouped", title: "Validação agrupada" },
      { ...route, id: "never-visited.deep", title: "Validação não visitada" },
      { ...route, id: "no-sections", title: "Validação sem seções", section_ids: [] },
      { ...route, id: "inactive-origin", title: "Origem inativa", origin: "C" },
      { ...route, id: "inactive-destination", title: "Destino inativo", destination: "C" },
    ],
    sections: [{ id: "s1", title: "Seção sintética um", instruction_ids: ["i1", "i2", "i3"] }, { id: "s2", title: "Seção sintética dois", instruction_ids: ["i4", "i5"] }],
    instructions: [
      { id: "i1", text: "Instrução sintética um.", confirmable: true, audio_id: "a1" },
      { id: "i2", text: "Instrução sintética dois.", confirmable: true, audio_id: "a1" },
      { id: "i3", text: "Conclusão editorial sintética.", confirmable: false },
      { id: "i4", text: "Instrução sintética quatro.", confirmable: true, audio_id: "a1" },
      { id: "i5", text: "Conclusão editorial final sintética.", confirmable: false },
    ], audio: [], segments: [],
  };
}

export async function syntheticZip() {
  // 30 seconds of silent PCM: long enough to prove interruption, not invented speech.
  const wav = new Uint8Array(44 + 8000 * 2 * 30);
  const view = new DataView(wav.buffer);
  wav.set(strToU8("RIFF"), 0); view.setUint32(4, wav.length - 8, true);
  wav.set(strToU8("WAVEfmt "), 8); view.setUint32(16, 16, true);
  view.setUint16(20, 1, true); view.setUint16(22, 1, true); view.setUint32(24, 8000, true);
  view.setUint32(28, 16000, true); view.setUint16(32, 2, true); view.setUint16(34, 16, true);
  wav.set(strToU8("data"), 36); view.setUint32(40, wav.length - 44, true);
  const m = syntheticManifest();
  m.audio = [{ id: "a1", path: "audio/silence.wav", sha256: await sha256Hex(wav), text_hash: "0".repeat(64) }];
  return zipSync({ "manifest.json": strToU8(JSON.stringify(m)), "audio/silence.wav": wav });
}
/** Fictitious rehearsal fixture: draft route marked interface_test in an interface_test package. */
export function syntheticInterfaceTestManifest(): Manifest {
  const m = syntheticManifest();
  m.publication_status = "interface_test";
  const ids = ["t1", "t2", "t3", "t4", "t5"];
  m.instructions.push(...ids.map((id, n) => ({ id, text: `Instrução sintética de ensaio ${n + 1}.`, confirmable: true })));
  m.sections.push(...ids.map((id, n) => ({ id: `ts${n + 1}`, title: `Trecho sintético ${n + 1}`, instruction_ids: [id] })));
  const base = m.routes[0]!;
  m.routes.push(
    { ...base, id: "rehearsal", title: "Ensaio sintético", distance_m: 10, distance_method: "estimated_polyline_between_linked_entrances", status: "draft", eligible: false, interface_test: true,
      recommendation_reason: "Motivo sintético informado.", section_ids: ids.map((_, n) => `ts${n + 1}`), instruction_ids: ids },
    { ...base, id: "draft-only", title: "Rascunho sintético", status: "draft", eligible: false, section_ids: ids.map((_, n) => `ts${n + 1}`), instruction_ids: ids },
    { ...base, id: "rehearsal-inactive", title: "Ensaio com origem inativa", origin: "C", status: "draft", eligible: false, interface_test: true, section_ids: [], instruction_ids: ids },
  );
  return m;
}


