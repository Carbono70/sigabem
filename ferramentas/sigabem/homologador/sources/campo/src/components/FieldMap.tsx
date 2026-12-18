/** Mapa offline (OpenLayers). Carregado só no navegador via React.lazy. */
import { useEffect, useRef } from "react";
import "ol/ol.css";
import OlMap from "ol/Map";
import View from "ol/View";
import VectorLayer from "ol/layer/Vector";
import VectorSource from "ol/source/Vector";
import ImageLayer from "ol/layer/Image";
import ImageStatic from "ol/source/ImageStatic";
import GeoJSON from "ol/format/GeoJSON";
import Feature from "ol/Feature";
import { LineString, Point, Polygon } from "ol/geom";
import { circular } from "ol/geom/Polygon";
import { fromLonLat, toLonLat } from "ol/proj";
import { Style, Stroke, Fill, Circle as CircleStyle, Text, RegularShape } from "ol/style";
import { defaults as defaultControls, ScaleLine } from "ol/control";
import { boundingExtent } from "ol/extent";
import type { MapAssets } from "@/lib/db";
import type { Mission } from "@/lib/contract";

export type FieldMapProps = {
  assets: MapAssets | null;
  mission: Mission | null;
  highlightSegmentId?: string | null;
  selectedTargetId?: string | null;
  photographer?: { lon: number; lat: number; accuracy: number | null } | null;
  arrowDeg?: number | null;
  arrowLabel?: string;
  photoPoints?: { lon: number; lat: number; dir: number | null }[];
  onMapClick?: (lonLat: [number, number]) => void;
  onSegmentClick?: (id: string) => void;
  onTargetClick?: (id: string) => void;
  className?: string;
  ariaLabel?: string;
};

// Cores lidas dos tokens CSS do tema.
function token(name: string, fallback: string) {
  if (typeof window === "undefined") return fallback;
  const v = getComputedStyle(document.documentElement).getPropertyValue(name).trim();
  return v || fallback;
}

export default function FieldMap(props: FieldMapProps) {
  const el = useRef<HTMLDivElement>(null);
  const mapRef = useRef<OlMap | null>(null);
  const layers = useRef<{ bg: ImageLayer<ImageStatic>; ctx: VectorSource; seg: VectorSource; over: VectorSource } | null>(null);
  const cb = useRef(props);
  cb.current = props;
  const fitted = useRef<string>("");

  useEffect(() => {
    if (!el.current) return;
    const primary = token("--primary", "teal");
    const accent = token("--accent", "orange");
    const muted = token("--muted-foreground", "gray");
    const ctx = new VectorSource();
    const seg = new VectorSource();
    const over = new VectorSource();
    const bg = new ImageLayer<ImageStatic>();
    const map = new OlMap({
      target: el.current,
      controls: defaultControls({ attribution: false, rotate: false }).extend([new ScaleLine()]),
      layers: [
        bg,
        new VectorLayer({
          source: ctx,
          style: (f) => {
            const g = f.getGeometry()?.getType();
            const name = (f.get("name") as string) ?? "";
            if (g === "Polygon" || g === "MultiPolygon")
              return new Style({ fill: new Fill({ color: "rgba(120,120,110,0.12)" }), stroke: new Stroke({ color: muted, width: 1 }) });
            if (g === "Point" || g === "MultiPoint")
              return new Style({
                image: new CircleStyle({ radius: 3, fill: new Fill({ color: muted }) }),
                text: name ? new Text({ text: name, offsetY: -10, font: "12px sans-serif", fill: new Fill({ color: muted }) }) : undefined,
              });
            return new Style({ stroke: new Stroke({ color: muted, width: 1.5, lineDash: [4, 3] }) });
          },
        }),
        new VectorLayer({
          source: seg,
          style: (f) => {
            const hl = f.get("hl") as boolean;
            return [
              new Style({ stroke: new Stroke({ color: "rgba(255,255,255,0.9)", width: hl ? 11 : 7 }) }),
              new Style({
                stroke: new Stroke({ color: hl ? accent : primary, width: hl ? 7 : 4 }),
                text: new Text({
                  text: String(f.get("number") ?? ""),
                  placement: "line",
                  font: "bold 12px sans-serif",
                  fill: new Fill({ color: "#123" }),
                  stroke: new Stroke({ color: "#fff", width: 3 }),
                }),
              }),
            ];
          },
        }),
        new VectorLayer({
          source: over,
          style: (f) => {
            const kind = f.get("kind") as string;
            if (kind === "acc") return new Style({ fill: new Fill({ color: "rgba(40,120,200,0.15)" }), stroke: new Stroke({ color: "rgba(40,120,200,0.8)", width: 2 }) });
            if (kind === "me")
              return new Style({ image: new CircleStyle({ radius: 8, fill: new Fill({ color: "rgb(40,120,200)" }), stroke: new Stroke({ color: "#fff", width: 3 }) }) });
            if (kind === "arrow")
              return new Style({
                image: new RegularShape({ points: 3, radius: 14, rotation: ((f.get("deg") as number) * Math.PI) / 180, fill: new Fill({ color: accent }), stroke: new Stroke({ color: "#123", width: 2 }) }),
              });
            if (kind === "arrowline") return new Style({ stroke: new Stroke({ color: accent, width: 4 }) });
            if (kind === "ab")
              return new Style({
                image: new CircleStyle({ radius: 12, fill: new Fill({ color: "#123" }), stroke: new Stroke({ color: "#fff", width: 2 }) }),
                text: new Text({ text: f.get("label") as string, font: "bold 13px sans-serif", fill: new Fill({ color: "#fff" }) }),
              });
            if (kind === "photo")
              return new Style({ image: new CircleStyle({ radius: 4, fill: new Fill({ color: primary }), stroke: new Stroke({ color: "#fff", width: 1 }) }) });
            const sel = f.get("sel") as boolean;
            return new Style({
              image: new RegularShape({ points: 4, radius: sel ? 13 : 9, angle: Math.PI / 4, fill: new Fill({ color: sel ? accent : "#fff" }), stroke: new Stroke({ color: primary, width: 3 }) }),
              text: new Text({ text: f.get("label") as string, offsetY: -18, font: "bold 12px sans-serif", fill: new Fill({ color: "#123" }), stroke: new Stroke({ color: "#fff", width: 3 }) }),
            });
          },
        }),
      ],
      view: new View({ center: fromLonLat([-43.133, -22.903]), zoom: 16, maxZoom: 22 }),
    });
    map.on("singleclick", (e) => {
      const p = cb.current;
      let handled = false;
      map.forEachFeatureAtPixel(e.pixel, (f) => {
        if (handled) return;
        if (f.get("kind") === "target" && p.onTargetClick) {
          p.onTargetClick(f.get("id") as string);
          handled = true;
        } else if (f.get("segId") && p.onSegmentClick && !p.onMapClick) {
          p.onSegmentClick(f.get("segId") as string);
          handled = true;
        }
      }, { hitTolerance: 8 });
      if (!handled && p.onMapClick) {
        const ll = toLonLat(e.coordinate);
        p.onMapClick([ll[0]!, ll[1]!]);
      }
    });
    mapRef.current = map;
    layers.current = { bg, ctx, seg, over };
    return () => {
      map.setTarget(undefined);
      mapRef.current = null;
    };
  }, []);

  // Fundo e contexto
  useEffect(() => {
    const L = layers.current;
    if (!L) return;
    L.ctx.clear();
    if (props.assets?.geojson) {
      try {
        L.ctx.addFeatures(new GeoJSON().readFeatures(props.assets.geojson, { dataProjection: "EPSG:4326", featureProjection: "EPSG:3857" }));
      } catch {
        /* geojson já validado na importação */
      }
    }
    let url: string | null = null;
    if (props.assets?.background && props.assets.backgroundBlob) {
      url = URL.createObjectURL(props.assets.backgroundBlob);
      L.bg.setSource(new ImageStatic({ url, imageExtent: props.assets.background.extent, projection: "EPSG:4326" }));
    } else L.bg.setSource(null);
    return () => {
      if (url) URL.revokeObjectURL(url);
    };
  }, [props.assets]);

  // Segmentos e alvos
  useEffect(() => {
    const L = layers.current;
    const map = mapRef.current;
    if (!L || !map) return;
    L.seg.clear();
    const m = props.mission;
    if (!m) return;
    for (const s of m.segments) {
      const f = new Feature(new LineString(s.geometry.coordinates.map((c) => fromLonLat([c[0]!, c[1]!]))));
      f.setProperties({ segId: s.id, number: s.number, hl: s.id === props.highlightSegmentId });
      L.seg.addFeature(f);
    }
    const key = m.id;
    if (fitted.current !== key) {
      fitted.current = key;
      const pts = [
        ...m.segments.flatMap((s) => s.geometry.coordinates.map((c) => fromLonLat([c[0]!, c[1]!]))),
        ...m.photo_targets.map((t) => fromLonLat(t.coordinate)),
      ];
      if (pts.length) map.getView().fit(boundingExtent(pts), { padding: [40, 40, 40, 40], maxZoom: 19 });
    }
  }, [props.mission, props.highlightSegmentId]);

  // Sobreposições
  useEffect(() => {
    const L = layers.current;
    const map = mapRef.current;
    if (!L || !map) return;
    L.over.clear();
    const m = props.mission;
    if (m && props.highlightSegmentId) {
      const s = m.segments.find((x) => x.id === props.highlightSegmentId);
      if (s) {
        const c = s.geometry.coordinates;
        const a = c[0]!, b = c[c.length - 1]!;
        for (const [lbl, pt] of [["A", a], ["B", b]] as const) {
          const f = new Feature(new Point(fromLonLat([pt[0]!, pt[1]!])));
          f.setProperties({ kind: "ab", label: lbl });
          L.over.addFeature(f);
        }
        map.getView().fit(new LineString(c.map((p) => fromLonLat([p[0]!, p[1]!]))).getExtent(), { padding: [60, 60, 60, 60], maxZoom: 20, duration: 250 });
      }
    }
    if (m) {
      for (const t of m.photo_targets) {
        const f = new Feature(new Point(fromLonLat(t.coordinate)));
        f.setProperties({ kind: "target", id: t.id, label: t.label, sel: t.id === props.selectedTargetId });
        L.over.addFeature(f);
      }
    }
    for (const p of props.photoPoints ?? []) {
      const f = new Feature(new Point(fromLonLat([p.lon, p.lat])));
      f.setProperties({ kind: "photo" });
      L.over.addFeature(f);
    }
    const ph = props.photographer;
    if (ph) {
      if (ph.accuracy && ph.accuracy > 0) {
        const poly = circular([ph.lon, ph.lat], ph.accuracy, 48).transform("EPSG:4326", "EPSG:3857") as Polygon;
        const f = new Feature(poly);
        f.set("kind", "acc");
        L.over.addFeature(f);
      }
      const me = new Feature(new Point(fromLonLat([ph.lon, ph.lat])));
      me.set("kind", "me");
      L.over.addFeature(me);
      if (props.arrowDeg != null) {
        const res = map.getView().getResolution() ?? 1;
        const len = res * 70;
        const start = fromLonLat([ph.lon, ph.lat]);
        const r = (props.arrowDeg * Math.PI) / 180;
        const end = [start[0]! + Math.sin(r) * len, start[1]! + Math.cos(r) * len];
        const line = new Feature(new LineString([start, end]));
        line.set("kind", "arrowline");
        const head = new Feature(new Point(end));
        head.setProperties({ kind: "arrow", deg: props.arrowDeg });
        L.over.addFeatures([line, head]);
      }
      if (props.selectedTargetId) {
        // garante fotógrafo e alvo visíveis
        const t = m?.photo_targets.find((x) => x.id === props.selectedTargetId);
        if (t) map.getView().fit(boundingExtent([fromLonLat([ph.lon, ph.lat]), fromLonLat(t.coordinate)]), { padding: [80, 80, 80, 80], maxZoom: 20 });
      }
    }
  }, [props.mission, props.highlightSegmentId, props.selectedTargetId, props.photographer, props.arrowDeg, props.photoPoints]);

  return (
    <div
      ref={el}
      role="application"
      aria-label={props.ariaLabel ?? "Mapa offline da missão"}
      className={props.className ?? "h-full w-full"}
    />
  );
}
