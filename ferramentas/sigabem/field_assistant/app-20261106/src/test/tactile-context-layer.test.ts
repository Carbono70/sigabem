import { describe, expect, it, vi } from "vitest";
import GeoJSON from "ol/format/GeoJSON";
import Geometry from "ol/geom/Geometry";
import { Style, Circle, Fill } from "ol/style";
import { createContextLayer } from "../lib/tactile/context-layer";

const point = (name?: string) => ({ type: "Feature", properties: name ? { nome: name } : {}, geometry: { type: "Point", coordinates: [-43.131, -22.902] } });
const fixture = {
  type: "FeatureCollection",
  features: [
    ...Array.from({ length: 80 }, () => point()), point("Ponto fornecido"),
    { type: "Feature", properties: { name: "Pontos fornecidos" }, geometry: { type: "MultiPoint", coordinates: [[-43.131, -22.902], [-43.1309, -22.902]] } },
    { type: "Feature", properties: {}, geometry: { type: "Polygon", coordinates: [[[-43.131, -22.902], [-43.1309, -22.902], [-43.1309, -22.9019], [-43.131, -22.902]]] } },
    { type: "Feature", properties: {}, geometry: { type: "LineString", coordinates: [[-43.131, -22.902], [-43.1309, -22.9019]] } },
    { type: "Feature", properties: { nome: "Coleção fornecida" }, geometry: { type: "GeometryCollection", geometries: [point().geometry, { type: "MultiPoint", coordinates: [[-43.131, -22.902]] }, { type: "LineString", coordinates: [[-43.131, -22.902], [-43.1309, -22.9019]] }] } },
  ].map((feature, id) => ({ ...feature, id })),
};
function setup() {
  let labels = false;
  const layer = createContextLayer(fixture, () => labels, () => "#123456");
  const features = (layer.getSource()?.getFeatures() ?? []).sort((a, b) => Number(a.getId()) - Number(b.getId()));
  const styles = (index: number) => {
    const feature = features[index];
    const fn = feature?.getStyleFunction() ?? layer.getStyleFunction();
    if (!feature || !fn) throw new Error("Missing actual OpenLayers style");
    const result = fn(feature, 1);
    return Array.isArray(result) ? result : result ? [result] : [];
  };
  return { layer, features, styles, enable: () => { labels = true; } };
}
describe("tactile context OpenLayers styles (no imported point symbols)", () => {
  it("hides all anonymous/named Point and MultiPoint with text off, retaining polygon fill and line", () => {
    const { styles } = setup();
    for (let i = 0; i < 82; i++) expect(styles(i)).toEqual([]);
    expect(styles(82)[0]?.getFill()).toBeTruthy();
    expect(styles(82)[0]?.getStroke()?.getWidth()).toBe(1.5);
    expect(styles(83)[0]?.getStroke()?.getWidth()).toBe(3);
    expect(styles(84).map(s => { const g = s.getGeometry(); return g instanceof Geometry ? g.getType() : null; })).toEqual(["LineString"]);
  });
  it("renders supplied point names as Text without image/fill/stroke at initial and far resolution", () => {
    const { styles, enable, layer, features } = setup(); enable();
    for (const [i, name] of [[80, "Ponto fornecido"], [81, "Pontos fornecidos"]] as const) {
      const style = styles(i)[0];
      expect(style?.getText()?.getText()).toBe(name);
      expect(style?.getImage()).toBeNull(); expect(style?.getFill()).toBeNull(); expect(style?.getStroke()).toBeNull();
      const feature = features[i], fn = layer.getStyleFunction();
      if (!feature || !fn) throw new Error("Missing style");
      expect(fn(feature, 100)).toHaveLength(1);
    }
    expect(styles(0)).toEqual([]);
    expect(layer.getDeclutter()).toBeTruthy();
    for (const style of styles(84)) expect(style.getImage()).toBeNull();
    expect(styles(84).filter(s => { const g = s.getGeometry(); return g instanceof Geometry && g.getType().includes("Point"); }).every(s => !s.getStroke() && !!s.getText())).toBe(true);
  });
  it("clears feature style overrides on display copies without deleting packaged points", () => {
    const features = new GeoJSON().readFeatures(fixture);
    features[80]?.setStyle(new Style({ image: new Circle({ radius: 3, fill: new Fill({ color: "green" }) }) }));
    const spy = vi.spyOn(GeoJSON.prototype, "readFeatures").mockReturnValueOnce(features);
    try {
      const { features: displayed, styles } = setup();
      expect(displayed).toHaveLength(85);
      expect(displayed[80]?.getStyleFunction()).toBeUndefined();
      expect(styles(80)).toEqual([]);
      expect(fixture.features).toHaveLength(85);
    } finally { spy.mockRestore(); }
  });
});
