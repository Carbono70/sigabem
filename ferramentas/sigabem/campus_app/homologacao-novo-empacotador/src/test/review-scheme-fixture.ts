// Compact contractual fixture derived from the real Empacotador proposal example
// (status proposal_example_not_a_distribution): test-only, never shipped as a default map.
import { strToU8 } from "fflate";
import type { Manifest } from "../lib/package/schema";
import { sha256Hex } from "../lib/package/importer";
import { syntheticManifest } from "./navigation-fixture";

/** Adds real segment ids to the synthetic manifest so a scheme can reference them coherently. */
export function schemeManifest(): Manifest {
  const m = syntheticManifest();
  m.instructions.forEach(i => { delete i.audio_id; }); // synthetic manifest has no audio entries
  m.segments = [{ id: "seg-1" }, { id: "seg-2" }, { id: "seg-3" }];
  const route = m.routes.find(r => r.id === "grouped")!;
  route.segment_ids = ["seg-1", "seg-2", "seg-3"];
  m.instructions = m.instructions.map((i, n) => { const seg = ["seg-1", "seg-1", "seg-2", "seg-2", "seg-3"][n]; return seg ? { ...i, segment_id: seg } : i; });
  return m;
}

/** Valid scheme for route "grouped" of schemeManifest(); mirrors the real proposal's field names. */
export function schemeJson(m: Manifest): Record<string, unknown> {
  return {
    schema_version: 1,
    scheme_id: "grouped-review",
    scheme_version: "proposal-1",
    source: { package_id: m.package_id, package_version: m.package_version, campus_id: m.campus_id, source_revision: m.source_revision },
    source_bundle_sha256: "0".repeat(64),
    route_id: "grouped",
    coordinate_system: { id: "EPSG:4326", axis_order: ["longitude", "latitude"] },
    extent: [-43.1336, -22.8991, -43.1327, -22.8986],
    orientation: { north: "up", normalization_origin: "top-left", route_direction: "A -> B" },
    grid: { columns: 8, rows: 8, column_labels: "A-H", row_labels: "1-8", fixed: true },
    segments: [
      { segment_id: "seg-1", number: 143, forward: true, start_node_id: "n1", end_node_id: "n2",
        original_geometry: { type: "LineString", coordinates: [[-43.1332, -22.899], [-43.1331, -22.899]] },
        oriented_geometry: { type: "LineString", coordinates: [[-43.1332, -22.899], [-43.1331, -22.899]] },
        normalized_geometry: [[0.1, 0.9], [0.4, 0.6]], ramp: false, slope_direction: null, alert_surface: false },
      { segment_id: "seg-2", number: 141, forward: true, start_node_id: "n2", end_node_id: "n3",
        original_geometry: { type: "LineString", coordinates: [[-43.1331, -22.899], [-43.133, -22.8988]] },
        oriented_geometry: { type: "LineString", coordinates: [[-43.1331, -22.899], [-43.133, -22.8988]] },
        normalized_geometry: [[0.4, 0.6], [0.7, 0.3]], ramp: true, slope_direction: "forward", alert_surface: false },
      { segment_id: "seg-3", number: 140, forward: false, start_node_id: "n3", end_node_id: "n4",
        original_geometry: { type: "LineString", coordinates: [[-43.133, -22.8988], [-43.1328, -22.8987]] },
        oriented_geometry: { type: "LineString", coordinates: [[-43.1328, -22.8987], [-43.133, -22.8988]] },
        normalized_geometry: [[0.7, 0.3], [0.9, 0.1]], ramp: false, slope_direction: null, alert_surface: true },
    ],
    sections: [
      { id: "s1", title: "Seção sintética um", instruction_ids: ["i1", "i2", "i3"] },
      { id: "s2", title: "Seção sintética dois", instruction_ids: ["i4", "i5"] },
    ],
    instructions: m.instructions.map(i => ({ id: i.id, text: i.text, section_id: i.id <= "i3" ? "s1" : "s2", segment_id: i.segment_id, confirmable: i.confirmable })),
    description: { origin: "Sintético A", destination: "Sintético B", ordered_segment_numbers: [143, 141, 140], route_text: "Texto sintético.", notes: "Fixture de contrato." },
    audio_refs: [],
  };
}

/** Builds manifest + review files (index + scheme) with real hashes, ready to zip in tests. */
export async function schemeFiles(m: Manifest = schemeManifest()) {
  const scheme = schemeJson(m);
  const schemeBytes = strToU8(JSON.stringify(scheme));
  const schemeSha = await sha256Hex(schemeBytes);
  const index = { schema_version: 1, schemes: [{ route_id: "grouped", scheme_id: "grouped-review", scheme_version: "proposal-1", path: "review/grouped.json", sha256: schemeSha }] };
  const indexBytes = strToU8(JSON.stringify(index));
  const indexSha = await sha256Hex(indexBytes);
  (m as { review_resources?: unknown }).review_resources = {
    schema_version: 1,
    capabilities: ["review-scheme-v1", "review-location-v1"],
    index_path: "review/index.json",
    index_sha256: indexSha,
  };
  return { manifest: m, scheme, schemeBytes, schemeSha, indexBytes, indexSha, files: { "review/index.json": indexBytes, "review/grouped.json": schemeBytes } as Record<string, Uint8Array> };
}

