import { useEffect, useRef } from "react";
import Map from "ol/Map";
import View from "ol/View";
import Feature from "ol/Feature";
import Point from "ol/geom/Point";
import LineString from "ol/geom/LineString";
import { circular } from "ol/geom/Polygon";
import VectorLayer from "ol/layer/Vector";
import VectorSource from "ol/source/Vector";
import { fromLonLat } from "ol/proj";
import { Style, Stroke, Fill, Text, Circle as CircleStyle } from "ol/style";
import "ol/ol.css";
import type { Mission } from "@/lib/tactile/contract";
import type { Sample } from "@/lib/tactile/sensors";
import { canvasToken } from "@/lib/tactile/map-presentation";
import { createContextLayer } from "@/lib/tactile/context-layer";
export default function VectorViewport({
  geojson,
  mission,
  segmentId,
  gps,
  labels,
  reframe,
}: {
  geojson: unknown;
  mission: Mission;
  segmentId: string;
  gps: Sample | null;
  labels: boolean;
  reframe: number;
}) {
  const root = useRef<HTMLDivElement>(null),
    map = useRef<Map | null>(null),
    location = useRef(new VectorSource());
  const labelsRef = useRef(labels);
  labelsRef.current = labels;
  useEffect(() => {
    if (!root.current) return;
    const colors = new globalThis.Map<string, string | number[]>();
    const color = (n: string) => {
      const previous = colors.get(n);
      if (previous) return previous;
      const value = canvasToken(root.current ?? document.documentElement, n);
      colors.set(n, value);
      return value;
    };
    const context = createContextLayer(geojson, () => labelsRef.current, color);
    const segments = new VectorSource();
    for (const s of mission.segments)
      segments.addFeature(
        new Feature({
          geometry: new LineString(s.geometry.coordinates.map((p) => fromLonLat(p))),
          active: s.id === segmentId,
        }),
      );
    const active = mission.segments.find((s) => s.id === segmentId);
    if (!active) return;
    const coords = active.geometry.coordinates;
    const first = coords[0];
    if (!first) return;
    const ends = new VectorSource();
    const add = (p: [number, number] | undefined, label: string) => {
      if (p) ends.addFeature(new Feature({ geometry: new Point(fromLonLat(p)), label }));
    };
    add(coords[0], "A");
    add(coords[coords.length - 1], "B");
    const middle = Math.floor(coords.length / 2),
      a = coords[Math.max(0, middle - 1)],
      b = coords[middle];
    const arrow = new VectorSource();
    if (a && b) {
      const [ax = 0, ay = 0] = fromLonLat(a),
        [bx = 0, by = 0] = fromLonLat(b);
      arrow.addFeature(
        new Feature({
          geometry: new Point([(ax + bx) / 2, (ay + by) / 2]),
          angle:
            -Math.atan2(by - ay, bx - ax) +
            (mission.contexts[segmentId]?.direction === "B-A" ? Math.PI : 0),
        }),
      );
    }
    const view = new View({ center: fromLonLat(first), zoom: 19, maxZoom: 23 });
    const instance = new Map({
      target: root.current,
      view,
      controls: [],
      layers: [
        context,
        new VectorLayer({
          source: segments,
          style: (f) =>
            new Style({
              stroke: new Stroke({
                color: color(f.get("active") ? "primary" : "muted-foreground"),
                width: f.get("active") ? 7 : 2,
              }),
            }),
        }),
        new VectorLayer({
          source: arrow,
          style: (f) =>
            new Style({
              text: new Text({
                text: "➜",
                rotation: f.get("angle"),
                font: "bold 28px sans-serif",
                fill: new Fill({ color: color("accent") }),
                stroke: new Stroke({ color: color("foreground"), width: 1 }),
              }),
            }),
        }),
        new VectorLayer({
          source: ends,
          style: (f) =>
            new Style({
              image: new CircleStyle({ radius: 15, fill: new Fill({ color: color("nav") }) }),
              text: new Text({
                text: f.get("label"),
                font: "bold 17px sans-serif",
                fill: new Fill({ color: color("nav-foreground") }),
              }),
            }),
        }),
        new VectorLayer({
          source: location.current,
          style: (f) =>
            new Style({
              stroke: new Stroke({ color: color("primary"), width: 2, lineDash: [4, 5] }),
              image: f.get("fix")
                ? new CircleStyle({
                    radius: 6,
                    fill: new Fill({ color: color("accent") }),
                    stroke: new Stroke({ color: color("foreground"), width: 2 }),
                  })
                : undefined,
            }),
        }),
      ],
    });
    map.current = instance;
    view.fit(new LineString(coords.map((p) => fromLonLat(p))).getExtent(), {
      padding: [70, 70, 70, 70],
      maxZoom: 20,
    });
    const observer = new ResizeObserver(() => instance.updateSize());
    observer.observe(root.current);
    return () => {
      observer.disconnect();
      instance.setTarget(undefined);
      map.current = null;
    };
  }, [geojson, mission, segmentId]);
  useEffect(() => {
    map.current?.getLayers().item(0)?.changed();
  }, [labels]);
  useEffect(() => {
    const s = mission.segments.find((v) => v.id === segmentId);
    if (s)
      map.current
        ?.getView()
        .fit(new LineString(s.geometry.coordinates.map((p) => fromLonLat(p))).getExtent(), {
          padding: [70, 70, 70, 70],
          maxZoom: 20,
        });
  }, [reframe, mission, segmentId]);
  useEffect(() => {
    location.current.clear();
    if (
      !gps ||
      gps.longitude === undefined ||
      gps.latitude === undefined ||
      Date.now() - Date.parse(gps.timestamp) > 15000
    )
      return;
    location.current.addFeature(
      new Feature({ geometry: new Point(fromLonLat([gps.longitude, gps.latitude])), fix: true }),
    );
    if (gps.accuracy_m !== undefined && gps.accuracy_m > 0)
      location.current.addFeature(
        new Feature({
          geometry: circular([gps.longitude, gps.latitude], gps.accuracy_m, 64).transform(
            "EPSG:4326",
            "EPSG:3857",
          ),
        }),
      );
  }, [gps]);
  return (
    <div
      ref={root}
      className="h-full min-h-72 w-full bg-background"
      role="region"
      aria-label="Mapa vetorial offline do segmento"
    />
  );
}

