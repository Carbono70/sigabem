// Review scheme contract (review-scheme-v1 / review-location-v1): pure validation and grid math.
// Optional manifest.review_resources extension; invalid resources isolate the graphic feature,
// never break normal navigation. The app renders its own SVG from validated data only.
import { isSafeEntryPath, type Manifest } from "../package/schema";

export const REVIEW_CAPABILITIES = ["review-scheme-v1", "review-location-v1"] as const;
const HEX64 = /^[0-9a-fA-F]{64}$/;

export interface ReviewResources {
  schema_version: 1;
  capabilities: string[];
  index_path: string;
  index_sha256: string;
}
export interface ReviewIndexEntry {
  route_id: string;
  scheme_id: string;
  scheme_version: string;
  path: string;
  sha256: string;
}
export interface ReviewIndex {
  schema_version: 1;
  schemes: ReviewIndexEntry[];
}
const OPTIONAL_FLAGS = ["alert_surface", "tactile_paving"] as const;
const boolOrNull = (v: unknown): v is boolean | null => v === null || typeof v === "boolean";
const slopeOk = (v: unknown): v is "forward" | "reverse" | null => v === null || v === "forward" || v === "reverse";
/** Accessible wording for tri-state source flags: true sim, false não, null não informada. */
export function triStateText(v: boolean | null | undefined): string | null {
  return v === true ? "sim" : v === false ? "não" : v === null ? "não informada" : null;
}
export interface ReviewGrid {
  columns: number; // 1..26 (columns A..Z)
  rows: number; // 1..100
  fixed: true;
  column_labels?: string;
  row_labels?: string;
}
export interface ReviewSchemeSegment {
  segment_id: string;
  number: number;
  forward: boolean;
  start_node_id: string;
  end_node_id: string;
  normalized_geometry: [number, number][]; // [u,v] in [0,1], origin top-left
  /** null = não informado (never coerced to false). */
  ramp: boolean | null;
  slope_direction: "forward" | "reverse" | null;
  /** Optional metadata. Absence is NOT pending and does NOT mean no physical alert; never infer point alerts. */
  alert_surface?: boolean | null;
  /** Source piso_tatil; separate from alert_surface. null = não informado. */
  tactile_paving?: boolean | null;
}
export interface ReviewContextSegment {
  segment_id: string;
  start_node_id?: string;
  end_node_id?: string;
  normalized_geometry: [number, number][];
  ramp?: boolean | null;
  slope_direction?: "forward" | "reverse" | null;
  alert_surface?: boolean | null;
  tactile_paving?: boolean | null;
}
export interface ReviewScheme {
  building_context_version?: 1;
  buildings?: ReviewBuilding[];
  scheme_id: string;
  scheme_version: string;
  source: { package_id: string; package_version: string; campus_id?: string; source_revision?: number | string };
  source_bundle_sha256?: string;
  route_id: string;
  coordinate_system: { id: string; axis_order: [string, string] };
  extent: [number, number, number, number];
  orientation: { north: "up"; normalization_origin: "top-left"; route_direction: string };
  grid: ReviewGrid;
  segments: ReviewSchemeSegment[];
  context_segments: ReviewContextSegment[];
  sections: { id: string; title: string; instruction_ids: string[]; text?: string; audio_id?: string }[];
  instructions: { id: string; text: string; section_id?: string; segment_id?: string; confirmable?: boolean; audio_id?: string }[];
  description?: { origin?: string; destination?: string; ordered_segment_numbers?: number[]; route_text?: string; notes?: string };
  audio_refs: { id: string; path: string; sha256: string; text_hash?: string }[];
}

export interface ReviewBuilding {
  building_id: string; name: string | null;
  original_geometry: { type: "Polygon" | "MultiPolygon"; coordinates: unknown };
  normalized_polygons: [number, number][][][];
}
export const BUILDING_LIMITS = { buildings: 500, polygonsPerBuilding: 100, ringsPerPolygon: 100, pointsPerRing: 10000, totalPoints: 100000 } as const;
function buildingErrors(version: unknown, buildings: unknown): string[] {
  if (version === undefined && buildings === undefined) return [];
  const e: string[] = []; let total = 0; const ids = new Set<string>();
  if (version !== 1) e.push("building_context_version deve ser 1.");
  if (!Array.isArray(buildings) || buildings.length > BUILDING_LIMITS.buildings) return [...e, "buildings deve ser lista de até 500 prédios."];
  const ringOk = (ring: unknown, normalized: boolean): boolean => {
    if (!Array.isArray(ring) || ring.length < 4 || ring.length > BUILDING_LIMITS.pointsPerRing) return false;
    total += ring.length;
    if (!ring.every(p => Array.isArray(p) && p.length === 2 && p.every(isFin) && (!normalized || p.every(n => n >= 0 && n <= 1)))) return false;
    const first = ring[0]; const last = ring[ring.length - 1];
    return first[0] === last[0] && first[1] === last[1];
  };
  const polysOk = (polys: unknown, normalized: boolean): boolean => Array.isArray(polys) && polys.length > 0 && polys.length <= BUILDING_LIMITS.polygonsPerBuilding && polys.every(p => Array.isArray(p) && p.length > 0 && p.length <= BUILDING_LIMITS.ringsPerPolygon && p.every(r => ringOk(r, normalized)));
  buildings.forEach((b, i) => {
    if (!isObj(b)) { e.push(`buildings[${i}] inválido.`); return; }
    if (!isStr(b.building_id) || !b.building_id.trim() || ids.has(b.building_id)) e.push(`buildings[${i}]: id vazio ou duplicado.`);
    ids.add(b.building_id);
    if (!(b.name === null || typeof b.name === "string")) e.push(`buildings[${i}]: name deve ser string ou null.`);
    if (!polysOk(b.normalized_polygons, true)) e.push(`buildings[${i}]: normalized_polygons inválidos (anéis fechados, coordenadas 0..1 e limites).`);
    const g = b.original_geometry;
    if (!isObj(g) || !["Polygon", "MultiPolygon"].includes(g.type) || !polysOk(g.type === "Polygon" ? [g.coordinates] : g.coordinates, false)) e.push(`buildings[${i}]: original_geometry inválida.`);
  });
  if (total > BUILDING_LIMITS.totalPoints) e.push("Prédios excedem 100000 pontos totais (originais + normalizados).");
  return e;
}

/** Render every ring as a closed subpath; evenodd preserves actual holes. */
export function buildingPath(b: ReviewBuilding, plane: { width: number; height: number } = { width: 100, height: 100 }): string {
  return b.normalized_polygons.flatMap(p => p.map(r => r.map(([u, v], i) => `${i ? "L" : "M"}${u * plane.width},${v * plane.height}`).join(" ") + " Z")).join(" ");
}
/** Independent axis normalization must be undone before SVG's uniform display scale.
 * EPSG:4326 uses a local equirectangular approximation, not a surveyed distance.
 * Only explicitly known metre-based systems are recognized; other CRSs stay honest. */
export function schemePlane(s: Pick<ReviewScheme, "coordinate_system" | "extent">): { width: number; height: number; ratio: number; known: boolean } {
  const [a, b, c, d] = s.extent;
  const id = s.coordinate_system.id.toUpperCase();
  const axes = s.coordinate_system.axis_order.map(x => x.toLowerCase());
  let ratio: number | undefined;
  if (id === "EPSG:4326") {
    const lonFirst = axes[0] === "longitude" && axes[1] === "latitude";
    const latFirst = axes[0] === "latitude" && axes[1] === "longitude";
    const latitude = lonFirst ? (b + d) / 2 : (a + c) / 2;
    if ((lonFirst || latFirst) && Math.abs(latitude) < 90) {
      ratio = (lonFirst ? (c - a) / (d - b) : (d - b) / (c - a)) * Math.cos(latitude * Math.PI / 180);
    }
  } else if (/^EPSG:(3857|3395|326(0[1-9]|[1-5][0-9]|60)|327(0[1-9]|[1-5][0-9]|60)|319(6[5-9]|[7-8][0-9]|9[0-4]))$/.test(id)) {
    // Web/World Mercator, WGS84 UTM and SIRGAS 2000 UTM: projected metre spans.
    const xFirst = ["easting", "x", "longitude"].includes(axes[0] ?? "") && ["northing", "y", "latitude"].includes(axes[1] ?? "");
    const yFirst = ["northing", "y"].includes(axes[0] ?? "") && ["easting", "x"].includes(axes[1] ?? "");
    if (xFirst || yFirst) ratio = xFirst ? (c - a) / (d - b) : (d - b) / (c - a);
  }
  const known = ratio !== undefined && Number.isFinite(ratio) && ratio > 0;
  const physicalRatio = known && ratio !== undefined ? ratio : 1;
  return { width: 100, height: 100 / physicalRatio, ratio: physicalRatio, known };
}
export function normalizedFromPlane(s: ReviewScheme, x: number, y: number): [number, number] {
  const plane = schemePlane(s); return [x / plane.width, y / plane.height];
}
/** A fixed-size window, independent of section length. 1× section = global 2×. */
export function schemeViewport(s: ReviewScheme, ids: ReadonlySet<string>, section: boolean, zoom = 1): [number, number, number, number] {
  const plane = schemePlane(s);
  const points = section ? s.segments.filter(seg => ids.has(seg.segment_id)).flatMap(seg => seg.normalized_geometry) : [];
  if (!points.length) return [0, 0, plane.width, plane.height];
  const scale = 2 * zoom;
  const width = plane.width / scale; const height = plane.height / scale;
  const cx = (Math.min(...points.map(p => p[0])) + Math.max(...points.map(p => p[0]))) / 2 * plane.width;
  const cy = (Math.min(...points.map(p => p[1])) + Math.max(...points.map(p => p[1]))) / 2 * plane.height;
  return [Math.max(0, Math.min(plane.width - width, cx - width / 2)), Math.max(0, Math.min(plane.height - height, cy - height / 2)), width, height];
}
export function isSelectionTap(start: { x: number; y: number; moved: boolean }, x: number, y: number): boolean {
  return !start.moved && Math.hypot(x - start.x, y - start.y) <= 8;
}

// eslint-disable-next-line @typescript-eslint/no-explicit-any
const isObj = (v: unknown): v is any => typeof v === "object" && v !== null && !Array.isArray(v);
const isStr = (v: unknown): v is string => typeof v === "string" && v.length > 0;
const isFin = (v: unknown): v is number => typeof v === "number" && Number.isFinite(v);
const isInt = (v: unknown): v is number => typeof v === "number" && Number.isInteger(v);
const isReviewPath = (p: unknown): p is string =>
  isSafeEntryPath(p) && typeof p === "string" && p.startsWith("review/") && p.endsWith(".json") && !p.endsWith("/");

/** manifest.review_resources shape. Absent = feature off (not an error). */
export function validateReviewResources(input: unknown): { ok: true; resources: ReviewResources } | { ok: false; errors: string[] } {
  if (!isObj(input)) return { ok: false, errors: ["review_resources deve ser objeto."] };
  const e: string[] = [];
  if (input.schema_version !== 1) e.push("review_resources.schema_version deve ser 1.");
  if (!Array.isArray(input.capabilities) || input.capabilities.some((c: unknown) => !isStr(c))) e.push("review_resources.capabilities deve ser lista de textos.");
  else for (const cap of REVIEW_CAPABILITIES) if (!input.capabilities.includes(cap)) e.push(`review_resources.capabilities sem "${cap}".`);
  if (!isReviewPath(input.index_path)) e.push("review_resources.index_path deve ser caminho seguro em review/ terminando em .json.");
  if (typeof input.index_sha256 !== "string" || !HEX64.test(input.index_sha256)) e.push("review_resources.index_sha256 inválido.");
  return e.length ? { ok: false, errors: e } : { ok: true, resources: input as ReviewResources };
}

export function validateReviewIndex(input: unknown, resources: ReviewResources): { ok: true; index: ReviewIndex } | { ok: false; errors: string[] } {
  if (!isObj(input)) return { ok: false, errors: ["Índice de esquemas não é objeto JSON."] };
  const e: string[] = [];
  if (input.schema_version !== 1) e.push("index.schema_version deve ser 1.");
  if (!Array.isArray(input.schemes)) e.push("index.schemes deve ser lista.");
  const paths = new Set<string>(); const routes = new Set<string>(); const ids = new Set<string>();
  (Array.isArray(input.schemes) ? input.schemes : []).forEach((s: unknown, i: number) => {
    const w = `index.schemes[${i}]`;
    if (!isObj(s)) { e.push(`${w}: deve ser objeto.`); return; }
    for (const k of ["route_id", "scheme_id", "scheme_version"] as const) if (!isStr(s[k])) e.push(`${w}: ${k} ausente.`);
    if (!isReviewPath(s.path)) e.push(`${w}: path inseguro ou fora de review/.`);
    else if (s.path === resources.index_path) e.push(`${w}: path não pode ser o próprio índice.`);
    else if (paths.has(s.path)) e.push(`${w}: path duplicado.`);
    else paths.add(s.path);
    if (typeof s.sha256 !== "string" || !HEX64.test(s.sha256)) e.push(`${w}: sha256 inválido.`);
    if (isStr(s.route_id)) { if (routes.has(s.route_id)) e.push(`${w}: route_id duplicado.`); routes.add(s.route_id); }
    if (isStr(s.scheme_id)) { if (ids.has(s.scheme_id)) e.push(`${w}: scheme_id duplicado.`); ids.add(s.scheme_id); }
  });
  return e.length ? { ok: false, errors: e } : { ok: true, index: input as unknown as ReviewIndex };
}

const coordsOk = (v: unknown, max: number): v is [number, number][] =>
  Array.isArray(v) && v.length >= 2 && v.length <= max && v.every(p => Array.isArray(p) && p.length === 2 && p.every(isFin));
const normalizedOk = (v: unknown): v is [number, number][] =>
  Array.isArray(v) && v.length >= 2 && v.length <= 10000 &&
  v.every(p => Array.isArray(p) && p.length === 2 && isFin(p[0]) && isFin(p[1]) && p[0] >= 0 && p[0] <= 1 && p[1] >= 0 && p[1] <= 1);
const lineString = (v: unknown) => isObj(v) && v.type === "LineString" && coordsOk(v.coordinates, 10000);

/** Full scheme validation against the index entry and the manifest it claims to describe. */
export function validateReviewScheme(input: unknown, entry: ReviewIndexEntry, m: Manifest): { ok: true; scheme: ReviewScheme } | { ok: false; errors: string[] } {
  const e: string[] = [];
  if (!isObj(input)) return { ok: false, errors: ["Esquema não é objeto JSON."] };
  const s = input;
  e.push(...buildingErrors(s.building_context_version, s.buildings));
  if (s.scheme_id !== entry.scheme_id) e.push("scheme_id não confere com o índice.");
  if (s.scheme_version !== entry.scheme_version) e.push("scheme_version não confere com o índice.");
  if (s.route_id !== entry.route_id) e.push("route_id não confere com o índice.");
  const route = m.routes.find(r => r.id === entry.route_id);
  if (!route) e.push(`Esquema refere trajeto inexistente "${entry.route_id}".`);
  if (!isObj(s.source)) e.push("source ausente.");
  else {
    if (s.source.package_id !== m.package_id) e.push("source.package_id não confere com o manifesto.");
    if (s.source.package_version !== m.package_version) e.push("source.package_version não confere com o manifesto.");
    if (s.source.campus_id !== undefined && !isStr(s.source.campus_id)) e.push("source.campus_id inválido.");
    if (s.source.source_revision !== undefined && !((isInt(s.source.source_revision) && s.source.source_revision >= 0) || isStr(s.source.source_revision))) e.push("source.source_revision inválido.");
  }
  if (s.source_bundle_sha256 !== undefined && (typeof s.source_bundle_sha256 !== "string" || !HEX64.test(s.source_bundle_sha256))) e.push("source_bundle_sha256 inválido.");
  if (!isObj(s.coordinate_system) || !isStr(s.coordinate_system.id) || !Array.isArray(s.coordinate_system.axis_order) || s.coordinate_system.axis_order.length !== 2 || !s.coordinate_system.axis_order.every(isStr))
    e.push("coordinate_system inválido.");
  if (!Array.isArray(s.extent) || s.extent.length !== 4 || !s.extent.every(isFin)) e.push("extent deve ser lista de 4 números finitos.");
  else if (!(s.extent[0] < s.extent[2] && s.extent[1] < s.extent[3])) e.push("extent deve ter mínimos menores que máximos.");
  if (!isObj(s.orientation) || s.orientation.north !== "up" || s.orientation.normalization_origin !== "top-left" || !isStr(s.orientation.route_direction))
    e.push("orientation inválida (esperado north up, origem top-left).");
  if (!isObj(s.grid)) e.push("grid ausente.");
  else {
    if (!isInt(s.grid.columns) || s.grid.columns < 1 || s.grid.columns > 26) e.push("grid.columns deve ser inteiro entre 1 e 26 (A..Z).");
    if (!isInt(s.grid.rows) || s.grid.rows < 1 || s.grid.rows > 100) e.push("grid.rows deve ser inteiro entre 1 e 100.");
    if (s.grid.fixed !== true) e.push("grid.fixed deve ser true: a grade não muda com zoom ou tela.");
  }
  if (!Array.isArray(s.segments) || !s.segments.length) e.push("segments ausente.");
  const segIds = new Set<string>(); const segNumbers = new Set<number>();
  (Array.isArray(s.segments) ? s.segments : []).forEach((g: unknown, i: number) => {
    const w = `segments[${i}]`;
    if (!isObj(g)) { e.push(`${w}: deve ser objeto.`); return; }
    if (!isStr(g.segment_id)) e.push(`${w}: segment_id ausente.`);
    else if (segIds.has(g.segment_id)) e.push(`${w}: segment_id duplicado.`);
    else segIds.add(g.segment_id);
    if (!m.segments?.some(segment => segment.id === g.segment_id) || !route?.segment_ids?.includes(g.segment_id)) e.push(`${w}: segmento não pertence ao trajeto no manifesto.`);
    if (!isFin(g.number)) e.push(`${w}: number inválido.`);
    else segNumbers.add(g.number);
    if (typeof g.forward !== "boolean") e.push(`${w}: forward deve ser booleano.`);
    if (!isStr(g.start_node_id) || !isStr(g.end_node_id)) e.push(`${w}: nós ausentes.`);
    if (!lineString(g.original_geometry)) e.push(`${w}: original_geometry deve ser LineString com coordenadas finitas.`);
    if (!lineString(g.oriented_geometry)) e.push(`${w}: oriented_geometry deve ser LineString com coordenadas finitas.`);
    if (!normalizedOk(g.normalized_geometry)) e.push(`${w}: normalized_geometry deve ter pares [u,v] entre 0 e 1.`);
    if (!boolOrNull(g.ramp)) e.push(`${w}: ramp deve ser booleano ou null (não informado).`);
    if (!slopeOk(g.slope_direction)) e.push(`${w}: slope_direction inválido.`);
    for (const k of OPTIONAL_FLAGS) if (g[k] !== undefined && !boolOrNull(g[k])) e.push(`${w}: ${k} deve ser booleano ou null.`);
  });
  const contextSegments: ReviewContextSegment[] = [];
  if (s.context_segments !== undefined && (!Array.isArray(s.context_segments) || s.context_segments.length > 2000)) e.push("context_segments deve ser lista de até 2000 ramos.");
  (Array.isArray(s.context_segments) ? s.context_segments : []).forEach((g: unknown, i: number) => {
    const w = `context_segments[${i}]`;
    if (!isObj(g)) { e.push(`${w}: deve ser objeto.`); return; }
    if (!isStr(g.segment_id) || segIds.has(g.segment_id)) e.push(`${w}: segment_id ausente ou duplicado.`);
    else segIds.add(g.segment_id);
    if (!normalizedOk(g.normalized_geometry)) e.push(`${w}: normalized_geometry inválida.`);
    for (const key of ["start_node_id", "end_node_id"] as const) if (g[key] !== undefined && !isStr(g[key])) e.push(`${w}: ${key} inválido.`);
    if (g.original_geometry !== undefined && !lineString(g.original_geometry)) e.push(`${w}: original_geometry inválida.`);
    if (g.oriented_geometry !== undefined && !lineString(g.oriented_geometry)) e.push(`${w}: oriented_geometry inválida.`);
    if (g.ramp !== undefined && !boolOrNull(g.ramp)) e.push(`${w}: ramp deve ser booleano ou null.`);
    if (g.slope_direction !== undefined && !slopeOk(g.slope_direction)) e.push(`${w}: slope_direction inválido.`);
    for (const k of OPTIONAL_FLAGS) if (g[k] !== undefined && !boolOrNull(g[k])) e.push(`${w}: ${k} deve ser booleano ou null.`);
    const flags: Partial<ReviewContextSegment> = {};
    for (const k of ["ramp", ...OPTIONAL_FLAGS] as const) if (boolOrNull(g[k])) flags[k] = g[k];
    if (g.slope_direction !== undefined && slopeOk(g.slope_direction)) flags.slope_direction = g.slope_direction;
    if (isStr(g.segment_id) && normalizedOk(g.normalized_geometry)) contextSegments.push({ ...flags, segment_id: g.segment_id, normalized_geometry: g.normalized_geometry, ...(isStr(g.start_node_id) ? { start_node_id: g.start_node_id } : {}), ...(isStr(g.end_node_id) ? { end_node_id: g.end_node_id } : {}) });
  });
  const routeSectionIds = new Set(route?.section_ids ?? []);
  const routeInstructionIds = new Set(route?.instruction_ids ?? []);
  const sectionIds = new Set<string>();
  (Array.isArray(s.sections) ? s.sections : []).forEach((x: unknown, i: number) => {
    const w = `sections[${i}]`;
    if (!isObj(x)) { e.push(`${w}: deve ser objeto.`); return; }
    if (!isStr(x.id)) e.push(`${w}: id ausente.`);
    else {
      if (sectionIds.has(x.id)) e.push(`${w}: id duplicado.`);
      sectionIds.add(x.id);
      if (!routeSectionIds.has(x.id)) e.push(`${w}: seção não pertence ao trajeto no manifesto.`);
    }
    if (!isStr(x.title)) e.push(`${w}: title ausente.`);
    if (!Array.isArray(x.instruction_ids) || x.instruction_ids.some((id: unknown) => !isStr(id))) e.push(`${w}: instruction_ids inválido.`);
  });
  const instrIds = new Set<string>();
  (Array.isArray(s.instructions) ? s.instructions : []).forEach((x: unknown, i: number) => {
    const w = `instructions[${i}]`;
    if (!isObj(x)) { e.push(`${w}: deve ser objeto.`); return; }
    if (!isStr(x.id)) e.push(`${w}: id ausente.`);
    else {
      if (instrIds.has(x.id)) e.push(`${w}: id duplicado.`);
      instrIds.add(x.id);
      if (!routeInstructionIds.has(x.id)) e.push(`${w}: instrução não pertence ao trajeto no manifesto.`);
    }
    if (!isStr(x.text)) e.push(`${w}: text ausente.`);
    if (x.section_id !== undefined && !sectionIds.has(x.section_id)) e.push(`${w}: section_id inexistente no esquema.`);
    if (x.segment_id !== undefined && !segIds.has(x.segment_id)) e.push(`${w}: segment_id inexistente no esquema.`);
  });
  if (s.description !== undefined) {
    if (!isObj(s.description)) e.push("description deve ser objeto.");
    else {
      for (const k of ["origin", "destination", "route_text", "notes"] as const) if (s.description[k] !== undefined && !isStr(s.description[k])) e.push(`description.${k} inválido.`);
      if (s.description.ordered_segment_numbers !== undefined) {
      if (!Array.isArray(s.description.ordered_segment_numbers) || s.description.ordered_segment_numbers.some((n: unknown) => !isFin(n))) e.push("description.ordered_segment_numbers inválido.");
      else s.description.ordered_segment_numbers.forEach((n: number) => { if (!segNumbers.has(n)) e.push(`description.ordered_segment_numbers: segmento ${n} inexistente.`); });
    }
  }
  }
  const audioIds = new Set(m.audio.map(a => a.id));
  if (!Array.isArray(s.audio_refs)) e.push("audio_refs ausente.");
  else s.audio_refs.forEach((a: unknown, i: number) => {
    const w = `audio_refs[${i}]`;
    if (!isObj(a)) { e.push(`${w}: deve ser objeto.`); return; }
    if (!isStr(a.id) || !audioIds.has(a.id)) e.push(`${w}: id inexistente no manifesto.`);
    if (!isStr(a.path) || !isSafeEntryPath(a.path)) e.push(`${w}: path inseguro.`);
    if (typeof a.sha256 !== "string" || !HEX64.test(a.sha256)) e.push(`${w}: sha256 inválido.`);
    if (a.text_hash !== undefined && (typeof a.text_hash !== "string" || !HEX64.test(a.text_hash))) e.push(`${w}: text_hash inválido.`);
  });
  return e.length ? { ok: false, errors: e } : { ok: true, scheme: { ...s, context_segments: contextSegments } as ReviewScheme };
}

// ----- Grid math: fixed grid, origin top-left, columns A..Z, rows 1..N. Zoom never changes the cell. -----
export function columnLabel(col: number): string {
  return String.fromCharCode(65 + col); // 0 -> A ... 25 -> Z
}
export function cellLabel(col: number, row: number): string {
  return `${columnLabel(col)}${row + 1}`;
}
/** Cell at normalized point; u/v = 1 lands in the last cell, internal borders use floor. */
export function gridCellAt(grid: ReviewGrid, u: number, v: number): { col: number; row: number; label: string } {
  const col = Math.min(Math.floor(u * grid.columns), grid.columns - 1);
  const row = Math.min(Math.floor(v * grid.rows), grid.rows - 1);
  return { col, row, label: cellLabel(col, row) };
}
/** Normalized bounds [u0, v0, u1, v1] of a cell: the cell is an AREA, not its center point. */
export function cellBounds(grid: ReviewGrid, col: number, row: number): [number, number, number, number] {
  return [col / grid.columns, row / grid.rows, (col + 1) / grid.columns, (row + 1) / grid.rows];
}

