import { buildResultsZip, parseResultsZip, type Observation, type PhotoRecord } from "./contract";
import * as db from "./db";

export type ExportScope = { kind: "all" } | { kind: "mission"; mission_id: string };

export function selectForExport(scope: ExportScope, obs: Observation[], photos: db.StoredPhoto[]) {
  const inScope = (m: string) => scope.kind === "all" || scope.mission_id === m;
  return { observations: obs.filter((o) => inScope(o.mission_id)), photos: photos.filter((p) => inScope(p.mission_id)) };
}

function toContractPhoto(p: db.StoredPhoto): PhotoRecord {
  // remove campos locais (mime, size) — o contrato não os contém
  const { mime: _m, size: _s, sensor_local: _l, capture_kind: _k, ...rec } = p;
  return rec;
}

export async function buildExport(projectId: string, scope: ExportScope, obs: Observation[], photos: db.StoredPhoto[]) {
  const sel = selectForExport(scope, obs, photos);
  const withBytes = [];
  for (const p of sel.photos) {
    const b = await db.getPhotoBlob(p.id);
    if (!b) throw new Error(`Arquivo da foto ${p.id} não encontrado no aparelho.`);
    withBytes.push({ record: toContractPhoto(p), bytes: new Uint8Array(await b.arrayBuffer()) });
  }
  const { zip, manifest } = await buildResultsZip({ project_id: projectId, observations: sel.observations, photos: withBytes });
  await parseResultsZip(zip); // autoverificação: hashes e referências
  const blob = new Blob([zip as BlobPart], { type: "application/zip" });
  const stamp = manifest.created_at.replace(/[:.]/g, "-").slice(0, 19);
  const filename = `gragoata-resultados-${projectId}-${scope.kind === "all" ? "todas" : scope.mission_id}-${stamp}.zip`.replace(/[^\w.-]/g, "_");
  return { blob, filename, manifest, counts: { observations: sel.observations.length, photos: sel.photos.length } };
}

export function downloadBlob(blob: Blob, filename: string) {
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 60_000);
}

export function canShareFile(blob: Blob, filename: string): File | null {
  if (typeof navigator.canShare !== "function") return null;
  const f = new File([blob], filename, { type: "application/zip" });
  try {
    return navigator.canShare({ files: [f] }) ? f : null;
  } catch {
    return null;
  }
}
