// Scheme marking for annotated mode: renders our own SVG from validated scheme data only
// (imported SVG/HTML is never executed). Fixed global grid: zoom/scroll never change a cell.
import { useId, useMemo, useRef, useState } from "react";
import { Button } from "@/components/ui/button";
import { cellBounds, cellLabel, columnLabel, gridCellAt, triStateText, type ReviewScheme } from "@/lib/review/scheme";
import { locationFromCell, locationFromPoint, type ReviewLocation } from "@/lib/review/location";

const SIZE = 100; // normalized drawing area (0..100); u/v stay 0..1
const ZOOMS = [1, 1.5, 2, 3] as const;

export function SchemeMarker(props: {
  scheme: ReviewScheme;
  schemeSha256: string;
  /** Real segment ids of the section/instructions being annotated; highlighted. */
  highlightSegmentIds: ReadonlySet<string>;
  value: ReviewLocation | null;
  onChange: (loc: ReviewLocation | null) => void;
  disabled?: boolean;
  description: string;
}) {
  const { scheme, schemeSha256, highlightSegmentIds, value, onChange, disabled, description } = props;
  const [zoom, setZoom] = useState<(typeof ZOOMS)[number]>(1);
  const [crosshair, setCrosshair] = useState<[number, number] | null>(null); // keyboard point mode
  const svgRef = useRef<SVGSVGElement>(null);
  const grid = scheme.grid;
  const markerId = useId();
  const firstSegment = scheme.segments[0];
  const lastSegment = scheme.segments[scheme.segments.length - 1];
  const start = firstSegment?.normalized_geometry[0];
  const end = lastSegment?.normalized_geometry[lastSegment.normalized_geometry.length - 1];

  const selectedBounds = useMemo(() => {
    if (!value) return null;
    if (value.uncertainty.kind === "cell_area") return value.uncertainty.normalized_bounds;
    const { col, row } = gridCellAt(grid, value.position_normalized?.[0] ?? 0, value.position_normalized?.[1] ?? 0);
    return cellBounds(grid, col, row);
  }, [value, grid]);

  const pointFromEvent = (e: React.PointerEvent<SVGSVGElement>) => {
    const rect = svgRef.current?.getBoundingClientRect(); // drawing area only: labels live outside the SVG
    if (!rect || rect.width === 0 || rect.height === 0) return;
    const u = (e.clientX - rect.left) / rect.width;
    const v = (e.clientY - rect.top) / rect.height;
    onChange(locationFromPoint(scheme, schemeSha256, u, v, "pointer", description));
  };

  const moveCrosshair = (du: number, dv: number) => {
    const cur = crosshair ?? [0.5, 0.5];
    const u = Math.min(Math.max(cur[0] + du / grid.columns, 0), 1);
    const v = Math.min(Math.max(cur[1] + dv / grid.rows, 0), 1);
    setCrosshair([u, v]);
  };

  const cols = Array.from({ length: grid.columns }, (_, i) => i);
  const rows = Array.from({ length: grid.rows }, (_, i) => i);
  const [selCol, setSelCol] = useState(0);
  const [selRow, setSelRow] = useState(0);

  return (
    <div className="space-y-3">
      <div className="control-grid" role="group" aria-label="Zoom do esquema">
        {ZOOMS.map(z => (
          <Button key={z} type="button" variant={zoom === z ? "default" : "outline"} aria-pressed={zoom === z} disabled={disabled} onClick={() => setZoom(z)}>
            {z === 1 ? "Zoom normal" : `Zoom ${String(z).replace(".", ",")}×`}
          </Button>
        ))}
      </div>
      <div className="overflow-auto rounded-md border-2 bg-card" style={{ maxHeight: "70vh" }}>
        <div style={{ width: `${zoom * 100}%`, minWidth: "100%" }}>
          <div className="grid" style={{ gridTemplateColumns: "auto 1fr" }}>
            <div aria-hidden />
            <div className="grid text-center text-sm font-semibold" style={{ gridTemplateColumns: `repeat(${grid.columns}, 1fr)` }} aria-hidden>
              {cols.map(c => <span key={c}>{columnLabel(c)}</span>)}
            </div>
            <div className="grid text-sm font-semibold content-stretch pr-1" style={{ gridTemplateRows: `repeat(${grid.rows}, 1fr)` }} aria-hidden>
              {rows.map(r => <span key={r} className="flex items-center justify-end">{r + 1}</span>)}
            </div>
            <svg
              ref={svgRef}
              viewBox={`0 0 ${SIZE} ${SIZE}`}
              className="block w-full touch-manipulation"
              style={{ aspectRatio: "1 / 1" }}
              role="img"
              aria-label={`Esquema do trajeto com grade de ${grid.columns} colunas por ${grid.rows} linhas. Toque para marcar um ponto aproximado.`}
              onPointerDown={e => { if (!disabled) pointFromEvent(e); }}
            >
              <defs><marker id={markerId} viewBox="0 0 10 10" refX="8" refY="5" markerWidth="4" markerHeight="4" orient="auto-start-reverse"><path d="M 0 0 L 10 5 L 0 10 z" className="scheme-arrow" /></marker></defs>
              {scheme.context_segments?.map(seg => <polyline key={seg.segment_id} points={seg.normalized_geometry.map(([u, v]) => `${u * SIZE},${v * SIZE}`).join(" ")} fill="none" className="scheme-context" strokeWidth={0.9} strokeDasharray="1 1" />)}
              {cols.slice(1).map(c => <line key={`c${c}`} x1={(c * SIZE) / grid.columns} y1={0} x2={(c * SIZE) / grid.columns} y2={SIZE} className="scheme-grid" />)}
              {rows.slice(1).map(r => <line key={`r${r}`} x1={0} y1={(r * SIZE) / grid.rows} x2={SIZE} y2={(r * SIZE) / grid.rows} className="scheme-grid" />)}
              {scheme.segments.map(seg => {
                const points = seg.normalized_geometry.map(([u, v]) => `${u * SIZE},${v * SIZE}`).join(" ");
                const current = highlightSegmentIds.has(seg.segment_id);
                return (
                  <polyline
                    key={seg.segment_id}
                    points={points}
                    fill="none"
                    className={current ? "scheme-segment-current" : "scheme-segment"}
                    strokeDasharray={seg.ramp === true ? "2 1.2" : undefined}
                    strokeWidth={current ? 1.8 : 0.9}
                    markerEnd={`url(#${markerId})`}
                    strokeLinecap="round"
                    strokeLinejoin="round"
                  />
                );
              })}
              {scheme.segments.flatMap(seg => {
                const point = seg.normalized_geometry[0];
                return point ? [<circle key={seg.segment_id} cx={point[0] * SIZE} cy={point[1] * SIZE} r={0.8} className="scheme-node"><title>{seg.start_node_id}</title></circle>] : [];
              })}
              {start && <circle cx={start[0] * SIZE} cy={start[1] * SIZE} r={1.5} className="scheme-node"><title>{scheme.description?.origin ?? firstSegment?.start_node_id}</title></circle>}
              {end && <circle cx={end[0] * SIZE} cy={end[1] * SIZE} r={1.5} className="scheme-node"><title>{scheme.description?.destination ?? lastSegment?.end_node_id}</title></circle>}
              {selectedBounds && (
                <rect
                  x={selectedBounds[0] * SIZE}
                  y={selectedBounds[1] * SIZE}
                  width={(selectedBounds[2] - selectedBounds[0]) * SIZE}
                  height={(selectedBounds[3] - selectedBounds[1]) * SIZE}
                  className="scheme-cell-selected"
                />
              )}
              {value?.position_normalized && (
                <circle cx={value.position_normalized[0] * SIZE} cy={value.position_normalized[1] * SIZE} r={1.6} className="scheme-point" />
              )}
              {crosshair && (
                <circle cx={crosshair[0] * SIZE} cy={crosshair[1] * SIZE} r={1.6} className="scheme-crosshair" fill="none" strokeWidth={0.7} />
              )}
            </svg>
          </div>
        </div>
      </div>
      <p className="text-sm">Direção: {scheme.orientation.route_direction}{scheme.description?.origin ? ` · Início: ${scheme.description.origin}` : ""}{scheme.description?.destination ? ` · Fim: ${scheme.description.destination}` : ""}</p>
      <ul className="flex flex-wrap gap-x-4 gap-y-1 text-sm" aria-label="Legenda">
        <li className="flex items-center gap-2"><span className="legend-line legend-current" aria-hidden />Trecho anotado</li>
        <li className="flex items-center gap-2"><span className="legend-line legend-other" aria-hidden />Demais segmentos</li>
        <li className="flex items-center gap-2"><span className="legend-line legend-context" aria-hidden />Ramos contextuais</li>
        <li className="flex items-center gap-2"><span className="legend-line legend-ramp" aria-hidden />Rampa</li>
        <li className="flex items-center gap-2"><span className="legend-cell" aria-hidden />Célula marcada</li>
      </ul>
      <details className="text-sm">
        <summary className="cursor-pointer font-semibold min-h-12 flex items-center">Dados informados por segmento</summary>
        <ul className="list-disc pl-6 space-y-1">
          {scheme.segments.map(seg => {
            const tactile = triStateText(seg.tactile_paving);
            return (
              <li key={seg.segment_id}>
                Segmento {seg.number}{highlightSegmentIds.has(seg.segment_id) ? " (trecho anotado)" : ""}: Rampa: {triStateText(seg.ramp)}
                {tactile ? ` · Piso tátil: ${tactile}` : ""}
              </li>
            );
          })}
        </ul>
      </details>
      <div className="space-y-2">
        <p className="font-semibold">Marcar por célula (coluna e linha)</p>
        <div className="control-grid items-end">
          <label className="space-y-1">Coluna
            <select className="w-full rounded-md border-2 p-3 min-h-12 bg-card" value={selCol} disabled={disabled} onChange={e => setSelCol(Number(e.target.value))}>
              {cols.map(c => <option key={c} value={c}>{columnLabel(c)}</option>)}
            </select>
          </label>
          <label className="space-y-1">Linha
            <select className="w-full rounded-md border-2 p-3 min-h-12 bg-card" value={selRow} disabled={disabled} onChange={e => setSelRow(Number(e.target.value))}>
              {rows.map(r => <option key={r} value={r}>{r + 1}</option>)}
            </select>
          </label>
          <Button type="button" variant="outline" disabled={disabled} onClick={() => onChange(locationFromCell(scheme, schemeSha256, selCol, selRow, description))}>
            Marcar área da célula {cellLabel(selCol, selRow)}
          </Button>
        </div>
      </div>
      <div className="space-y-2">
        <p className="font-semibold">Marcar ponto pelo teclado</p>
        <div className="control-grid">
          <Button type="button" variant="outline" disabled={disabled} onClick={() => setCrosshair(c => c ?? [0.5, 0.5])}>
            {crosshair ? "Mover ponto (setas)" : "Ativar ponto pelo teclado"}
          </Button>
          {crosshair && (
            <Button
              type="button"
              variant="outline"
              disabled={disabled}
              onKeyDown={e => {
                const step = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] }[e.key];
                if (step) { e.preventDefault(); moveCrosshair(step[0] ?? 0, step[1] ?? 0); }
                if (e.key === "Enter" || e.key === " ") { e.preventDefault(); onChange(locationFromPoint(scheme, schemeSha256, crosshair[0], crosshair[1], "keyboard", description)); setCrosshair(null); }
              }}
            >
              Enter marca em {gridCellAt(grid, crosshair[0], crosshair[1]).label}
            </Button>
          )}
        </div>
      </div>
      {value && (
        <div className="space-y-2">
          <p role="status" className="font-semibold">
            Marcação: célula {value.cell} ({value.uncertainty.kind === "cell_area" ? "área da célula" : "ponto aproximado"}). Não é coordenada de GPS.
          </p>
          <Button type="button" variant="outline" disabled={disabled} onClick={() => { onChange(null); setCrosshair(null); }}>Limpar marcação</Button>
        </div>
      )}
    </div>
  );
}
