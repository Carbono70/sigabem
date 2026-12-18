// Review location v1: optional marking on a validated review scheme.
// A cell is an AREA (position_normalized null, uncertainty cell_area); pointer/keyboard marks
// are approximate points with u/v in [0,1] plus their cell. Coordinates never imply GPS.
import { cellBounds, gridCellAt, type ReviewScheme } from "./scheme";

export interface ReviewLocation {
  schema_version: 1;
  scheme_id: string;
  scheme_version: string;
  scheme_sha256: string;
  coordinate_system: ReviewScheme["coordinate_system"];
  extent: ReviewScheme["extent"];
  orientation: ReviewScheme["orientation"];
  grid: ReviewScheme["grid"];
  method: "cell" | "pointer" | "keyboard";
  cell: string;
  position_normalized: [number, number] | null;
  uncertainty:
    | { kind: "cell_area"; normalized_bounds: [number, number, number, number] }
    | { kind: "approximate_point" };
  source_geometry_refs: string[];
  description: string;
}

const referential = (scheme: ReviewScheme, schemeSha256: string) => ({
  schema_version: 1 as const,
  scheme_id: scheme.scheme_id,
  scheme_version: scheme.scheme_version,
  scheme_sha256: schemeSha256,
  coordinate_system: scheme.coordinate_system,
  extent: scheme.extent,
  orientation: scheme.orientation,
  grid: scheme.grid,
});

/** Cell chosen as an area (accessible column/row selection). */
export function locationFromCell(scheme: ReviewScheme, schemeSha256: string, col: number, row: number, description: string): ReviewLocation {
  const bounds = cellBounds(scheme.grid, col, row);
  return {
    ...referential(scheme, schemeSha256),
    method: "cell",
    cell: gridCellAt(scheme.grid, (bounds[0] + bounds[2]) / 2, (bounds[1] + bounds[3]) / 2).label,
    position_normalized: null,
    uncertainty: { kind: "cell_area", normalized_bounds: bounds },
    source_geometry_refs: [],
    description,
  };
}

/** Approximate point from pointer (click/touch) or keyboard crosshair; keeps the containing cell. */
export function locationFromPoint(scheme: ReviewScheme, schemeSha256: string, u: number, v: number, method: "pointer" | "keyboard", description: string): ReviewLocation {
  const cu = Math.min(Math.max(u, 0), 1);
  const cv = Math.min(Math.max(v, 0), 1);
  return {
    ...referential(scheme, schemeSha256),
    method,
    cell: gridCellAt(scheme.grid, cu, cv).label,
    position_normalized: [cu, cv],
    uncertainty: { kind: "approximate_point" },
    source_geometry_refs: [],
    description,
  };
}

/** Structural check for a stored/restored location; never trusts passthrough data. */
export function locationErrors(input: unknown): string[] {
  const e: string[] = [];
  const isObj = (v: unknown): v is Record<string, unknown> => typeof v === "object" && v !== null && !Array.isArray(v);
  if (!isObj(input)) return ["Marcação guardada inválida."];
  const l = input;
  if (l["schema_version"] !== 1) e.push("schema_version da marcação deve ser 1.");
  for (const k of ["scheme_id", "scheme_version", "scheme_sha256", "cell"] as const) if (typeof l[k] !== "string" || !l[k]) e.push(`Marcação sem ${k}.`);
  const sha = l["scheme_sha256"];
  if (typeof sha === "string" && !/^[0-9a-fA-F]{64}$/.test(sha)) e.push("scheme_sha256 inválido.");
  if (l["method"] !== "cell" && l["method"] !== "pointer" && l["method"] !== "keyboard") e.push("method inválido.");
  const p = l["position_normalized"];
  if (p !== null && !(Array.isArray(p) && p.length === 2 && p.every(n => typeof n === "number" && Number.isFinite(n) && n >= 0 && n <= 1))) e.push("position_normalized inválido.");
  if (!isObj(l["uncertainty"]) || (l["uncertainty"]["kind"] !== "cell_area" && l["uncertainty"]["kind"] !== "approximate_point")) e.push("uncertainty inválida.");
  const u = l["uncertainty"];
  if (isObj(u) && u["kind"] === "cell_area") {
    const b = u["normalized_bounds"];
    if (!(Array.isArray(b) && b.length === 4 && b.every(n => typeof n === "number" && Number.isFinite(n) && n >= 0 && n <= 1))) e.push("normalized_bounds inválido.");
  }
  if (l["method"] === "cell" && p !== null) e.push("Marcação por célula não pode ter ponto.");
  return e;
}

