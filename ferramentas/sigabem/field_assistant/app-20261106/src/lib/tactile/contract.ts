import { z } from "zod";
import { collectionSchema, locatorSchema, contactSchema, validateCoordinated } from "./coordinated";
import { validateMission3, type Result3Fields } from "./contract3";
import { unzipSync, strFromU8 } from "fflate";
import { sha256 } from "@noble/hashes/sha2.js";
import { bytesToHex } from "@noble/hashes/utils.js";
import { isSafeZipName, stableStringify } from "../contract";
export const LIMITS = {
  zip: 200 * 1024 * 1024,
  expanded: 256 * 1024 * 1024,
  entries: 4000,
  photo: 32 * 1024 * 1024,
  pixels: 36_000_000,
};
const id = z
  .string()
  .min(1)
  .max(180)
  .regex(/^[A-Za-z0-9_.:-]+$/);
const sid = z.string().min(1).max(512);
const iso = z
  .string()
  .refine(
    (v) => /T.*(?:Z|[+-]\d\d:\d\d)$/.test(v) && Number.isFinite(Date.parse(v)),
    "Data ISO com fuso obrigatória",
  );
const rev = z.union([z.string().min(1), z.number().int().nonnegative()]);
const coord = z.tuple([
  z.number().finite().min(-180).max(180),
  z.number().finite().min(-90).max(90),
]);
export const segmentSchema = z
  .object({
    id: sid,
    rev,
    number: z.union([z.string(), z.number()]),
    geometry: z.object({ type: z.literal("LineString"), coordinates: z.array(coord).min(2) }),
    attributes: z.record(z.unknown()),
  })
  .passthrough();
const guide = z.object({
  file: z.string().startsWith("guides/"),
  extent: z
    .tuple([z.number().finite(), z.number().finite(), z.number().finite(), z.number().finite()])
    .refine(([w, s, e, n]) => w < e && s < n && w >= -180 && e <= 180 && s >= -90 && n <= 90),
  projection: z.literal("EPSG:4326"),
});
export const requestsSchema = z.object({
  start_context_photo: z.boolean(),
  end_context_photo: z.boolean(),
  start_alert_photo: z.boolean(),
  end_alert_photo: z.boolean(),
  occurrence_photos: z.boolean(),
  video: z.boolean(),
  wetness: z.boolean(),
  tile_dimension: z.boolean(),
  sensors: z.object({
    gps: z.boolean(),
    compass: z.boolean(),
    inclination: z.boolean(),
    altitude: z.boolean(),
    steps: z.boolean(),
    pace: z.boolean(),
  }),
});
export const missionSchema = z
  .object({
    id,
    project_id: id,
    base_id: id,
    map_revision: rev,
    revision: rev,
    status: z.literal("issued"),
    package_id: id.optional(),
    issued_at: iso,
    created_at: iso,
    updated_at: iso,
    title: z.string(),
    campaign: z.string(),
    operator: z.object({ id, name: z.string() }),
    instructions: z.string(),
    tile_cm: z.number().positive().nullable(),
    segments: z.array(segmentSchema).min(1).max(100),
    contexts: z.record(
      z
        .object({
          start_description: z.string(),
          end_description: z.string(),
          context: z.string(),
          direction: z.enum(["A-B", "B-A"]),
        })
        .passthrough(),
    ),
    checks: z.array(z.unknown()),
    profile_version: rev,
    profile: z
      .object({ required_media: z.union([z.record(z.boolean()), z.array(z.string())]).optional() })
      .passthrough(),
    module_version: z.union([z.literal(2), z.literal(3)]).optional(),
    collection: collectionSchema.optional(),
    locator: locatorSchema.optional(),
    collection_requests: requestsSchema.optional(),
    segment_guides: z.record(z.object({ overview: guide, detail: guide })).optional(),
    return_contact: contactSchema.optional(),
    capture_parameters: z
      .object({
        gps_tolerance_m: z.number().min(1).max(500).optional(),
        gps_max_accuracy_m: z.number().min(1).max(500).optional(),
        gps_max_age_ms: z.number().min(1000).max(120000).optional(),
        pace_min_interval_ms: z.number().min(5000).max(120000).optional(),
      })
      .optional(),
  })
  .passthrough();
export const manifestSchema = z.object({
  format: z.literal("gragoata-field"),
  schema_version: z.literal(2),
  module_id: z.literal("tactile"),
  module_version: z.union([z.literal(1), z.literal(2), z.literal(3)]),
  project_id: id,
  package_id: id,
  kind: z.enum(["missions", "results", "review"]),
  created_at: iso,
  checksums: z.record(z.string().regex(/^[a-f0-9]{64}$/)),
});
export type Manifest = z.infer<typeof manifestSchema>;
export type Mission = z.infer<typeof missionSchema>;
export type Segment = z.infer<typeof segmentSchema>;
export type Requests = z.infer<typeof requestsSchema>;
export type Media = {
  id: string;
  kind:
    | "video"
    | "start_photo"
    | "end_photo"
    | "start_alert_photo"
    | "end_alert_photo"
    | "detail_photo";
  file: string;
  endpoint: "A" | "B" | null;
  purpose: "context" | "alert" | "occurrence" | "video";
  origin: "app" | "file" | "native_camera";
  legibility: "confirmed" | "unconfirmed";
  media_sync: "monotonic" | "unknown";
  captured_at?: string;
  duration_s?: number;
  width?: number;
  height?: number;
  fps?: number;
  codec?: string;
  rotation_deg?: number;
  gps?: { latitude: number; longitude: number; accuracy_m: number | null };
  direction_deg?: number | null;
  north_reference?: "true" | "magnetic" | "unknown";
  direction_source?: string;
};
export type Missing = { request: string; endpoint: "A" | "B" | null; reason: string };
export type Execution = {
  id: string;
  mission_id: string;
  mission_revision: string | number;
  segment_id: string;
  segment_rev: string | number;
  operator_id: string;
  project_id: string;
  source_package_id: string;
  captured_at: string;
  coverage: "full" | "partial" | "unknown";
  direction: "A-B" | "B-A";
  answers: Record<string, string>;
  measurements: Record<
    string,
    { value: number; uncertainty: number; unit: string; method: string }
  >;
  counts: null | { direcional: number; alerta: number; indeterminado: number };
  note: string;
  media: Media[];
  occurrences: {
    description: string;
    media_id?: string;
    seconds?: number;
    first_block?: number;
    last_block?: number;
    category?: string;
    photo_ids?: string[];
  }[];
  sensors_file: string | null;
  missing_evidence: Missing[];
  supersedes_id?: string;
  capture_mode?: Result3Fields["capture_mode"];
  traversal_mode?: Result3Fields["traversal_mode"];
  recordings?: Result3Fields["recordings"];
  segment_results?: Result3Fields["segment_results"];
};
export type Parsed = {
  manifest: Manifest;
  missions: Mission[];
  files: Record<string, Uint8Array>;
  digest: string;
};
export function hash(bytes: Uint8Array) {
  return bytesToHex(sha256(bytes));
}
export async function hashBlob(blob: Blob, signal?: AbortSignal) {
  const h = sha256.create();
  for (let offset = 0; offset < blob.size; offset += 1024 * 1024) {
    signal?.throwIfAborted();
    h.update(new Uint8Array(await blob.slice(offset, offset + 1024 * 1024).arrayBuffer()));
  }
  return bytesToHex(h.digest());
}
/** Recursive JSON reader detects repeated keys before JSON.parse can discard them. */
export function readJson(bytes: Uint8Array): unknown {
  const text = strFromU8(bytes);
  let i = 0;
  const ws = () => {
    while (/\s/.test(text[i] ?? "x")) i++;
  };
  const string = () => {
    const start = i++;
    while (i < text.length) {
      if (text[i] === "\\") {
        i += 2;
        continue;
      }
      if (text[i++] === '"') return JSON.parse(text.slice(start, i)) as string;
    }
    throw Error("JSON truncado");
  };
  const value = (): unknown => {
    ws();
    if (text[i] === '"') return string();
    if (text[i] === "{") {
      i++;
      const out: Record<string, unknown> = Object.create(null);
      const keys = new Set<string>();
      ws();
      if (text[i] === "}") {
        i++;
        return out;
      }
      for (;;) {
        ws();
        if (text[i] !== '"') throw Error("JSON inválido");
        const key = string();
        if (keys.has(key)) throw Error("JSON com chave repetida: " + key);
        keys.add(key);
        ws();
        if (text[i++] !== ":") throw Error("JSON inválido");
        out[key] = value();
        ws();
        const c = text[i++];
        if (c === "}") return out;
        if (c !== ",") throw Error("JSON inválido");
      }
    }
    if (text[i] === "[") {
      i++;
      const out: unknown[] = [];
      ws();
      if (text[i] === "]") {
        i++;
        return out;
      }
      for (;;) {
        out.push(value());
        ws();
        const c = text[i++];
        if (c === "]") return out;
        if (c !== ",") throw Error("JSON inválido");
      }
    }
    const m = /^(?:true|false|null|-?(?:0|[1-9]\d*)(?:\.\d+)?(?:[eE][+-]?\d+)?)/.exec(
      text.slice(i),
    );
    if (!m) throw Error("JSON inválido");
    i += m[0].length;
    const v = JSON.parse(m[0]);
    if (typeof v === "number" && !Number.isFinite(v)) throw Error("Número não finito");
    return v;
  };
  const out = value();
  ws();
  if (i !== text.length) throw Error("JSON inválido");
  return out;
}
/** Inspect central directory before inflate: reject encrypted members, links, duplicates and ZIP bombs. */
export function readArchive(bytes: Uint8Array) {
  if (bytes.length > LIMITS.zip)
    throw Error("ZIP excede 200 MiB; originais preservados. Multipartes não habilitado.");
  const d = new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength);
  let end = -1;
  for (let i = bytes.length - 22; i >= Math.max(0, bytes.length - 65557); i--)
    if (d.getUint32(i, true) === 0x06054b50) {
      end = i;
      break;
    }
  if (end < 0 || d.getUint16(end + 4, true) || d.getUint16(end + 6, true))
    throw Error("ZIP inválido ou multipartes");
  const count = d.getUint16(end + 10, true);
  let p = d.getUint32(end + 16, true),
    total = 0;
  const names = new Set<string>();
  if (count > LIMITS.entries + 1) throw Error("Mais de 4.000 arquivos");
  for (let n = 0; n < count; n++) {
    if (p + 46 > bytes.length || d.getUint32(p, true) !== 0x02014b50)
      throw Error("Diretório ZIP inválido");
    const flags = d.getUint16(p + 8, true),
      method = d.getUint16(p + 10, true),
      size = d.getUint32(p + 24, true),
      nl = d.getUint16(p + 28, true),
      el = d.getUint16(p + 30, true),
      cl = d.getUint16(p + 32, true);
    const name = strFromU8(bytes.subarray(p + 46, p + 46 + nl));
    const mode = d.getUint32(p + 38, true) >>> 16;
    if (
      flags & 1 ||
      ![0, 8].includes(method) ||
      (mode & 0xf000) === 0xa000 ||
      !isSafeZipName(name) ||
      name.endsWith("/") ||
      name.split("/").some((v) => !v) ||
      names.has(name)
    )
      throw Error("Membro ZIP inseguro, repetido ou não suportado: " + name);
    names.add(name);
    total += size;
    if (total > LIMITS.expanded) throw Error("Expandido excede 256 MiB");
    p += 46 + nl + el + cl;
  }
  const files = unzipSync(bytes);
  if (Object.keys(files).length !== names.size) throw Error("Membros ZIP divergentes");
  return files;
}
export function detectEnvelope(bytes: Uint8Array) {
  const files = readArchive(bytes);
  if (!files["manifest.json"]) throw Error("Manifesto ausente");
  return { files, manifest: readJson(files["manifest.json"]) as Record<string, unknown> };
}
export function requests(m: Mission): Requests {
  if (m.collection) {
    const c = m.collection;
    return {
      start_context_photo: c.media.start_photo,
      end_context_photo: c.media.end_photo,
      start_alert_photo: c.media.start_alert_photo,
      end_alert_photo: c.media.end_alert_photo,
      occurrence_photos: c.media.detail_photo,
      video: c.media.video,
      wetness: c.answers.wetness,
      tile_dimension: false,
      sensors: {
        gps: c.sensors.gps_endpoints || c.sensors.gps_track,
        compass: c.sensors.compass,
        inclination: c.sensors.orientation,
        altitude: c.sensors.altitude,
        steps: c.sensors.steps,
        pace: c.sensors.pace,
      },
    };
  }
  const required = m.profile.required_media;
  const has = (k: string) => (Array.isArray(required) ? required.includes(k) : !!required?.[k]);
  return (
    m.collection_requests ?? {
      start_context_photo: has("start_photo"),
      end_context_photo: has("end_photo"),
      start_alert_photo: false,
      end_alert_photo: false,
      occurrence_photos: false,
      video: has("video"),
      wetness: true,
      tile_dimension: true,
      sensors: {
        gps: false,
        compass: false,
        inclination: false,
        altitude: false,
        steps: false,
        pace: false,
      },
    }
  );
}
export function endpoints(m: Mission, s: Segment) {
  const context = m.contexts[s.id];
  if (!context) throw Error("Contexto ausente");
  const start = context.direction === "B-A" ? "B" : "A";
  return {
    start,
    end: start === "A" ? "B" : "A",
    startDescription: start === "A" ? context.start_description : context.end_description,
    endDescription: start === "A" ? context.end_description : context.start_description,
  } as const;
}
function png(bytes: Uint8Array) {
  const signature = [137, 80, 78, 71, 13, 10, 26, 10];
  if (bytes.length < 45 || signature.some((v, i) => bytes[i] !== v))
    throw Error("Guia não é PNG válido");
  const view = new DataView(bytes.buffer, bytes.byteOffset, bytes.length);
  let offset = 8,
    header = false,
    data = false,
    end = false;
  while (offset + 12 <= bytes.length) {
    const size = view.getUint32(offset),
      type = strFromU8(bytes.subarray(offset + 4, offset + 8));
    if (offset + 12 + size > bytes.length) throw Error("PNG truncado");
    let crc = 0xffffffff;
    for (const v of bytes.subarray(offset + 4, offset + 8 + size)) {
      crc ^= v;
      for (let i = 0; i < 8; i++) crc = (crc >>> 1) ^ (crc & 1 ? 0xedb88320 : 0);
    }
    if ((crc ^ 0xffffffff) >>> 0 !== view.getUint32(offset + 8 + size))
      throw Error("PNG CRC inválido");
    if (!header) {
      if (type !== "IHDR" || size !== 13) throw Error("PNG sem IHDR");
      const width = view.getUint32(offset + 8),
        height = view.getUint32(offset + 12);
      if (!width || !height || width * height > LIMITS.pixels)
        throw Error("Dimensões PNG inválidas");
      header = true;
    } else if (type === "IHDR") throw Error("PNG IHDR repetido");
    if (type === "IDAT") data = true;
    if (type === "IEND") {
      if (size !== 0 || !data || offset + 12 !== bytes.length) throw Error("PNG inválido");
      end = true;
      break;
    }
    offset += 12 + size;
  }
  if (!end) throw Error("PNG sem término");
}
export async function parsePackage(bytes: Uint8Array, signal?: AbortSignal): Promise<Parsed> {
  signal?.throwIfAborted();
  const { files, manifest: raw } = detectEnvelope(bytes);
  const manifest = manifestSchema.parse(raw);
  if (manifest.kind !== "missions") throw Error("Selecione um pacote de missões, não resultados");
  const members = Object.keys(files).filter((n) => n !== "manifest.json");
  if (
    stableStringify([...members].sort()) !== stableStringify(Object.keys(manifest.checksums).sort())
  )
    throw Error("Lista de hashes não corresponde aos membros");
  for (const name of members) {
    signal?.throwIfAborted();
    if (hash(files[name] ?? new Uint8Array()) !== manifest.checksums[name])
      throw Error("Hash inválido: " + name);
  }
  if (!files["missions.json"] || !files["map.geojson"]) throw Error("Missões/mapa ausentes");
  const rawMissions = readJson(files["missions.json"]);
  if (manifest.module_version !== 3 && Array.isArray(rawMissions) && rawMissions.some(m => m?.module_version === 3)) throw Error("Downgrade de perfil inválido");
  if (manifest.module_version === 3) {
    const missions3 = z.array(z.unknown()).min(1).max(1000).parse(rawMissions).map(validateMission3);
    // Reuse the unchanged v2 base/map/index validator through an in-memory projection.
    const projectedFiles = { ...files };
    const projected = missions3.map(m => {
      const segment = m.segments[0]; if (!segment) throw Error("Segmento ausente");
      const l = m.locators[0]; if (!l) throw Error("Locator ausente");
      const { step_index: _step, segment_id: _id, ...locator } = l;
      for (const mode of ["overview", "detail"] as const) {
        const name = `guides/${m.id}-${mode}.png`;
        projectedFiles[name] = files[l[`${mode}_file`]] ?? new Uint8Array();
        locator[`${mode}_file`] = name;
      }
      for (const loc of m.locators) for (const mode of ["overview", "detail"] as const) {
        const bytes = files[loc[`${mode}_file`]];
        if (!bytes || bytes.length > 4 * 1024 * 1024) throw Error("Guia da etapa ausente/grande");
        png(bytes); const v = new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength);
        if (v.getUint32(16) * v.getUint32(20) > 2_000_000) throw Error("Guia excede 2 MP");
        delete projectedFiles[loc[`${mode}_file`]];
      }
      return { ...m, module_version: 2, segments: [segment], contexts: { [segment.id]: m.contexts[segment.id] }, locator };
    });
    validateCoordinated(manifest, projected, readJson(files["bundle.json"] ?? new Uint8Array()), readJson(files["base.json"] ?? new Uint8Array()), readJson(files["map.geojson"]), projectedFiles, png);
    const base = readJson(files["base.json"] ?? new Uint8Array()) as { segments: unknown[] };
    for (const m of missions3) for (const s of m.segments) if (!base.segments.some(value => stableStringify(value) === stableStringify(s))) throw Error("Segmento diverge do snapshot");
    const missions = missions3.map(m => missionSchema.parse(m));
    return { manifest, missions, files, digest: hash(bytes) };
  }
  if (manifest.module_version === 2) {
    for (const n of ["bundle.json", "base.json", "map.geojson", "missions.json"])
      if (!files[n] || (files[n]?.length ?? 0) > 32 * 1024 * 1024)
        throw Error("Pacote sem base/índice ou excede 32 MiB");
    const missions = validateCoordinated(
      manifest,
      rawMissions,
      readJson(files["bundle.json"] ?? new Uint8Array()),
      readJson(files["base.json"] ?? new Uint8Array()),
      readJson(files["map.geojson"]),
      files,
      png,
    ).map((m) => missionSchema.parse(m));
    return { manifest, missions, files, digest: hash(bytes) };
  }
  const missions = z.array(missionSchema).min(1).max(500).parse(rawMissions);
  const map = z
    .object({ type: z.literal("FeatureCollection"), features: z.array(z.unknown()) })
    .parse(readJson(files["map.geojson"]));
  for (const f of map.features) {
    const feature = f as { geometry?: { coordinates?: unknown } };
    const walk = (c: unknown): void => {
      if (!Array.isArray(c)) return;
      if (typeof c[0] === "number") {
        coord.parse(c.slice(0, 2));
        return;
      }
      c.forEach(walk);
    };
    walk(feature.geometry?.coordinates);
  }
  const refs = new Set(["missions.json", "map.geojson"]);
  const seen = new Set<string>();
  for (const m of missions) {
    if (m.project_id !== manifest.project_id || m.package_id !== manifest.package_id)
      throw Error("Identidade do pacote divergente");
    const key = stableStringify([m.id, m.revision]);
    if (seen.has(key)) throw Error("Missão duplicada no pacote");
    seen.add(key);

    const segIds = new Set<string>();
    for (const s of m.segments) {
      if (segIds.has(s.id)) throw Error("Segmento repetido");
      segIds.add(s.id);
      if (!m.contexts[s.id]) throw Error("Contexto ausente");
      const guides = m.segment_guides?.[s.id];

      if (guides)
        for (const g of [guides.overview, guides.detail]) {
          if (!files[g.file]) throw Error("Guia ausente: " + g.file);
          png(files[g.file] ?? new Uint8Array());
          refs.add(g.file);
        }
    }
  }
  if (members.some((n) => !refs.has(n))) throw Error("Arquivo sem referência");
  return { manifest, missions, files, digest: hash(bytes) };
}
export function payloadForVersion(e: Execution, version: 1 | 2 | 3) {
  if (version === 3) return e;
  if (version === 2) {
    const answers = { ...e.answers };
    for (const label of ["start", "end"] as const) {
      const point =
        label === "start" ? (e.direction === "A-B" ? "A" : "B") : e.direction === "A-B" ? "B" : "A";
      answers[`${label}_alert`] =
        answers[`${label}_alert`] ?? answers[`alert_${point}`] ?? "unknown";
    }
    delete answers["alert_A"];
    delete answers["alert_B"];
    return {
      ...e,
      answers,
      media: e.media.map((v) =>
        v.purpose === "alert"
          ? {
              ...v,
              kind:
                v.endpoint === (e.direction === "A-B" ? "A" : "B")
                  ? "start_alert_photo"
                  : "end_alert_photo",
            }
          : v,
      ),
    };
  }
  const answers = { ...e.answers };
  if (answers["wetness"] === "mixed") {
    answers["wetness"] = "unknown";
    answers["wetness_detail"] = "mixed";
  }
  return { ...e, answers };
}
export function pendingEvidence(m: Mission, e: Execution): Missing[] {
  const r = requests(m);
  const s = m.segments.find((s) => s.id === e.segment_id);
  if (!s) throw Error("Segmento fora da missão");
  const ep = endpoints(m, s);
  const missing: Missing[] = [];
  const add = (request: string, endpoint: "A" | "B" | null, ok: boolean) => {
    if (!ok)
      missing.push({
        request,
        endpoint,
        reason:
          e.missing_evidence.find((v) => v.request === request && v.endpoint === endpoint)
            ?.reason || "Não obtida; motivo não informado",
      });
  };
  for (const [label, point] of [
    ["start", ep.start],
    ["end", ep.end],
  ] as const) {
    if (r[`${label}_context_photo`])
      add(
        `${label}_context_photo`,
        point,
        e.media.some(
          (v) => v.endpoint === point && v.purpose === "context" && v.legibility === "confirmed",
        ),
      );
    const alert = e.answers[`${label}_alert`] ?? e.answers[`alert_${point}`];
    if (r[`${label}_alert_photo`] && alert !== "absent")
      add(
        `${label}_alert_photo`,
        point,
        alert === "present" &&
          e.media.some(
            (v) => v.endpoint === point && v.purpose === "alert" && v.legibility === "confirmed",
          ),
      );
  }
  if (r.video)
    add(
      "video",
      null,
      e.media.some((v) => v.kind === "video" && v.legibility === "confirmed"),
    );
  if (r["wetness"])
    add("wetness", null, !!e.answers["wetness"] && e.answers["wetness"] !== "unknown");
  if (r["tile_dimension"])
    add("tile_dimension", null, !!m.tile_cm || !!e.measurements["tile_dimension"]);
  if (r.occurrence_photos)
    for (const [i, o] of e.occurrences.entries())
      add(
        `occurrence_photo_${i}`,
        null,
        e.media.some((v) => (v.id === o.media_id || o.photo_ids?.includes(v.id)) && v.kind !== "video" && v.legibility === "confirmed"),
      );
  return missing;
}

