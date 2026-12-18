// Own SVG only. Viewbox crops the scene, never the fixed global grid or saved coordinates.
import { useEffect, useId, useMemo, useRef, useState } from "react";
import { Check, X } from "lucide-react";
import { Button } from "@/components/ui/button";
import { buildingPath, cellBounds, columnLabel, gridCellAt, isSelectionTap, normalizedFromPlane, schemePlane, schemeViewport, triStateText, type ReviewScheme } from "@/lib/review/scheme";
import { locationFromCell, type ReviewLocation } from "@/lib/review/location";
const ZOOMS = [1, 1.5, 3] as const;
export function SchemeMarker({ scheme, schemeSha256, highlightSegmentIds, value, onChange, disabled, description }: {
  scheme: ReviewScheme; schemeSha256: string; highlightSegmentIds: ReadonlySet<string>; value: ReviewLocation | null;
  onChange: (loc: ReviewLocation | null) => void; disabled?: boolean; description: string;
}) {
  const [zoom, setZoom] = useState<(typeof ZOOMS)[number]>(1);
  const [view, setView] = useState<"section" | "route">("section");
  const [selCol, setSelCol] = useState(0); const [selRow, setSelRow] = useState(0);
  const [keyboardFallback, setKeyboardFallback] = useState(false);
  const svgRef = useRef<SVGSVGElement>(null);
  const gesture = useRef<{ id: number; x: number; y: number; moved: boolean; scrollX: number; scrollY: number } | null>(null);
  const viewportRef = useRef<HTMLDivElement>(null);
  const markerId = useId(); const grid = scheme.grid;
  const linked = scheme.segments.some(s => highlightSegmentIds.has(s.segment_id));
  const plane = schemePlane(scheme);
  const sectionView = view === "section" && linked;
  const scale = sectionView ? 2 * zoom : 1;
  const viewport = schemeViewport(scheme, highlightSegmentIds, sectionView, zoom);
  const viewportKey = viewport.join(" ");
  useEffect(() => {
    const el = viewportRef.current; if (!el) return;
    const center = () => {
      el.scrollLeft = viewport[0] / plane.width * el.clientWidth * scale;
      el.scrollTop = viewport[1] / plane.height * el.clientHeight * scale;
    };
    center();
    const observer = typeof ResizeObserver !== "undefined" ? new ResizeObserver(center) : null;
    observer?.observe(el); return () => observer?.disconnect();
    // Recenter only when view/scale/section or window size changes, never on selection.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [viewportKey, scale]);
  const points = (geometry: [number, number][]) => geometry.map(([u,v]) => `${u*plane.width},${v*plane.height}`).join(" ");
  const cols = Array.from({ length: grid.columns }, (_, i) => i); const rows = Array.from({ length: grid.rows }, (_, i) => i);
  const bounds = useMemo(() => {
    if (!value) return null;
    if (value.uncertainty.kind === "cell_area") return value.uncertainty.normalized_bounds;
    const p = value.position_normalized;
    if (!p) return null;
    const c = gridCellAt(grid, p[0], p[1]); return cellBounds(grid, c.col, c.row);
  }, [value, grid]);
  const selectAt = (e: React.PointerEvent<SVGSVGElement>) => {
    const svg = svgRef.current; const ctm = svg?.getScreenCTM();
    if (!svg || !ctm) return;
    const point = svg.createSVGPoint(); point.x = e.clientX; point.y = e.clientY;
    const global = point.matrixTransform(ctm.inverse()); const [u, v] = normalizedFromPlane(scheme, global.x, global.y);
    if (u < 0 || u > 1 || v < 0 || v > 1) return;
    const cell = gridCellAt(grid, u, v); onChange(locationFromCell(scheme, schemeSha256, cell.col, cell.row, description));
  };
  const first = scheme.segments[0]; const last = scheme.segments[scheme.segments.length - 1];
  const start = first?.normalized_geometry[0]; const end = last?.normalized_geometry[last.normalized_geometry.length - 1];
  return <div className="space-y-2 review-marker">
    <div className="review-tools" role="group" aria-label="Vista e zoom do esquema">
      <Button type="button" size="sm" variant={view === "section" && linked ? "default" : "outline"} aria-pressed={view === "section" && linked} disabled={disabled || !linked} onClick={() => { setView("section"); setZoom(1); }}>Trecho</Button>
      <Button type="button" size="sm" variant={view === "route" || !linked ? "default" : "outline"} aria-pressed={view === "route" || !linked} disabled={disabled} onClick={() => { setView("route"); setZoom(1); }}>Trajeto</Button>
      {sectionView && ZOOMS.map(z => <Button key={z} type="button" size="sm" variant={zoom === z ? "default" : "outline"} aria-label={`Zoom ${String(z).replace(".", ",")}×`} aria-pressed={zoom === z} disabled={disabled} onClick={() => setZoom(z)}>{String(z).replace(".", ",")}×</Button>)}
    </div>
    {!linked && <p className="text-sm">Sem vínculo com o trecho atual: mostrando o trajeto completo.</p>}
    {!plane.known && <p className="text-sm">Proporção física não disponível para este sistema de coordenadas; exibindo os eixos normalizados.</p>}
    <div ref={viewportRef} className="review-scheme-viewport overflow-auto border-2 rounded-md bg-card" style={{ aspectRatio: `${plane.width} / ${plane.height}` }} onScroll={() => { if (gesture.current) gesture.current.moved = true; }}>
      <svg ref={svgRef} viewBox={`0 0 ${plane.width} ${plane.height}`} width={`${scale * 100}%`} className="block review-scheme-svg" style={{ aspectRatio: `${plane.width} / ${plane.height}` }} role="img" aria-label={`Esquema do trajeto com grade de ${grid.columns} colunas por ${grid.rows} linhas. Toque para selecionar uma célula.`}
        onPointerDown={e => { if (!disabled && e.isPrimary !== false && e.button === 0) gesture.current = { id: e.pointerId, x: e.clientX, y: e.clientY, moved: false, scrollX: viewportRef.current?.scrollLeft ?? 0, scrollY: viewportRef.current?.scrollTop ?? 0 }; }}
        onPointerMove={e => { const g = gesture.current; const el = viewportRef.current; if (g && Math.hypot(e.clientX - g.x, e.clientY - g.y) > 8) g.moved = true; if (g?.moved && e.pointerType === "mouse" && el) { el.scrollLeft = g.scrollX - (e.clientX - g.x); el.scrollTop = g.scrollY - (e.clientY - g.y); } }}
        onPointerCancel={() => { gesture.current = null; }}
        onPointerLeave={() => { gesture.current = null; }}
        onPointerUp={e => { const g = gesture.current; gesture.current = null; if (!disabled && g?.id === e.pointerId && isSelectionTap(g, e.clientX, e.clientY) && g.scrollX === (viewportRef.current?.scrollLeft ?? 0) && g.scrollY === (viewportRef.current?.scrollTop ?? 0)) selectAt(e); }}>
        <defs>{[false, true].map(current => <marker key={String(current)} id={`${markerId}-${current}`} viewBox="0 0 10 10" refX="8" refY="5" markerUnits="userSpaceOnUse" markerWidth="3" markerHeight="3" orient="auto-start-reverse"><path d="M0 0 L10 5 L0 10 Z" className={current ? "scheme-arrow-current" : "scheme-arrow"} /></marker>)}</defs>
        {scheme.buildings?.map(b => <path key={b.building_id} d={buildingPath(b, plane)} fillRule="evenodd" className="scheme-building">{b.name && <title>{b.name}</title>}</path>)}
        {scheme.context_segments.map(s => <polyline key={s.segment_id} points={points(s.normalized_geometry)} fill="none" className="scheme-context" strokeWidth={.9} strokeDasharray="1 1" />)}
        {cols.slice(1).map(c => <line key={`c${c}`} x1={c*plane.width/grid.columns} y1={0} x2={c*plane.width/grid.columns} y2={plane.height} className="scheme-grid" />)}
        {rows.slice(1).map(r => <line key={`r${r}`} x1={0} y1={r*plane.height/grid.rows} x2={plane.width} y2={r*plane.height/grid.rows} className="scheme-grid" />)}
        {cols.map(c => <text key={`cl${c}`} x={(c+.5)*plane.width/grid.columns} y={1.8} textAnchor="middle" className="scheme-grid-label">{columnLabel(c)}</text>)}
        {rows.map(r => <text key={`rl${r}`} x={.5} y={(r+.5)*plane.height/grid.rows} className="scheme-grid-label">{r+1}</text>)}
        {scheme.segments.map(s => { const current = highlightSegmentIds.has(s.segment_id); return <polyline key={s.segment_id} points={points(s.normalized_geometry)} fill="none" className={current ? "scheme-segment-current" : "scheme-segment"} strokeWidth={current ? 1.8 : .9} strokeDasharray={s.ramp === true ? "2 1.2" : undefined} markerEnd={`url(#${markerId}-${current})`} strokeLinecap="round" strokeLinejoin="round" />; })}
        {start && <circle cx={start[0]*plane.width} cy={start[1]*plane.height} r={1.5} className="scheme-node"><title>{scheme.description?.origin ?? first?.start_node_id}</title></circle>}
        {end && <circle cx={end[0]*plane.width} cy={end[1]*plane.height} r={1.5} className="scheme-node"><title>{scheme.description?.destination ?? last?.end_node_id}</title></circle>}
        {bounds && <rect x={bounds[0]*plane.width} y={bounds[1]*plane.height} width={(bounds[2]-bounds[0])*plane.width} height={(bounds[3]-bounds[1])*plane.height} className="scheme-cell-selected" />}
      </svg>
    </div>
    <div className={`review-cell-controls ${keyboardFallback ? "review-keyboard-active" : ""}`} onFocusCapture={() => setKeyboardFallback(true)}>
      <label>Coluna<select value={selCol} disabled={disabled} onChange={e => setSelCol(Number(e.target.value))}>{cols.map(c => <option key={c} value={c}>{columnLabel(c)}</option>)}</select></label>
      <label>Linha<select value={selRow} disabled={disabled} onChange={e => setSelRow(Number(e.target.value))}>{rows.map(r => <option key={r} value={r}>{r+1}</option>)}</select></label>
      <Button type="button" variant="outline" size="sm" disabled={disabled} aria-label={`Selecionar célula ${columnLabel(selCol)}${selRow+1}`} onClick={() => onChange(locationFromCell(scheme, schemeSha256, selCol, selRow, description))}><Check aria-hidden /></Button>
    </div>
    {value && <div className="flex items-center gap-2"><p role="status" className="text-sm">{value.method === "cell" ? `Célula ${value.cell} selecionada` : `Célula ${value.cell} da marca legada (coordenadas preservadas)`}</p><Button type="button" variant="ghost" size="sm" aria-label="Limpar marcação" disabled={disabled} onClick={() => onChange(null)}><X aria-hidden /></Button></div>}
    <details className="text-sm"><summary>Contexto do esquema</summary><p>Direção: {scheme.orientation.route_direction}</p><ul>{scheme.segments.map(s => <li key={s.segment_id}>Segmento {s.number}: Rampa: {triStateText(s.ramp)}{triStateText(s.tactile_paving) ? ` · Piso tátil: ${triStateText(s.tactile_paving)}` : ""}</li>)}</ul></details>
  </div>;
}

