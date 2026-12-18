import type { StoredPackage } from "@/lib/package/importer";
import { mapName } from "@/lib/prototype";
import { mapByteSize, mapCounts, mapLocation, mapStage } from "@/lib/map-info";
import { APP_VERSION, safeVoiceSource } from "@/lib/package/compatibility";

export function MapInformation({ pkg }: { pkg: StoredPackage }) {
  const m = pkg.manifest, counts = mapCounts(m), bytes = mapByteSize(pkg);
  const fields = [
    ["Instituição",m.map_info?.institution?.trim() || "Não informado"],
    ["Descrição",m.map_info?.description?.trim() || "Não informado"],
    ["Data de criação",m.map_info?.created_at || "Não informado"],
    ["Pontos de interesse (POIs)",counts.pois], ["Rotas",counts.routes],
    ["Trechos",counts.sections], ["Instruções",counts.instructions], ["Áudios",counts.audio],
    ["Tamanho do arquivo",bytes === undefined ? "Não informado" : `${bytes.toLocaleString("pt-BR")} bytes`],
    ["Mapa",m.package_id], ["Gerado em",m.generated_at], ["Revisão de origem",String(m.source_revision)], ["Arquivo",pkg.fileName],
    ["Versão do aplicativo",APP_VERSION], ["Esquema do mapa",m.schema_version],
    ["Aplicativo requerido",m.compatibility?.app_id ?? "Não informado"],
    ["Versão mínima do aplicativo",m.compatibility?.min_app_version ?? "Não informado"],
    ["Recursos requeridos",m.compatibility?.required_features.join(", ") || "Não informado"],
    ["Voz",m.voice_info?.name ?? "Não informado"], ["Idioma da voz",m.voice_info?.locale ?? "Não informado"],
    ["Motor da voz",m.voice_info?.engine ?? "Não informado"], ["Atribuição",m.voice_info?.attribution ?? "Não informado"],
    ["Licença da voz",m.voice_info?.license ?? "Não informado"], ["Restrição de uso",m.voice_info?.use_restriction ?? "Não informado"],
    ["Revisão do modelo",m.voice_info?.model_revision ?? "Não informado"],
    ["SHA256 do modelo",m.voice_info?.model_sha256 ?? "Não informado"],
    ["SHA256 da configuração",m.voice_info?.config_sha256 ?? "Não informado"],
  ];
  return <div className="space-y-2"><h2 className="text-xl font-bold">{mapName(m)}</h2><p className="font-semibold">Versão {m.package_version}</p><p><span className="font-semibold">Local: </span>{mapLocation(m)}</p><p className="text-sm font-semibold">{mapStage(m)}</p><details className="support-details"><summary>Informações do mapa</summary><dl className="package-info grid gap-2 mt-2 text-sm">{fields.map(([label,value]) => <div key={String(label)} className="contents"><dt className="font-semibold">{label}</dt><dd className="break-all">{value}</dd></div>)}<dt className="font-semibold">Fonte da voz</dt><dd className="break-all">{safeVoiceSource(m.voice_info?.source_url) ? <a href={m.voice_info.source_url} target="_blank" rel="noopener noreferrer" className="underline">{m.voice_info.source_url}</a> : "Não informado"}</dd></dl></details></div>;
}