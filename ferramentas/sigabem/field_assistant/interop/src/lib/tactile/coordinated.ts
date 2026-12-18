import { z } from "zod";
import { stableStringify } from "../contract";
import { PROFILE_VERSION, CHECK_IDS } from "./inspection-profile";
const text = (max: number, required = false) =>
  z
    .string()
    .max(max)
    .refine((v) => !required || v.trim().length > 0);
const identifier = z
  .string()
  .min(1)
  .max(180)
  .regex(/^[A-Za-z0-9_.:-]+$/);
const timestamp = z
  .string()
  .refine((v) => /T.*(?:Z|[+-]\d\d:\d\d)$/.test(v) && Number.isFinite(Date.parse(v)));
export const coordinate = z.tuple([
  z.number().finite().min(-180).max(180),
  z.number().finite().min(-90).max(90),
]);
export const sensorKeys = [
  "gps_endpoints",
  "gps_track",
  "compass",
  "orientation",
  "pace",
  "altitude",
  "steps",
] as const;
export const collectionSchema = z
  .object({
    media: z
      .object({
        start_photo: z.boolean(),
        end_photo: z.boolean(),
        start_alert_photo: z.boolean(),
        end_alert_photo: z.boolean(),
        detail_photo: z.boolean(),
        video: z.boolean(),
      })
      .strict(),
    answers: z.object({ wetness: z.boolean() }).strict(),
    sensors: z
      .object({
        gps_endpoints: z.boolean(),
        gps_track: z.boolean(),
        compass: z.boolean(),
        orientation: z.boolean(),
        pace: z.boolean(),
        altitude: z.boolean(),
        steps: z.boolean(),
      })
      .strict(),
  })
  .strict();
export const contactSchema = z
  .object({
    email: text(254).refine((v) => !v || /^[^\s@<>\r\n]+@[^\s@<>\r\n]+\.[^\s@<>\r\n]+$/.test(v)),
  })
  .strict()
  .refine((v) => v.email === v.email.trim());
export const locatorSchema = z
  .object({
    coordinate_system: z.literal("EPSG:4326"),
    a: coordinate,
    b: coordinate,
    start: coordinate,
    end: coordinate,
    direction: z.enum(["A-B", "B-A"]),
    advisory_radius_m: z.number().finite().nonnegative(),
    gps_required: z.literal(false),
    bounds: z.tuple([
      z.number().finite(),
      z.number().finite(),
      z.number().finite(),
      z.number().finite(),
    ]),
    overview_file: z.string(),
    detail_file: z.string(),
  })
  .passthrough();
const geometry = z
  .object({ type: z.literal("LineString"), coordinates: z.array(coordinate).min(2) })
  .passthrough();
const segment = z
  .object({
    id: text(512, true),
    rev: z.number().int().positive(),
    number: text(200),
    geometry,
    attributes: z.record(z.unknown()),
  })
  .passthrough();
const feature = z
  .object({
    type: z.literal("Feature"),
    id: text(512, true),
    properties: z.record(z.unknown()),
    geometry: z.object({ type: z.string(), coordinates: z.unknown() }).passthrough(),
  })
  .passthrough();
const geojson = z
  .object({ type: z.literal("FeatureCollection"), features: z.array(feature).max(50000) })
  .passthrough();
const baseSchema = z
  .object({
    id: identifier,
    project_id: identifier,
    project_name: text(200, true),
    imported_at: timestamp,
    map_revision: z.number().int().nonnegative(),
    geojson,
    segments: z.array(segment).min(1).max(50000),
  })
  .passthrough();
const bundleSchema = z
  .object({
    id: identifier,
    project_id: identifier,
    title: text(160, true),
    created_at: timestamp,
    revision: z.literal(1),
    mission_ids: z.array(identifier).min(1).max(1000),
    mission_revisions: z.record(z.number().int().positive()),
  })
  .passthrough();
export const coordinatedMissionSchema = z
  .object({
    id: identifier,
    project_id: identifier,
    base_id: identifier,
    map_revision: z.number().int().nonnegative(),
    module_version: z.literal(2),
    status: z.literal("issued"),
    revision: z.number().int().positive(),
    created_at: timestamp,
    updated_at: timestamp,
    issued_at: timestamp,
    title: text(160, true),
    campaign: text(120),
    instructions: text(6000),
    operator: z.object({ id: identifier, name: text(100, true) }).passthrough(),
    segments: z.array(segment).length(1),
    contexts: z.record(
      z
        .object({
          direction: z.enum(["A-B", "B-A"]),
          start_description: text(1000),
          end_description: text(1000),
          context: text(1000),
        })
        .passthrough(),
    ),
    collection: collectionSchema,
    return_contact: contactSchema,
    checks: z
      .array(text(180, true).refine((id) => CHECK_IDS.some((known) => known === id), "Verificação desconhecida"))
      .min(1)
      .refine((v) => new Set(v).size === v.length),
    tile_cm: z.number().finite().min(5).max(100).nullable(),
    profile_version: z.literal(PROFILE_VERSION),
    profile: z
      .object({
        checks: z.array(z.object({ id: text(180, true) }).passthrough()),
        answers: z.record(z.unknown()),
        required_media: z.array(z.string()),
      })
      .passthrough(),
    locator: locatorSchema,
  })
  .passthrough();
export function validateCoordinated(
  manifest: { package_id: string; created_at: string; project_id: string },
  rawMissions: unknown,
  bundle: unknown,
  base: unknown,
  map: unknown,
  files: Record<string, Uint8Array>,
  checkPNG: (bytes: Uint8Array) => void,
) {
  const b = bundleSchema.parse(bundle),
    a = baseSchema.parse(base),
    missions = z.array(coordinatedMissionSchema).min(1).max(1000).parse(rawMissions);
  const same = (x: unknown, y: unknown) => stableStringify(x) === stableStringify(y);
  if (
    b.id !== manifest.package_id ||
    b.created_at !== manifest.created_at ||
    a.project_id !== b.project_id ||
    b.project_id !== manifest.project_id ||
    !same(a.geojson, map)
  )
    throw Error("Identificação/base/mapa divergente");
  const walk = (g: { type: string; coordinates?: unknown }) => {
    if (
      !["Point", "MultiPoint", "LineString", "MultiLineString", "Polygon", "MultiPolygon"].includes(
        g.type,
      )
    )
      throw Error("Geometria não suportada");
    const scan = (v: unknown): void => {
      if (!Array.isArray(v) || v.length === 0) throw Error("Coordenadas inválidas");
      if (typeof v[0] === "number") {
        coordinate.parse(v);
        return;
      }
      v.forEach(scan);
    };
    scan(g.coordinates);
  };
  const features = new Map<string, unknown>();
  for (const f of a.geojson.features) {
    if (features.has(f.id)) throw Error("Feição repetida");
    walk(f.geometry);
    features.set(f.id, f.geometry);
  }
  const segments = new Map<string, unknown>();
  for (const s of a.segments) {
    if (segments.has(s.id) || !same(features.get(s.id), s.geometry))
      throw Error("Segmento diverge do mapa");
    segments.set(s.id, s);
  }
  const seen = new Set<string>(),
    refs = new Set(["bundle.json", "base.json", "map.geojson", "missions.json"]);
  for (const m of missions) {
    if (seen.has(m.id)) throw Error("Missão duplicada");
    seen.add(m.id);
    if (m.project_id !== a.project_id || m.base_id !== a.id || m.map_revision !== a.map_revision)
      throw Error("Missão incompatível com a base");
    const s = m.segments[0];
    if (!s || !same(segments.get(s.id), s) || !same(Object.keys(m.contexts), [s.id]))
      throw Error("Segmento/contexto divergente");
    const c = m.contexts[s.id];
    if (!c) throw Error("Contexto ausente");
    const points = s.geometry.coordinates,
      first = points[0],
      last = points[points.length - 1],
      l = m.locator;
    if (
      !same(l.a, first) ||
      !same(l.b, last) ||
      !same(l.start, c.direction === "A-B" ? first : last) ||
      !same(l.end, c.direction === "A-B" ? last : first) ||
      l.direction !== c.direction ||
      !same(l.bounds, [
        Math.min(...points.map((p) => p[0])),
        Math.min(...points.map((p) => p[1])),
        Math.max(...points.map((p) => p[0])),
        Math.max(...points.map((p) => p[1])),
      ])
    )
      throw Error("Localização/sentido/limites divergentes");
    // Exact version and allowed check IDs come from the supplied Python catalog.
    if (
      !same(m.profile.checks.map((v) => v.id).sort(), [...m.checks].sort()) ||
      m.profile.required_media.some((k) => !(k in m.collection.media))
    )
      throw Error("Perfil de verificações divergente");
    for (const mode of ["overview", "detail"] as const) {
      const name = `guides/${m.id}-${mode}.png`,
        bytes = files[name];
      if (l[`${mode}_file`] !== name || !bytes || bytes.length > 4 * 1024 * 1024)
        throw Error("Imagem de localização ausente/grande");
      checkPNG(bytes);
      const v = new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength);
      if (v.getUint32(16) * v.getUint32(20) > 2_000_000) throw Error("Guia excede 2 MP");
      refs.add(name);
    }
  }
  if (new Set(missions.map((m) => m.operator.id)).size !== 1)
    throw Error("Pacote mistura destinatários");
  if (
    new Set(b.mission_ids).size !== b.mission_ids.length ||
    !same([...b.mission_ids].sort(), [...seen].sort()) ||
    !same(b.mission_revisions, Object.fromEntries(missions.map((m) => [m.id, m.revision])))
  )
    throw Error("Índice de missões divergente");
  if (Object.keys(files).some((n) => n !== "manifest.json" && !refs.has(n)))
    throw Error("Arquivo sem referência");
  return missions;
}

