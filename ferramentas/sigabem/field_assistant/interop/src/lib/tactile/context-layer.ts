import GeoJSON from "ol/format/GeoJSON";
import Geometry from "ol/geom/Geometry";
import GeometryCollection from "ol/geom/GeometryCollection";
import VectorLayer from "ol/layer/Vector";
import VectorSource from "ol/source/Vector";
import { Style, Stroke, Fill, Text } from "ol/style";
import type { Color } from "ol/color";
import { featureName } from "./map-presentation";

function leaves(geometry: Geometry): Geometry[] {
  return geometry instanceof GeometryCollection
    ? geometry.getGeometries().flatMap(leaves)
    : [geometry];
}

/** Imported points supply labels only; dedicated navigation layers own symbols. */
export function createContextLayer(
  geojson: unknown,
  labels: () => boolean,
  color: (name: string) => Color | string,
) {
  const features = new GeoJSON().readFeatures(geojson, { featureProjection: "EPSG:3857" });
  // OpenLayers prioritizes feature styles over layer styles. Clear that override
  // on this display-only copy, never on the packaged GeoJSON.
  for (const feature of features) feature.setStyle(undefined);
  return new VectorLayer({
    source: new VectorSource({ features }),
    declutter: true,
    style: (feature) => {
      const geometry = feature.getGeometry();
      if (!(geometry instanceof Geometry)) return [];
      const name = labels() ? featureName(feature.getProperties()) : "";
      return leaves(geometry).flatMap((part) => {
        const type = part.getType();
        const point = type === "Point" || type === "MultiPoint";
        if (point && !name) return [];
        const polygon = type === "Polygon" || type === "MultiPolygon";
        return [new Style({
          geometry: part,
          stroke: point ? undefined : new Stroke({ color: color(polygon ? "muted-foreground" : "accent"), width: polygon ? 1.5 : 3 }),
          fill: polygon ? new Fill({ color: color("secondary") }) : undefined,
          text: name ? new Text({
            text: name,
            overflow: true,
            font: "14px Atkinson Hyperlegible",
            fill: new Fill({ color: color("foreground") }),
            stroke: new Stroke({ color: color("background"), width: 3 }),
          }) : undefined,
        })];
      });
    },
  });
}
