/** Names are taken only from supplied attributes, never inferred from an ID. */
export function featureName(properties: Record<string, unknown>) {
  for (const key of ["name", "nome", "label", "building_name", "nome_edificacao", "title"]) {
    const value = properties[key];
    if (typeof value === "string" && value.trim()) return value.trim();
  }
  return "";
}
export function packageHasNames(geojson: unknown): boolean {
  if (!geojson || typeof geojson !== "object" || !("features" in geojson)) return false;
  const features = geojson.features;
  return Array.isArray(features) && features.some(f => f && typeof f.properties === "object" && f.properties && featureName(f.properties));
}
/** Canvas gets resolved sRGB bytes, not an unsupported CSS color expression. */
export function canvasToken(root: HTMLElement, name: string) {
  const probe = document.createElement("span");
  probe.style.color = `var(--${name})`;
  root.appendChild(probe);
  const resolved = getComputedStyle(probe).color;
  probe.remove();
  const canvas = document.createElement("canvas");
  canvas.width = canvas.height = 1;
  const ctx = canvas.getContext("2d");
  if (!ctx) return resolved;
  ctx.fillStyle = resolved;
  ctx.fillRect(0, 0, 1, 1);
  const [r, g, b, a] = ctx.getImageData(0, 0, 1, 1).data;
  return [r ?? 0, g ?? 0, b ?? 0, (a ?? 255) / 255];
}
