import { validateMission3, validateResult3, type Mission3 } from "./contract3";
import type { Execution, Mission } from "./contract";
import type { MediaItem, Work } from "./db";
import { intervals, reviewIssues, selectedTake, type TraversalDraft, type TraversalPlan } from "./traversal-model";
import { telemetryPayload } from "./telemetry";
import { initialSensors } from "./sensors";
export function plan3(mission: Mission): TraversalPlan {
  const m = validateMission3(mission);
  return { version: 1, captureMode: m.capture_mode, traversalMode: m.traversal_mode, segments: m.segments.map((s, i) => ({ id: s.id, revision: s.rev, label: `Segmento ${s.number}`, direction: m.traversal[i]?.direction ?? "A-B" })) };
}
export function execution3(work: Work, mission: Mission, draft: TraversalDraft, media: MediaItem[]): Execution {
  const m = validateMission3(mission), issues = reviewIssues(draft);
  if (issues.length) throw Error(issues.join(" "));
  if (JSON.stringify(draft.plan) !== JSON.stringify(plan3(mission))) throw Error("Plano diverge da missão congelada");
  const take = selectedTake(draft); if (!take) throw Error("Vídeo aceito ausente");
  const video = media.find(row => row.id === take.media_id && row.execution_id === work.id && row.state === "saved" && !row.excluded_reason && row.record.legibility === "confirmed");
  if (!video || video.record.origin !== "app") throw Error("Vídeo aceito não está gravado neste aparelho");
  const finish = take.events.at(-1); if (!finish || finish.kind !== "finish") throw Error("Percurso não encerrado");
  if (Math.abs((video.record.duration_s ?? 0) * 1000 - finish.media_t_ms) > 1) throw Error("Duração do vídeo diverge do ledger");
  const ranges = intervals(take);
  const included = new Set([take.media_id]);
  const segment_results = m.traversal.map((t, i) => {
    const evidence = draft.evidence[t.segment_id];
    const photo_ids = m.capture_mode === "express" ? [] : [...new Set([evidence?.startContext, evidence?.startAlert, evidence?.endContext, evidence?.endAlert, ...(evidence?.photoIds ?? []), ...(evidence?.occurrences ?? []).flatMap(o => o.photo_ids ?? [])].filter((id): id is string => !!id))];
    for (const id of photo_ids) {
      const photo = media.find(row => row.id === id && row.execution_id === work.id && row.state === "saved" && !row.excluded_reason && row.record.kind !== "video" && row.record.legibility === "confirmed");
      if (!photo) throw Error("Foto da etapa não está salva e aceita"); included.add(id);
    }
    const range = ranges[i]; if (!range) throw Error("Intervalo ausente");
    return { step_index: i, segment_id: t.segment_id, segment_rev: t.segment_rev, direction: t.direction, coverage: "full" as const,
      answers: m.capture_mode === "express" ? {} : { ...evidence?.answers, start_alert: evidence?.startBlock === "alert" ? "present" : "absent", end_alert: evidence?.endBlock === "alert" ? "present" : "absent" },
      measurements: {}, counts: null, note: evidence?.note ?? "", occurrences: (evidence?.occurrences ?? []).filter(o => !o.media_id || o.media_id === take.media_id), photo_ids,
      video_intervals: [{ take_id: take.id, media_id: take.media_id, start_ms: range.start_ms, end_ms: range.end_ms }],
      ...(i === 0 ? { location_check: { status: "unavailable" as const, manual_confirmed: draft.located, distance_m: null, accuracy_m: null } } : {}),
    };
  });
  const recording = { take_id: take.id, media_id: take.media_id, accepted: true, clock: "media_elapsed_ms" as const, time_origin: video.record.captured_at ?? work.execution.captured_at, duration_ms: finish.media_t_ms, termination: "stop" as const,
    events: take.events.map(event => ({ id: event.id, type: event.kind === "begin" ? "start" as const : event.kind === "next" ? "transition" as const : "stop" as const, elapsed_ms: event.media_t_ms, step_index: event.kind === "next" ? event.position + 1 : event.position })) };
  const e: Execution = { ...work.execution, answers: {}, measurements: {}, counts: null, occurrences: [], coverage: "full", media: media.filter(row => included.has(row.id)).map(row => row.record), missing_evidence: [], capture_mode: m.capture_mode, traversal_mode: m.traversal_mode, recordings: [recording], segment_results };
  validateResult3(e, m); return e;
}
export function sensors3(draft: TraversalDraft, mission: Mission3, e: Execution) {
  const payload = telemetryPayload(draft.sensors ?? initialSensors(e.id), mission);
  const recordings = e.recordings ?? [];
  const filter = (row: Record<string, unknown>) => {
    const { media_id, media_t_ms, ...context } = row;
    const recording = recordings.find(r => r.media_id === media_id);
    return recording && typeof media_t_ms === "number" && media_t_ms >= 0 && media_t_ms <= recording.duration_ms ? { ...context, media_id, media_t_ms } : context;
  };
  return { ...payload, execution_id: e.id, samples: payload.samples.filter(sample => !sample["media_id"] || recordings.some(r => r.media_id === sample["media_id"])).map(filter), events: draft.sensors?.events.filter(event => !event.media_id || recordings.some(r => r.media_id === event.media_id)).map(event => filter(event)) ?? [], streams: draft.sensors?.streams.filter(stream => recordings.some(r => r.media_id === stream.media_id)).map(({ samples: _samples, gaps, ...stream }) => ({ ...stream, gaps: gaps.filter(gap => { const r = recordings.find(r => r.media_id === stream.media_id); return r && gap.start_ms >= 0 && gap.end_ms <= r.duration_ms; }) })) ?? [] };
}
