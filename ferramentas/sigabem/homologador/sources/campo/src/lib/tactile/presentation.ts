import type { Execution, Media, Mission } from "./contract";
export function walkingAlert(m: Mission, e: Execution, point: "A" | "B") {
  const start = e.direction === "B-A" ? "B" : "A";
  return (m.collection ? e.answers[`${point === start ? "start" : "end"}_alert`] : undefined)
    ?? e.answers[`alert_${point}`] ?? "unknown";
}
export function requestLabel(request: string) {
  const labels: Record<string, string> = {
    start_context_photo: "Foto de contexto inicial", end_context_photo: "Foto de contexto final",
    start_alert_photo: "Foto do alerta inicial", end_alert_photo: "Foto do alerta final",
    video: "Vídeo", wetness: "Umidade", tile_dimension: "Dimensão da placa",
  };
  if (request.startsWith("excluded_media:")) return "Evidência excluída da remessa";
  if (request.startsWith("occurrence_photo_")) return "Foto de ocorrência";
  return labels[request] ?? "Evidência solicitada";
}
export function mediaLabel(media: Media, direction: Execution["direction"]) {
  if (media.purpose === "video") return "Vídeo";
  if (media.purpose === "occurrence") return "Foto de ocorrência";
  const start = media.endpoint === (direction === "B-A" ? "B" : "A");
  return media.purpose === "alert" ? `Foto do alerta ${start ? "inicial" : "final"}`
    : `Foto de contexto ${start ? "inicial" : "final"}`;
}
