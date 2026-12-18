import { z } from "zod";
import { coordinatedMissionSchema, locatorSchema } from "./coordinated";
import { stableStringify } from "../contract";
export const traversalSchema = z.object({ step_index: z.number().int().nonnegative(), segment_id: z.string().min(1), segment_rev: z.number().int().positive(), direction: z.enum(["A-B", "B-A"]), start_node_id: z.string().min(1), end_node_id: z.string().min(1) });
export const mission3Schema = coordinatedMissionSchema.extend({
  module_version: z.literal(3), capture_mode: z.enum(["full", "express"]), traversal_mode: z.enum(["single", "sequence"]),
  segments: coordinatedMissionSchema.shape.segments.element.array().min(1).max(100),
  traversal: z.array(traversalSchema).min(1).max(100),
  locators: z.array(locatorSchema.extend({ step_index: z.number().int().nonnegative(), segment_id: z.string().min(1) })).min(1).max(100),
});
export type Mission3 = z.infer<typeof mission3Schema>;
export function validateMission3(value: unknown) {
  const m = mission3Schema.parse(value), same = (a: unknown, b: unknown) => stableStringify(a) === stableStringify(b);
  if (m.traversal_mode === "single" ? m.segments.length !== 1 : m.segments.length < 2) throw Error("Quantidade de etapas incompatível");
  if (m.traversal.length !== m.segments.length || m.locators.length !== m.segments.length || new Set(m.segments.map(s => s.id)).size !== m.segments.length || !same(Object.keys(m.contexts).sort(), m.segments.map(s => s.id).sort())) throw Error("Etapas/contextos divergentes");
  m.segments.forEach((s, i) => {
    const t = m.traversal[i], l = m.locators[i], c = m.contexts[s.id];
    const a = s.attributes["nodeA"], b = s.attributes["nodeB"];
    if (!t || !l || !c || s.attributes["piso_tatil"] !== true || typeof a !== "string" || !a.trim() || typeof b !== "string" || !b.trim()) throw Error("Nós/piso tátil inválidos");
    if (t.step_index !== i || t.segment_id !== s.id || t.segment_rev !== s.rev || t.direction !== c.direction || t.start_node_id !== (t.direction === "A-B" ? a : b) || t.end_node_id !== (t.direction === "A-B" ? b : a) || (i > 0 && m.traversal[i - 1]?.end_node_id !== t.start_node_id)) throw Error("Conectividade/sentido/revisão divergentes");
    const coordinates = s.geometry.coordinates, first = coordinates[0], last = coordinates.at(-1);
    if (l.step_index !== i || l.segment_id !== s.id || l.direction !== t.direction || !same(l.a, first) || !same(l.b, last) || !same(l.start, t.direction === "A-B" ? first : last) || !same(l.end, t.direction === "A-B" ? last : first) || !same(l.bounds, [Math.min(...coordinates.map(p => p[0])), Math.min(...coordinates.map(p => p[1])), Math.max(...coordinates.map(p => p[0])), Math.max(...coordinates.map(p => p[1]))])) throw Error("Locator da etapa divergente");
    for (const mode of ["overview", "detail"] as const) if (l[`${mode}_file`] !== `guides/${m.id}-step-${String(i).padStart(3, "0")}-${mode}.png`) throw Error("Caminho de guia inválido");
  });
  if (!same(m.locator, m.locators[0])) throw Error("Âncora locator divergente");
  if (m.capture_mode === "express" && (!m.collection.media.video || Object.entries(m.collection.media).some(([k, v]) => k !== "video" && v) || m.collection.answers.wetness || !same(m.profile.required_media, ["video"]))) throw Error("Pedidos expresso inválidos");
  return m;
}
const eventSchema = z.object({ id: z.string().min(1), type: z.enum(["start", "transition", "stop", "interrupt"]), elapsed_ms: z.number().int().nonnegative(), step_index: z.number().int().nonnegative() });
export const recordingSchema = z.object({ take_id: z.string().min(1), media_id: z.string().min(1), accepted: z.boolean(), clock: z.literal("media_elapsed_ms"), time_origin: z.string().datetime({ offset: true }), duration_ms: z.number().int().positive(), termination: z.enum(["stop", "interrupted"]), events: z.array(eventSchema).min(2) });
const occurrence = z.object({ description: z.string(), media_id: z.string().optional(), seconds: z.number().finite().nonnegative().optional(), photo_ids: z.array(z.string()).max(30).optional() }).passthrough();
const measurement = z.object({ value: z.number().finite(), uncertainty: z.number().finite().nonnegative(), unit: z.string(), method: z.string() });
const counts = z.object({ direcional: z.number().int().nonnegative(), alerta: z.number().int().nonnegative(), indeterminado: z.number().int().nonnegative() }).nullable();
export const segmentResultSchema = z.object({ step_index: z.number().int().nonnegative(), segment_id: z.string().min(1), segment_rev: z.number().int().positive(), direction: z.enum(["A-B", "B-A"]), coverage: z.enum(["full", "partial", "unknown"]), answers: z.record(z.string()), measurements: z.record(z.unknown()), counts: z.unknown().nullable(), note: z.string(), occurrences: z.array(occurrence), photo_ids: z.array(z.string()), video_intervals: z.array(z.object({ take_id: z.string(), media_id: z.string(), start_ms: z.number().int().nonnegative(), end_ms: z.number().int().positive() })), location_check: z.object({ status: z.enum(["near", "far", "uncertain", "unavailable"]), manual_confirmed: z.boolean(), distance_m: z.number().finite().nonnegative().nullable(), accuracy_m: z.number().finite().nonnegative().nullable() }).optional() });
export const result3Fields = z.object({ capture_mode: z.enum(["full", "express"]), traversal_mode: z.enum(["single", "sequence"]), recordings: z.array(recordingSchema).min(1).max(20), segment_results: z.array(segmentResultSchema).min(1).max(100) });
export type Result3Fields = z.infer<typeof result3Fields>;
export function validateResult3(value: unknown, mission?: Mission3) {
  const e = result3Fields.passthrough().parse(value);
  const raw = value as { coverage: string; segment_id: string; segment_rev: number; direction: string; answers: object; measurements: object; counts: unknown; occurrences: unknown[]; media: { id: string; kind: string }[]; mission_id: string; mission_revision: number; operator_id: string };
  if (Object.keys(raw.answers ?? {}).length || Object.keys(raw.measurements ?? {}).length || raw.counts !== null || raw.occurrences?.length !== 0) throw Error("Raiz deve ter respostas/ocorrências vazias");
  if (e.traversal_mode === "single" ? e.segment_results.length !== 1 : e.segment_results.length < 2) throw Error("Quantidade de resultados inválida");
  const ids = new Set<string>(), media = new Set<string>(); let accepted = 0;
  for (const r of e.recordings) {
    if (ids.has(r.take_id) || media.has(r.media_id)) throw Error("Tomada/mídia repetida"); ids.add(r.take_id); media.add(r.media_id);
    if (!raw.media?.some(m => m.id === r.media_id && m.kind === "video")) throw Error("Recording sem vídeo");
    if (r.accepted) accepted++;
    let step = 0;
    r.events.forEach((event, i) => {
      if (ids.has(event.id)) throw Error("Evento ID repetido"); ids.add(event.id);
      if (i === 0) { if (event.type !== "start" || event.elapsed_ms !== 0 || event.step_index !== 0) throw Error("Start inválido"); }
      else {
        if (event.elapsed_ms <= (r.events[i - 1]?.elapsed_ms ?? 0)) throw Error("Relógio não estritamente crescente");
        if (event.type === "transition") step++;
        else if (i !== r.events.length - 1) throw Error("Evento intermediário inválido");
        if (event.step_index !== step || step >= e.segment_results.length) throw Error("Salto de etapa");
      }
    });
    const last = r.events.at(-1);
    if (last?.type !== (r.termination === "stop" ? "stop" : "interrupt") || last.elapsed_ms !== r.duration_ms) throw Error("Término/duração divergentes");
  }
  if (accepted !== 1 || raw.media?.filter(m => m.kind === "video").some(m => !media.has(m.id))) throw Error("Exatamente uma tomada aceita e recordings coerentes são obrigatórios");
  const take = e.recordings.find(r => r.accepted); if (!take) throw Error("Tomada ausente");
  const anchors = new Set<string>();
  e.segment_results.forEach((s, i) => {
    z.record(measurement).parse(s.measurements); counts.parse(s.counts);
    if (s.step_index !== i || anchors.has(s.segment_id)) throw Error("Ordem/segmento repetido"); anchors.add(s.segment_id);
    const start = take.events[i], end = take.events[i + 1];
    if (start && end) {
      const v = s.video_intervals[0];
      if (s.video_intervals.length !== 1 || !v || v.take_id !== take.take_id || v.media_id !== take.media_id || v.start_ms !== start.elapsed_ms || v.end_ms !== end.elapsed_ms || v.end_ms <= v.start_ms) throw Error("Intervalo não deriva dos eventos");
      if (take.termination === "interrupted" && i === take.events.length - 2 && s.coverage === "full") throw Error("Interrupção não pode ser full");
    } else if (s.video_intervals.length || s.coverage !== "unknown") throw Error("Etapa não gravada deve ser unknown");
    if (new Set(s.photo_ids).size !== s.photo_ids.length || s.photo_ids.some(id => !raw.media.some(m => m.id === id && m.kind !== "video"))) throw Error("Foto sem referência");
    for (const o of s.occurrences) {
      if (o.photo_ids && new Set(o.photo_ids).size !== o.photo_ids.length) throw Error("Fotos de ocorrência repetidas");
      if (o.media_id && (!raw.media.some(m => m.id === o.media_id && m.kind === "video") || (o.seconds ?? 0) * 1000 > (e.recordings.find(r => r.media_id === o.media_id)?.duration_ms ?? -1))) throw Error("Ocorrência fora do vídeo");
      if (o.seconds !== undefined && (!o.media_id || !s.video_intervals.some(v => v.media_id === o.media_id && o.seconds !== undefined && o.seconds * 1000 >= v.start_ms && o.seconds * 1000 < v.end_ms))) throw Error("Ocorrência fora do intervalo da etapa aceita");
      if (o.photo_ids?.some(id => !s.photo_ids.includes(id))) throw Error("Foto de ocorrência fora da etapa");
    }
    if (e.capture_mode === "express" && (Object.keys(s.answers).length || Object.keys(s.measurements).length || s.counts !== null || s.photo_ids.length)) throw Error("Expresso não admite condições/fotos presumidas");
    if (mission) {
      const t = mission.traversal[i];
      if (!t || t.segment_id !== s.segment_id || t.segment_rev !== s.segment_rev || t.direction !== s.direction) throw Error("Etapa diverge da missão");
    }
  });
  const first = e.segment_results[0];
  if (!first || raw.segment_id !== first.segment_id || raw.segment_rev !== first.segment_rev || raw.direction !== first.direction) throw Error("Âncora raiz inválida");
  if (raw.coverage === "full" && (take.termination !== "stop" || e.segment_results.some(s => s.coverage !== "full" || s.video_intervals.length !== 1) || take.events.at(-1)?.step_index !== e.segment_results.length - 1)) throw Error("Cobertura full inválida");
  if (raw.coverage !== "full" && raw.coverage !== "partial") throw Error("Cobertura raiz 3 deve ser full ou partial");
  if (mission && (raw.mission_id !== mission.id || raw.mission_revision !== mission.revision || raw.operator_id !== mission.operator.id || e.capture_mode !== mission.capture_mode || e.traversal_mode !== mission.traversal_mode || e.segment_results.length !== mission.segments.length)) throw Error("Identidade/modos incompatíveis");
  return e;
}
