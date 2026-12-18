// @vitest-environment node
import { describe, expect, it } from "vitest";
import { buildArchive } from "../lib/tactile/archive";
import { payloadForVersion, type Execution } from "../lib/tactile/contract";
import { readResults } from "../lib/tactile/results";

const execution = {
  id: "execution", mission_id: "mission", mission_revision: 1,
  segment_id: "segment", segment_rev: 1, operator_id: "operator",
  captured_at: "2026-11-07T03:06:00Z", direction: "A-B", coverage: "unknown",
  answers: { colour: "vermelha", cleanliness: "clean", extra_text: "Declaração preservada" },
  media: [{ id: "photo", kind: "detail_photo", file: "media/photo.png" },
    { id: "clip", kind: "video", file: "media/clip.webm" }],
  occurrences: [{ description: "Descrição preservada", category: "future_category", photo_ids: ["photo"] }],
};
async function archive(e: unknown) {
  const result = await buildArchive([
    { name: "results.json", blob: new Blob([JSON.stringify({ executions: [e] })]) },
    { name: "media/photo.png", blob: new Blob(["synthetic-photo"]) },
    { name: "media/clip.webm", blob: new Blob(["synthetic-video"]) },
  ], { format: "gragoata-field", schema_version: 2, module_id: "tactile", module_version: 2,
    project_id: "project", package_id: "return", kind: "results", created_at: "2026-11-07T03:06:00Z" });
  return new Uint8Array(await result.blob.arrayBuffer());
}
describe("Optional result identity and occurrence links", () => {
  it("accepts absent execution project and source package without injecting them", async () => {
    const read = readResults(await archive(execution));
    expect(read.manifest.project_id).toBe("project");
    expect(read.results.executions[0]).not.toHaveProperty("project_id");
    expect(read.results.executions[0]).not.toHaveProperty("source_package_id");
  });
  it("accepts matching project with absent source package", async () => {
    expect(readResults(await archive({ ...execution, project_id: "project" })).results.executions[0]?.project_id).toBe("project");
  });
  it.each(["other", ""])("rejects supplied divergent project %s", async project_id => {
    const bytes = await archive({ ...execution, project_id });
    expect(() => readResults(bytes)).toThrow("projeto divergente");
  });
  it("keeps both identity fields in the unchanged exporter", () => {
    const e = { ...execution, project_id: "project", source_package_id: "issued-package" } as unknown as Execution;
    expect(payloadForVersion(e, 2)).toMatchObject({ project_id: "project", source_package_id: "issued-package" });
  });
  it("preserves future category, description, text answers and photo links", async () => {
    const e = readResults(await archive(execution)).results.executions[0];
    expect(e?.occurrences?.[0]).toEqual(execution.occurrences[0]);
    expect(e?.answers).toEqual(execution.answers);
  });
  it("accepts exactly 30 distinct photo IDs", async () => {
    const photos = Array.from({ length: 30 }, (_, i) => ({ id: `p${i}`, kind: "detail_photo", file: "media/photo.png" }));
    const e = { ...execution, media: photos, occurrences: [{ description: "30 fotos", photo_ids: photos.map(p => p.id) }] };
    // Include only referenced files for this archive.
    const result = await buildArchive([{ name: "results.json", blob: new Blob([JSON.stringify({ executions: [e] })]) },
      { name: "media/photo.png", blob: new Blob(["synthetic"]) }],
      { format: "gragoata-field", schema_version: 2, module_id: "tactile", module_version: 2, project_id: "project", package_id: "return", kind: "results", created_at: "2026-11-07T03:06:00Z" });
    expect(readResults(new Uint8Array(await result.blob.arrayBuffer())).results.executions[0]?.occurrences?.[0]?.photo_ids).toHaveLength(30);
  });
  it.each([["photo", "photo"], Array.from({ length: 31 }, (_, i) => `p${i}`)])("rejects duplicate or over30 IDs", async photo_ids => {
    const bytes = await archive({ ...execution, occurrences: [{ description: "x", photo_ids }] });
    expect(() => readResults(bytes)).toThrow();
  });
  it.each(["clip", "absent"])("rejects nonphoto reference %s", async id => {
    const bytes = await archive({ ...execution, occurrences: [{ description: "x", photo_ids: [id] }] });
    expect(() => readResults(bytes)).toThrow("foto referenciada");
  });
});
