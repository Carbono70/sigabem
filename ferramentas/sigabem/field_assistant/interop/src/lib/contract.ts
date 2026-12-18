/**
 * Contrato "gragoata-field" versão 1 — NÃO renomear campos.
 * Funções puras (sem IndexedDB) para importação de missões e exportação de resultados.
 */
import { unzipSync, zipSync, strToU8, strFromU8, type Zippable } from "fflate";
import { z } from "zod";

export const FORMAT = "gragoata-field";
export const SCHEMA_VERSION = 1;

export const LIMITS = {
  maxZipBytes: 200 * 1024 * 1024,
  maxEntries: 2000,
  maxEntryBytes: 80 * 1024 * 1024,
  maxTotalUncompressed: 400 * 1024 * 1024,
  maxMissions: 500,
  maxSegmentsPerMission: 5000,
  maxTargetsPerMission: 2000,
  maxJsonBytes: 50 * 1024 * 1024,
  /** Limite por foto aceito pelo módulo do computador. */
  maxPhotoBytes: 32 * 1024 * 1024,
};

/** JSON com chaves ordenadas (comparação de conteúdo independente da ordem). */
export function stableStringify(v: unknown): string {
  if (Array.isArray(v)) return `[${v.map(stableStringify).join(",")}]`;
  if (v && typeof v === "object")
    return `{${Object.keys(v as object).sort().map((k) => `${JSON.stringify(k)}:${stableStringify((v as Record<string, unknown>)[k])}`).join(",")}}`;
  return JSON.stringify(v);
}

const MISSION_KEYS = ["id", "revision", "campaign_id", "campaign_name", "operator", "title", "mode", "instructions", "segments", "photo_targets"] as const;
export function missionContent(m: Mission): string {
  const o: Record<string, unknown> = {};
  for (const k of MISSION_KEYS) o[k] = m[k];
  return stableStringify(o);
}

/** Mesmo id+revision: idêntico → "same"; diferente → "conflict"; inexistente → "new". */
export function compareMission(existing: Mission | undefined, incoming: Mission): "new" | "same" | "conflict" {
  if (!existing) return "new";
  if (existing.revision !== incoming.revision) return "conflict";
  return missionContent(existing) === missionContent(incoming) ? "same" : "conflict";
}

const UUID_RE = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
const HEX64 = /^[0-9a-f]{64}$/;

// ---------- schemas ----------
const lonLat = z
  .tuple([z.number().finite(), z.number().finite()])
  .refine(([lo, la]) => lo >= -180 && lo <= 180 && la >= -90 && la <= 90, "coordenada fora de WGS84");

export const lineStringSchema = z.object({
  type: z.literal("LineString"),
  coordinates: z.array(z.array(z.number().finite()).min(2)).min(2),
});

export const segmentSchema = z.object({
  id: z.string().min(1),
  rev: z.number().int(),
  number: z.string(),
  geometry: lineStringSchema,
  attributes: z.record(z.unknown()),
});

export const photoTargetSchema = z.object({
  id: z.string().min(1),
  segment_ids: z.array(z.string().min(1)).min(1),
  coordinate: lonLat,
  directions: z.array(z.number().finite().min(0).lt(360)),
  label: z.string(),
});

export const missionSchema = z.object({
  id: z.string().min(1),
  revision: z.literal(1),
  campaign_id: z.string().min(1),
  campaign_name: z.string(),
  operator: z.object({ id: z.string().min(1), name: z.string() }),
  title: z.string(),
  mode: z.enum(["validate", "photos", "both"]),
  instructions: z.string(),
  segments: z.array(segmentSchema).max(LIMITS.maxSegmentsPerMission),
  photo_targets: z.array(photoTargetSchema).max(LIMITS.maxTargetsPerMission),
});

export const manifestSchema = z.object({
  format: z.literal(FORMAT),
  schema_version: z.literal(SCHEMA_VERSION),
  kind: z.enum(["missions", "results"]),
  project_id: z.string().min(1),
  package_id: z.string().regex(UUID_RE, "package_id deve ser UUID"),
  created_at: z.string().refine((s) => !Number.isNaN(Date.parse(s)), "created_at deve ser ISO"),
  checksums: z.record(z.string().regex(HEX64, "sha256 hex minúsculo")),
});

export const backgroundSchema = z.object({
  file: z.string().min(1),
  extent: z
    .tuple([z.number(), z.number(), z.number(), z.number()])
    .refine(([w, s, e, n]) => w < e && s < n && w >= -180 && e <= 180 && s >= -90 && n <= 90, "extent inválido"),
  projection: z.literal("EPSG:4326"),
});

export const featureCollectionSchema = z.object({
  type: z.literal("FeatureCollection"),
  features: z.array(
    z.object({
      type: z.literal("Feature"),
      geometry: z.object({ type: z.string() }).passthrough().nullable(),
      properties: z.record(z.unknown()).nullable().optional(),
    }).passthrough(),
  ),
});

export type Manifest = z.infer<typeof manifestSchema>;
export type Mission = z.infer<typeof missionSchema>;
export type Segment = z.infer<typeof segmentSchema>;
export type PhotoTarget = z.infer<typeof photoTargetSchema>;
export type Background = z.infer<typeof backgroundSchema>;

export type Answers = {
  exists?: "yes" | "partial" | "no" | "unknown";
  alignment?: "yes" | "adjust" | "unknown";
  tactile?: "full" | "partial" | "no" | "unknown";
  tactile_condition?: "good" | "damaged" | "blocked" | "unknown";
  accessibility?: "clear" | "barriers" | "unknown";
  coverage?: "full" | "partial" | "unknown";
  barriers?: string[];
};

export type Observation = {
  id: string;
  mission_id: string;
  operator_id: string;
  segment_id: string;
  segment_rev: number;
  captured_at: string;
  answers: Answers;
  note: string;
  supersedes_id?: string;
};

export type DirectionSource = "sensor" | "manual" | "unknown";
export type NorthReference = "true" | "magnetic" | "unknown";

export type PhotoRecord = {
  id: string;
  mission_id: string;
  operator_id: string;
  segment_ids: string[];
  target_id?: string;
  file: string;
  longitude: number;
  latitude: number;
  accuracy_m: number | null;
  direction_deg: number | null;
  direction_source: DirectionSource;
  position_source: "gps" | "manual";
  north_reference: NorthReference;
  captured_at: string;
  caption: string;
  requested_direction: number | null;
  original_gps?: { longitude: number; latitude: number; accuracy_m: number | null };
  /** Opcional (schema_version 1): leitura original do sensor quando o rumo foi ajustado manualmente. */
  original_heading?: { direction_deg: number; north_reference: NorthReference };
};

// ---------- helpers ----------
export async function sha256Hex(data: Uint8Array): Promise<string> {
  const buf = await crypto.subtle.digest("SHA-256", data as BufferSource);
  return Array.from(new Uint8Array(buf), (b) => b.toString(16).padStart(2, "0")).join("");
}

export function isSafeZipName(name: string): boolean {
  if (!name || name.length > 255) return false;
  if (name.includes("\\") || name.includes("\0")) return false;
  if (name.startsWith("/") || /^[a-zA-Z]:/.test(name)) return false;
  const parts = name.split("/");
  for (const p of parts) {
    if (p === ".." || p === ".") return false;
  }
  // eslint-disable-next-line no-control-regex
  if (/[\x00-\x1f]/.test(name)) return false;
  return true;
}

export class PackageError extends Error {
  constructor(message: string) {
    super(message);
    this.name = "PackageError";
  }
}

export type ParsedMissionPackage = {
  manifest: Manifest;
  missions: Mission[];
  mapGeojson: unknown;
  background: Background | null;
  backgroundBytes: Uint8Array | null;
  backgroundMime: string | null;
  operator: { id: string; name: string };
};

function readZip(bytes: Uint8Array): Record<string, Uint8Array> {
  if (bytes.byteLength > LIMITS.maxZipBytes) throw new PackageError("Arquivo ZIP grande demais.");
  let count = 0;
  let total = 0;
  const bad: string[] = [];
  let files: Record<string, Uint8Array>;
  try {
    files = unzipSync(bytes, {
      filter: (f) => {
        count++;
        if (count > LIMITS.maxEntries) throw new PackageError("ZIP com arquivos demais.");
        if (!isSafeZipName(f.name)) {
          bad.push(f.name);
          return false;
        }
        if (f.originalSize > LIMITS.maxEntryBytes) throw new PackageError(`Arquivo grande demais no ZIP: ${f.name}`);
        total += f.originalSize;
        if (total > LIMITS.maxTotalUncompressed) throw new PackageError("Conteúdo descompactado grande demais.");
        return true;
      },
    });
  } catch (e) {
    if (e instanceof PackageError) throw e;
    throw new PackageError("Não foi possível ler o ZIP (arquivo corrompido ou não é ZIP).");
  }
  if (bad.length) throw new PackageError(`Nomes de arquivo perigosos no ZIP: ${bad.slice(0, 3).join(", ")}`);
  // remove directory entries
  for (const k of Object.keys(files)) if (k.endsWith("/")) delete files[k];
  return files;
}

function parseJson(bytes: Uint8Array, name: string): unknown {
  if (bytes.byteLength > LIMITS.maxJsonBytes) throw new PackageError(`${name} grande demais.`);
  try {
    return JSON.parse(strFromU8(bytes));
  } catch {
    throw new PackageError(`${name} não é JSON válido.`);
  }
}

function zodMsg(name: string, err: z.ZodError): PackageError {
  const i = err.issues[0];
  return new PackageError(`${name}: ${i?.path.join(".") || "(raiz)"} — ${i?.message ?? "inválido"}`);
}

async function verifyChecksums(manifest: Manifest, files: Record<string, Uint8Array>) {
  const names = Object.keys(files).filter((n) => n !== "manifest.json");
  for (const n of names) {
    if (!(n in manifest.checksums)) throw new PackageError(`Arquivo sem checksum no manifesto: ${n}`);
  }
  for (const [n, expected] of Object.entries(manifest.checksums)) {
    if (n === "manifest.json") throw new PackageError("manifest.json não deve constar nos checksums.");
    if (!isSafeZipName(n)) throw new PackageError(`Nome perigoso nos checksums: ${n}`);
    const f = files[n];
    if (!f) throw new PackageError(`Arquivo listado no manifesto não existe no ZIP: ${n}`);
    const got = await sha256Hex(f);
    if (got !== expected) throw new PackageError(`Checksum não confere: ${n}`);
  }
}

function mimeFor(name: string): string | null {
  const l = name.toLowerCase();
  if (l.endsWith(".png")) return "image/png";
  if (l.endsWith(".jpg") || l.endsWith(".jpeg")) return "image/jpeg";
  if (l.endsWith(".webp")) return "image/webp";
  return null;
}

/** Valida tudo antes de devolver; nada é gravado aqui. */
export async function parseMissionPackage(bytes: Uint8Array): Promise<ParsedMissionPackage> {
  const files = readZip(bytes);
  if (!files["manifest.json"]) throw new PackageError("ZIP sem manifest.json.");
  const mr = manifestSchema.safeParse(parseJson(files["manifest.json"]!, "manifest.json"));
  if (!mr.success) throw zodMsg("manifest.json", mr.error);
  const manifest = mr.data;
  if (manifest.kind !== "missions") throw new PackageError("Este ZIP não é um pacote de missões (kind ≠ missions).");
  for (const req of ["missions.json", "map.geojson"]) if (!files[req]) throw new PackageError(`ZIP sem ${req}.`);
  await verifyChecksums(manifest, files);

  const missionsRaw = parseJson(files["missions.json"]!, "missions.json");
  if (!Array.isArray(missionsRaw)) throw new PackageError("missions.json deve ser um array.");
  if (missionsRaw.length === 0) throw new PackageError("missions.json está vazio.");
  if (missionsRaw.length > LIMITS.maxMissions) throw new PackageError("Missões demais no pacote.");
  const ms = z.array(missionSchema).safeParse(missionsRaw);
  if (!ms.success) throw zodMsg("missions.json", ms.error);
  const missions = ms.data;

  const missionIds = new Set<string>();
  const op = missions[0]!.operator;
  for (const m of missions) {
    if (missionIds.has(m.id)) throw new PackageError(`Missão duplicada: ${m.id}`);
    missionIds.add(m.id);
    if (m.operator.id !== op.id) throw new PackageError("O pacote contém missões de mais de um operador.");
    const segIds = new Set<string>();
    for (const s of m.segments) {
      if (segIds.has(s.id)) throw new PackageError(`Segmento duplicado ${s.id} na missão ${m.id}`);
      segIds.add(s.id);
      for (const c of s.geometry.coordinates) {
        if (Math.abs(c[0]!) > 180 || Math.abs(c[1]!) > 90) throw new PackageError(`Geometria fora de WGS84 no segmento ${s.id}`);
      }
    }
    const tIds = new Set<string>();
    for (const t of m.photo_targets) {
      if (tIds.has(t.id)) throw new PackageError(`Alvo de foto duplicado ${t.id}`);
      tIds.add(t.id);
      for (const sid of t.segment_ids)
        if (!segIds.has(sid)) throw new PackageError(`Alvo ${t.id} referencia segmento inexistente ${sid}`);
    }
    if ((m.mode === "photos" || m.mode === "both") && m.photo_targets.length === 0 && m.segments.length === 0)
      throw new PackageError(`Missão ${m.id} de fotos sem alvos nem segmentos.`);
  }

  const gj = featureCollectionSchema.safeParse(parseJson(files["map.geojson"]!, "map.geojson"));
  if (!gj.success) throw zodMsg("map.geojson", gj.error);

  let background: Background | null = null;
  let backgroundBytes: Uint8Array | null = null;
  let backgroundMime: string | null = null;
  if (files["background.json"]) {
    const br = backgroundSchema.safeParse(parseJson(files["background.json"]!, "background.json"));
    if (!br.success) throw zodMsg("background.json", br.error);
    background = br.data;
    if (!isSafeZipName(background.file)) throw new PackageError("background.file perigoso.");
    backgroundBytes = files[background.file] ?? null;
    if (!backgroundBytes) throw new PackageError(`Imagem de fundo não encontrada: ${background.file}`);
    backgroundMime = mimeFor(background.file);
    if (!backgroundMime) throw new PackageError("Imagem de fundo deve ser PNG, JPG ou WebP.");
  }

  return { manifest, missions, mapGeojson: gj.data, background, backgroundBytes, backgroundMime, operator: op };
}

// ---------- results ----------
export function extForMime(mime: string): "jpg" | "png" | "webp" {
  if (mime === "image/png") return "png";
  if (mime === "image/webp") return "webp";
  return "jpg";
}

export type ResultsInput = {
  project_id: string;
  observations: Observation[];
  photos: { record: PhotoRecord; bytes: Uint8Array }[];
  package_id?: string;
  created_at?: string;
};

export async function buildResultsZip(input: ResultsInput): Promise<{ zip: Uint8Array; manifest: Manifest }> {
  const results = {
    observations: input.observations,
    photos: input.photos.map((p) => p.record),
  };
  const entries: Record<string, Uint8Array> = {
    "results.json": strToU8(JSON.stringify(results, null, 2)),
  };
  const seen = new Set<string>();
  for (const p of input.photos) {
    if (!isSafeZipName(p.record.file) || !p.record.file.startsWith("photos/")) throw new Error("Nome de foto inválido");
    if (seen.has(p.record.id)) throw new Error(`Foto duplicada ${p.record.id}`);
    seen.add(p.record.id);
    if (p.bytes.byteLength > LIMITS.maxPhotoBytes) throw new Error(`Foto ${p.record.id} excede 32 MB.`);
    entries[p.record.file] = p.bytes;
  }
  const obsIds = new Set<string>();
  for (const o of input.observations) {
    if (obsIds.has(o.id)) throw new Error(`Observação duplicada ${o.id}`);
    obsIds.add(o.id);
  }
  const checksums: Record<string, string> = {};
  for (const [n, b] of Object.entries(entries)) checksums[n] = await sha256Hex(b);
  const manifest: Manifest = {
    format: FORMAT,
    schema_version: SCHEMA_VERSION,
    kind: "results",
    project_id: input.project_id,
    package_id: input.package_id ?? crypto.randomUUID(),
    created_at: input.created_at ?? new Date().toISOString(),
    checksums,
  };
  const z: Zippable = { "manifest.json": strToU8(JSON.stringify(manifest, null, 2)) };
  for (const [n, b] of Object.entries(entries)) z[n] = n.startsWith("photos/") ? [b, { level: 0 }] : b;
  return { zip: zipSync(z, { level: 6 }), manifest };
}

/** Leitura de resultados (usada em testes e verificação local pós-geração). */
export async function parseResultsZip(bytes: Uint8Array) {
  const files = readZip(bytes);
  const mr = manifestSchema.safeParse(parseJson(files["manifest.json"] ?? new Uint8Array(), "manifest.json"));
  if (!mr.success) throw zodMsg("manifest.json", mr.error);
  if (mr.data.kind !== "results") throw new PackageError("kind ≠ results");
  await verifyChecksums(mr.data, files);
  const results = parseJson(files["results.json"] ?? new Uint8Array(), "results.json") as { observations: Observation[]; photos: PhotoRecord[] };
  for (const p of results.photos) if (!files[p.file]) throw new PackageError(`Foto ausente ${p.file}`);
  return { manifest: mr.data, results, files };
}

/** Utilitário para testes: monta um pacote de missões conforme o contrato. */
export async function buildMissionZipForTest(opts: {
  project_id: string;
  missions: unknown;
  map?: unknown;
  extra?: Record<string, Uint8Array>;
  background?: unknown;
  tamper?: (m: Manifest, files: Record<string, Uint8Array>) => void;
}): Promise<Uint8Array> {
  const files: Record<string, Uint8Array> = {
    "missions.json": strToU8(JSON.stringify(opts.missions)),
    "map.geojson": strToU8(JSON.stringify(opts.map ?? { type: "FeatureCollection", features: [] })),
    ...(opts.extra ?? {}),
  };
  if (opts.background) files["background.json"] = strToU8(JSON.stringify(opts.background));
  const checksums: Record<string, string> = {};
  for (const [n, b] of Object.entries(files)) checksums[n] = await sha256Hex(b);
  const manifest: Manifest = {
    format: FORMAT,
    schema_version: 1,
    kind: "missions",
    project_id: opts.project_id,
    package_id: crypto.randomUUID(),
    created_at: new Date().toISOString(),
    checksums,
  };
  opts.tamper?.(manifest, files);
  return zipSync({ ...files, "manifest.json": strToU8(JSON.stringify(manifest)) });
}

