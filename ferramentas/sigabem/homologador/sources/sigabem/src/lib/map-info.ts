import type { Manifest } from "./package/schema";
import type { StoredPackage } from "./package/importer";

export function mapCounts(m: Manifest) {
  return { pois: m.pois.length, routes: m.routes.length, sections: m.sections.length, instructions: m.instructions.length, audio: m.audio.length };
}
export const mapLocation = (m: Manifest) => m.map_info?.location?.trim() || "Não informado";
export function mapStage(m: Manifest): string {
  if (m.publication_status === "interface_test") return "Teste da interface — roteiro em revisão";
  if (m.publication_status === "guidance") return "Orientação — elegibilidade conferida por trajeto";
  return `Estágio informado: ${m.publication_status}`;
}
export function mapByteSize(pkg: StoredPackage): number | undefined {
  const value = pkg.byteSize ?? pkg.distribution?.bytes;
  return typeof value === "number" && Number.isFinite(value) && value >= 0 ? value : undefined;
}
