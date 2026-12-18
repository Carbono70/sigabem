import { z } from "zod";
import { telemetrySchema } from "./telemetry";
import { manifestSchema, readArchive, readJson, hash, LIMITS } from "./contract";
import { validateResult3 } from "./contract3";
const media = z
  .object({
    id: z.string().min(1),
    kind: z.enum([
      "video",
      "start_photo",
      "end_photo",
      "start_alert_photo",
      "end_alert_photo",
      "detail_photo",
    ]),
    file: z.string().startsWith("media/"),
    legibility: z.enum(["confirmed", "unconfirmed"]).optional(),
  })
  .passthrough();
export const executionSchema = z
  .object({
    id: z.string().min(1).max(180),
    mission_id: z.string().min(1).max(180),
    mission_revision: z.union([z.number().int(), z.string()]),
    segment_id: z.string().min(1).max(512),
    segment_rev: z.union([z.number().int(), z.string()]),
    operator_id: z.string().min(1),
    project_id: z.string().optional(),
    source_package_id: z.string().optional(),
    captured_at: z
      .string()
      .refine((v) => /T.*(?:Z|[+-]\d\d:\d\d)$/.test(v) && Number.isFinite(Date.parse(v))),
    coverage: z.enum(["full", "partial", "unknown"]),
    direction: z.enum(["A-B", "B-A"]),
    answers: z.record(z.string()).optional(),
    media: z.array(media).optional(),
    sensors_file: z.string().startsWith("sensors/").nullable().optional(),
    occurrences: z
      .array(
        z
          .object({
            description: z.string(),
            media_id: z.string().optional(),
            seconds: z.number().finite().nonnegative().optional(),
            first_block: z.number().int().nonnegative().optional(),
            last_block: z.number().int().nonnegative().optional(),
            category: z.string().min(1).optional(),
            photo_ids: z
              .array(z.string().min(1))
              .max(30)
              .refine((v) => new Set(v).size === v.length, "IDs de fotos repetidos")
              .optional(),
          })
          .passthrough(),
      )
      .max(1000)
      .optional(),
  })
  .passthrough();
export function readResults(bytes: Uint8Array) {
  const files = readArchive(bytes),
    manifest = manifestSchema.parse(readJson(files["manifest.json"] ?? new Uint8Array()));
  if (manifest.kind !== "results") throw Error("Não é retorno tátil");
  const names = Object.keys(files).filter((v) => v !== "manifest.json");
  if (
    names.length !== Object.keys(manifest.checksums).length ||
    names.some((n) => hash(files[n] ?? new Uint8Array()) !== manifest.checksums[n])
  )
    throw Error("Hashes/membros divergentes");
  const results = z
    .object({ executions: z.array(executionSchema).min(1).max(500) })
    .parse(readJson(files["results.json"] ?? new Uint8Array()));
  if (manifest.module_version >= 2 && results.executions.length !== 1)
    throw Error("Perfil 2 exige um ZIP por execução");
  const refs = new Set(["results.json"]);
  for (const e of results.executions) {
    const fields3 = manifest.module_version === 3 ? validateResult3(e) : null;
    if (
      manifest.module_version >= 2 &&
      e.project_id !== undefined && e.project_id !== manifest.project_id
    )
      throw Error("Identidade de projeto divergente");
    const ids = new Set<string>();
    for (const m of e.media ?? []) {
      if (ids.has(m.id)) throw Error("Mídia ID repetido");
      ids.add(m.id);
      if (!files[m.file]) throw Error("Mídia ausente");
      if (m.kind !== "video" && (files[m.file]?.length ?? 0) > LIMITS.photo)
        throw Error("Foto excede 32 MiB");
      refs.add(m.file);
    }
    for (const o of e.occurrences ?? []) {
      if (o.media_id && !ids.has(o.media_id)) throw Error("Ocorrência sem mídia referenciada");
      for (const photo of o.photo_ids ?? [])
        if (!(e.media ?? []).some((m) => m.id === photo && m.kind !== "video"))
          throw Error("Ocorrência sem foto referenciada");
      if (o.first_block !== undefined && o.last_block !== undefined && o.last_block < o.first_block)
        throw Error("Índices de ocorrência inválidos");
    }
    if (e.sensors_file) {
      const b = files[e.sensors_file];
      if (!b || b.length > 16 * 1024 * 1024) throw Error("Sensores ausentes/grandes");
      const s = readJson(b) as { execution_id?: string };
      if (manifest.module_version >= 2) telemetrySchema.parse(s);
      if (fields3) {
        const telemetry = s as { samples?: Record<string, unknown>[]; events?: Record<string, unknown>[] };
        for (const sample of [...(telemetry.samples ?? []), ...(telemetry.events ?? [])]) {
          const hasId = sample["media_id"] !== undefined, hasTime = sample["media_t_ms"] !== undefined;
          if (hasId !== hasTime) throw Error("Par mídia/tempo incompleto");
          if (hasId) {
            const take = fields3.recordings.find(r => r.media_id === sample["media_id"]);
            const time = sample["media_t_ms"];
            if (!take || typeof time !== "number" || time < 0 || time > take.duration_ms) throw Error("Sensor fora da duração");
          }
        }
      }
      if (s.execution_id !== e.id) throw Error("Sensores de outra execução");
      refs.add(e.sensors_file);
    }
  }
  if (names.some((n) => !refs.has(n))) throw Error("Arquivo sem referência no retorno");
  return { manifest, results, files };
}

