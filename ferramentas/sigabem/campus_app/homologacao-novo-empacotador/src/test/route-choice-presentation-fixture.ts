import type { Manifest } from "../lib/package/schema";
import { syntheticManifest } from "./navigation-fixture";

/** Eight fictitious routes: two locality aliases for each of four physical paths. */
export function sharedPathManifest(): Manifest {
  const m = syntheticManifest();
  const base = m.routes[0]!;
  m.pois = [
    { id: "N", name: "Bloco N fictício", active: true, destination: true },
    { id: "P", name: "Praça fictícia", active: true, destination: true },
  ];
  m.segments = Array.from({ length: 4 }, (_, path) => ({
    id: `segment-${path}`, piso_tatil: true, tatil_interrupcoes: false,
    escada: false, rampa: false, vehicle_crossing: false, vehicle_shared_circulation: false,
  }));
  m.routes = [];
  m.instructions = [];
  m.sections = [];
  for (let path = 0; path < 4; path += 1) {
    for (let alias = 0; alias < 2; alias += 1) {
      const id = `path-${path}-alias-${alias}`;
      const instructionId = `instruction-${id}`;
      const sectionId = `section-${id}`;
      m.instructions.push({ id: instructionId, text: `Instrução fictícia do caminho ${path}.`, confirmable: true, section_id: sectionId, segment_id: `segment-${path}` });
      m.sections.push({ id: sectionId, title: `Trecho fictício ${path}`, instruction_ids: [instructionId], text: `Texto do trecho ${path}.` });
      m.routes.push({
        ...base, id, origin: "N", destination: "P",
        title: `${alias ? "SPA fictício" : "Bloco N fictício"} → Praça fictícia · opção ${path}`,
        overview: `Visão geral fictícia do caminho ${path}.`,
        status: "approved", eligible: true, interface_test: false,
        distance_m: 100 + path * 100, distance_method: "measured", recommendation_reason: null,
        instruction_ids: [instructionId], section_ids: [sectionId], segment_ids: [`segment-${path}`],
        oriented_path: [{ segment_id: `segment-${path}`, direction: "forward" }],
        source_request: { origin_locality_id: alias ? "spa" : "bloco-n" },
      });
    }
  }
  return m;
}
