import { useEffect, useMemo, useRef, useState } from "react";
import { CheckCircle2, ChevronLeft, ChevronRight, Pencil, Save } from "lucide-react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { LazyMap } from "@/components/LazyMap";
import type { Answers, Observation } from "@/lib/contract";
import { QUESTIONS, BARRIER_OPTIONS, visibleQuestions, normalizeAnswers, missingAnswers } from "@/lib/answers";
import { currentObservations, isFullyVerified } from "@/lib/progress";
import * as db from "@/lib/db";
import { useApp } from "@/lib/store";
import type { MapAssets, StoredMission } from "@/lib/db";
import { useGps } from "@/lib/sensors";

export function ValidatePanel({ mission, assets, initialSeg }: { mission: StoredMission; assets: MapAssets | null; initialSeg?: string | undefined }) {
  const app = useApp();
  const gps = useGps(true);
  const [segId, setSegId] = useState<string>(initialSeg ?? mission.segments[0]?.id ?? "");
  const seg = mission.segments.find((s) => s.id === segId) ?? null;
  const idx = mission.segments.findIndex((s) => s.id === segId);

  const cur = useMemo(() => currentObservations(app.observations.filter((o) => o.mission_id === mission.id)), [app.observations, mission.id]);
  const curObs = cur.find((o) => o.segment_id === segId) ?? null;
  const draftsBySeg = new Set(app.drafts.filter((d) => d.mission_id === mission.id).map((d) => d.segment_id));

  const [answers, setAnswers] = useState<Answers>({});
  const [note, setNote] = useState("");
  const [supersedes, setSupersedes] = useState<string | undefined>();
  const [editing, setEditing] = useState(false);
  const [saveState, setSaveState] = useState<"idle" | "saving" | "saved" | "error">("idle");
  const loadedFor = useRef<string>("");

  useEffect(() => {
    if (initialSeg) setSegId(initialSeg);
  }, [initialSeg]);

  // carrega rascunho
  useEffect(() => {
    let live = true;
    loadedFor.current = "";
    void db.getDraft(mission.id, segId).then((d) => {
      if (!live) return;
      setAnswers(d?.answers ?? {});
      setNote(d?.note ?? "");
      setSupersedes(d?.supersedes_id);
      setEditing(!!d);
      setSaveState(d ? "saved" : "idle");
      loadedFor.current = segId;
    });
    return () => {
      live = false;
    };
  }, [mission.id, segId]);

  // auto save
  useEffect(() => {
    if (loadedFor.current !== segId) return;
    if (!editing && !Object.keys(answers).length && !note) return;
    setSaveState("saving");
    const t = setTimeout(async () => {
      try {
        await db.saveDraft({ mission_id: mission.id, segment_id: segId, answers, note, ...(supersedes ? { supersedes_id: supersedes } : {}) });
        setSaveState("saved");
      } catch {
        setSaveState("error");
      }
    }, 400);
    return () => clearTimeout(t);
  }, [answers, note, supersedes, segId, mission.id, editing]);

  if (!seg) return <p className="p-4">Esta missão não tem segmentos.</p>;

  const vis = visibleQuestions(answers);
  const missing = missingAnswers(answers);
  const showForm = !curObs || editing;

  const set = (k: keyof Answers, v: string) => {
    setEditing(true);
    setAnswers((a) => ({ ...a, [k]: v }));
  };

  async function finalize() {
    if (!seg) return;
    const o: Observation = {
      id: crypto.randomUUID(),
      mission_id: mission.id,
      operator_id: mission.operator.id,
      segment_id: seg.id,
      segment_rev: seg.rev,
      captured_at: new Date().toISOString(),
      answers: normalizeAnswers(answers),
      note: note.trim(),
      ...(supersedes ? { supersedes_id: supersedes } : {}),
    };
    try {
      await db.finalizeObservation(o);
      await app.refresh();
      setEditing(false);
      setSupersedes(undefined);
      setSaveState("idle");
      toast.success(`Segmento ${seg.number} registrado e salvo neste aparelho.`);
    } catch (e) {
      toast.error(`Não foi salvo: ${e instanceof Error ? e.message : e}. Seus dados do rascunho continuam guardados.`);
    }
  }

  function startEdit(o: Observation) {
    setAnswers({ ...o.answers });
    setNote(o.note);
    setSupersedes(o.id);
    setEditing(true);
  }

  return (
    <div>
      <div className="h-60 overflow-hidden rounded-xl border border-border">
        <LazyMap
          assets={assets}
          mission={mission}
          highlightSegmentId={seg.id}
          photographer={gps.fix ? { lon: gps.fix.lon, lat: gps.fix.lat, accuracy: gps.fix.accuracy } : null}
          onSegmentClick={setSegId}
          ariaLabel={`Mapa do segmento ${seg.number}, de A até B`}
        />
      </div>
      <div className="mt-3 flex items-center gap-2">
        <Button variant="outline" size="tap" aria-label="Segmento anterior" disabled={idx <= 0} onClick={() => setSegId(mission.segments[idx - 1]!.id)}>
          <ChevronLeft />
        </Button>
        <label className="flex-1">
          <span className="sr-only">Escolher segmento</span>
          <select value={segId} onChange={(e) => setSegId(e.target.value)} className="min-h-12 w-full rounded-lg border-2 border-input bg-card px-3 text-base">
            {mission.segments.map((s) => {
              const o = cur.find((x) => x.segment_id === s.id);
              const mark = o ? (isFullyVerified(o) ? "✓ " : "◐ ") : draftsBySeg.has(s.id) ? "✎ " : "○ ";
              return (
                <option key={s.id} value={s.id}>
                  {mark}Segmento {s.number}{o && !isFullyVerified(o) ? " (parcial)" : ""}
                </option>
              );
            })}
          </select>
        </label>
        <Button variant="outline" size="tap" aria-label="Próximo segmento" disabled={idx >= mission.segments.length - 1} onClick={() => setSegId(mission.segments[idx + 1]!.id)}>
          <ChevronRight />
        </Button>
      </div>
      <p className="mt-2 text-sm text-muted-foreground">Percorra o segmento destacado do ponto <b>A</b> ao ponto <b>B</b> e responda.</p>

      {curObs && !editing && (
        <div className="mt-4 rounded-xl border-2 border-success bg-card p-4">
          <p className="flex items-center gap-2 font-semibold"><CheckCircle2 className="size-5 text-success" aria-hidden /> Registrado em {new Date(curObs.captured_at).toLocaleString("pt-BR")}</p>
          <p className="mt-1 text-sm font-semibold">{isFullyVerified(curObs) ? "Segmento totalmente verificado." : "Coleta registrada, mas NÃO totalmente verificada (percurso parcial ou resposta “não sei”)."}</p>
          <ul className="mt-2 text-sm">
            {QUESTIONS.filter((q) => curObs.answers[q.key]).map((q) => (
              <li key={q.key}>{q.label}: <b>{q.options.find((o) => o.value === curObs.answers[q.key])?.label}</b></li>
            ))}
            {curObs.answers.barriers?.length ? <li>Barreiras: {curObs.answers.barriers.map((b) => BARRIER_OPTIONS.find((x) => x.value === b)?.label ?? b).join(", ")}</li> : null}
            {curObs.note && <li>Nota: {curObs.note}</li>}
          </ul>
          <Button variant="outline" size="tap" className="mt-3 w-full" onClick={() => startEdit(curObs)}>
            <Pencil /> Corrigir (cria novo registro, o original é mantido)
          </Button>
        </div>
      )}

      {showForm && (
        <div className="mt-4 space-y-5">
          {supersedes && <p className="rounded-lg bg-secondary p-2 text-sm">Corrigindo um registro anterior. Ao finalizar, um novo registro substituirá o antigo, que não é apagado.</p>}
          {QUESTIONS.filter((q) => vis.includes(q.key)).map((q) => (
            <fieldset key={q.key}>
              <legend className="mb-2 text-base font-bold">{q.label}</legend>
              <div className="grid grid-cols-2 gap-2">
                {q.options.map((o) => {
                  const on = answers[q.key] === o.value;
                  return (
                    <Button key={o.value} type="button" variant={on ? "chosen" : "choice"} size="tap" aria-pressed={on} onClick={() => set(q.key, o.value)}>
                      {o.label}
                    </Button>
                  );
                })}
              </div>
              {q.key === "accessibility" && answers.accessibility === "barriers" && (
                <div className="mt-3">
                  <p className="mb-2 text-sm font-semibold">Quais barreiras? (opcional)</p>
                  <div className="grid grid-cols-2 gap-2">
                    {BARRIER_OPTIONS.map((b) => {
                      const on = answers.barriers?.includes(b.value) ?? false;
                      return (
                        <Button key={b.value} type="button" variant={on ? "chosen" : "choice"} size="tap" aria-pressed={on}
                          onClick={() => setAnswers((a) => ({ ...a, barriers: on ? (a.barriers ?? []).filter((x) => x !== b.value) : [...(a.barriers ?? []), b.value] }))}>
                          {b.label}
                        </Button>
                      );
                    })}
                  </div>
                </div>
              )}
            </fieldset>
          ))}
          <label className="block">
            <span className="mb-2 block text-base font-bold">Observação (opcional)</span>
            <Textarea value={note} onChange={(e) => { setEditing(true); setNote(e.target.value); }} rows={3} className="bg-card text-base" />
          </label>
          <p aria-live="polite" className="text-sm text-muted-foreground">
            {saveState === "saving" ? "Salvando rascunho…" : saveState === "saved" ? "Rascunho salvo neste aparelho." : saveState === "error" ? "Erro ao salvar rascunho!" : ""}
          </p>
          <Button variant="success" size="xl" className="w-full" disabled={missing.length > 0} onClick={finalize}>
            <Save /> {missing.length ? `Faltam ${missing.length} resposta(s)` : "Finalizar segmento"}
          </Button>
        </div>
      )}
    </div>
  );
}
