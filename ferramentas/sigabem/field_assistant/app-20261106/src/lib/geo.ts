/** Utilitários geográficos e de orientação (puros, testáveis). */

export function normDeg(d: number): number {
  const r = d % 360;
  return r < 0 ? r + 360 : r + 0 === 0 ? 0 : r;
}

export function angDiff(a: number, b: number): number {
  const d = Math.abs(normDeg(a) - normDeg(b));
  return d > 180 ? 360 - d : d;
}

/** Rumo verdadeiro (graus) de p1 para p2, ambos [lon,lat]. */
export function bearing(p1: [number, number], p2: [number, number]): number {
  const toR = Math.PI / 180;
  const [l1, f1] = [p1[0] * toR, p1[1] * toR];
  const [l2, f2] = [p2[0] * toR, p2[1] * toR];
  const y = Math.sin(l2 - l1) * Math.cos(f2);
  const x = Math.cos(f1) * Math.sin(f2) - Math.sin(f1) * Math.cos(f2) * Math.cos(l2 - l1);
  return normDeg((Math.atan2(y, x) * 180) / Math.PI);
}

export function distanceM(p1: [number, number], p2: [number, number]): number {
  const R = 6371008.8;
  const toR = Math.PI / 180;
  const dF = (p2[1] - p1[1]) * toR;
  const dL = (p2[0] - p1[0]) * toR;
  const a = Math.sin(dF / 2) ** 2 + Math.cos(p1[1] * toR) * Math.cos(p2[1] * toR) * Math.sin(dL / 2) ** 2;
  return 2 * R * Math.asin(Math.sqrt(a));
}

/**
 * Azimute da câmera traseira (eixo -Z do aparelho) a partir de alpha/beta/gamma
 * (W3C DeviceOrientation, referencial Z-X'-Y''). Considera inclinação e rotação,
 * não apenas alpha. Retorna também a elevação do eixo da câmera (graus) para
 * descartar leituras quando a câmera aponta quase na vertical.
 */
export function cameraAzimuth(alpha: number, beta: number, gamma: number): { heading: number; elevation: number } {
  const r = Math.PI / 180;
  const a = alpha * r, b = beta * r, g = gamma * r;
  const cA = Math.cos(a), sA = Math.sin(a);
  const cB = Math.cos(b), sB = Math.sin(b);
  const cG = Math.cos(g), sG = Math.sin(g);
  // vetor -Z do aparelho no referencial terrestre (x=leste, y=norte, z=cima)
  const vx = -cA * sG - sA * sB * cG;
  const vy = -sA * sG + cA * sB * cG;
  const vz = -cB * cG;
  const heading = normDeg((Math.atan2(vx, vy) * 180) / Math.PI);
  const elevation = (Math.atan2(vz, Math.hypot(vx, vy)) * 180) / Math.PI;
  return { heading, elevation };
}

export const DIRECTION_NAMES: Record<number, string> = { 0: "Norte", 90: "Leste", 180: "Sul", 270: "Oeste" };
export const DIRECTION_SHORT: Record<number, string> = { 0: "N", 90: "L", 180: "S", 270: "O" };
export function dirLabel(d: number): string {
  return DIRECTION_NAMES[d] ?? `${Math.round(d)}°`;
}
export function dirShort(d: number): string {
  return DIRECTION_SHORT[d] ?? `${Math.round(d)}°`;
}

export const DIRECTION_TOLERANCE_DEG = 45;
