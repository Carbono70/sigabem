import { useEffect, useRef, useState } from "react";
import { useBlocker } from "@tanstack/react-router";
import {
  ArrowLeft,
  Settings,
  MapPin,
  Camera,
  Video,
  SlidersHorizontal,
  ClipboardCheck,
  Download,
  Share2,
  Copy,
  Mail,
  Square,
  CircleAlert,
} from "lucide-react";
import { Button } from "../ui/button";
import * as db from "@/lib/tactile/db";
import { endpoints, pendingEvidence, type Execution } from "@/lib/tactile/contract";
import { Capture, attach } from "@/lib/tactile/capture";
import { SensorSession, proximity, distanceToSegment, type Sensors } from "@/lib/tactile/sensors";
import { DraftPersistence } from "@/lib/tactile/draft-persistence";
import { prepare, readyFile, mailto } from "@/lib/tactile/export";
import { compactWork, FLOW, markedOccurrence, completeStage } from "@/lib/tactile/flow";
import {
  DEFAULT_DEVICE,
  readDevice,
  saveDevice,
  type DevicePreferences,
  sensorPolicy,
} from "@/lib/tactile/device";
import { requestLabel } from "@/lib/tactile/presentation";
import { downloadBlob } from "@/lib/exportResults";
import { DeviceSetup } from "./DeviceSetup";
import { LocationMap } from "./LocationMap";
import { CameraStep } from "./CameraStep";
import { ConditionsStep } from "./ConditionsStep";
import { EvidenceList } from "./EvidenceList";
import { IntegrityPanel } from "./IntegrityPanel";
import { diagnoseExecution, preservationBlob, recoverPhoto, type MediaDiagnostic } from "@/lib/tactile/integrity";
import { chosenPhoto, navigationProblem, roleKey, completionProblem } from "@/lib/tactile/evidence-gates";
import type { PhotoResult } from "@/lib/tactile/occurrence-photo";
import { chooseBlock, explicitBlockChoice, type BlockChoice } from "@/lib/tactile/block-choice";
import { executionDate } from "@/lib/tactile/execution-presentation";
import { colourLabel } from "@/lib/tactile/colours";
import { useScreenTop } from "@/lib/screen-top";
import { AppVersion } from "@/components/AppVersion";
import { creationLabel, diagnosticBuildMeta } from "@/lib/build-info";
const icons = [MapPin, Camera, Video, Camera, SlidersHorizontal, ClipboardCheck];
const field = "min-h-12 w-full rounded-lg border border-input bg-card p-3";
export function ExecutionPanel({
  snapshot,
  initial,
  onChange,
  onBack,
}: {
  snapshot: db.Snapshot;
  initial: db.Work;
  onChange: () => Promise<void>;
  onBack?: () => void;
}) {
  const [work, setWork] = useState(() => compactWork(initial)),
    [busy, setBusy] = useState(false),
    [recording, setRecording] = useState(false),
    [photoPending, setPhotoPending] = useState(false),
    [retryVideo, setRetryVideo] = useState(false),
    [elapsed, setElapsed] = useState(0),
    [message, setMessage] = useState(""),
    [diagnostics, setDiagnostics] = useState<MediaDiagnostic[] | null>(null),
    [saveError, setSaveError] = useState<string | null>(null),
    [saving, setSaving] = useState(false),
    [previewActive, setPreviewActive] = useState(false),
    [previewPending, setPreviewPending] = useState(false),
    [previewError, setPreviewError] = useState(""),
    [media, setMedia] = useState<db.MediaItem[]>([]),
    [urls, setUrls] = useState<Record<string, string>>({}),
    [ready, setReady] = useState<db.Prepared | null>(null),
    [file, setFile] = useState<File | null>(null),
    [readyOpen, setReadyOpen] = useState(false),
    [preferences, setPreferences] = useState<DevicePreferences>(DEFAULT_DEVICE),
    [setup, setSetup] = useState(false),
    [deviceLoaded, setDeviceLoaded] = useState(false),
    [purpose, setPurpose] = useState<"context" | "alert">("alert"),
    [email, setEmail] = useState(snapshot.mission.return_contact?.email ?? ""),
    [, update] = useState(0);
  const latest = useRef(work),
    camera = useRef<HTMLVideoElement>(null),
    capture = useRef<Capture | null>(null),
    sensors = useRef<SensorSession | null>(null),
    gate = useRef(false),
    abort = useRef<AbortController | null>(null);
  const pendingPhoto = useRef(false);
  const alive = useRef(true);
  const previewRevision = useRef(0);
  const queue = useRef<DraftPersistence<db.Work> | null>(null);
  const conditions = useRef<{ commit: () => boolean }>(null);
  const [draftDimension, setDraftDimension] = useState<string | undefined>();
  if (!queue.current) queue.current = new DraftPersistence(db.saveWork, setSaveError, setSaving);
  latest.current = work;
  const m = snapshot.mission,
    e = work.execution,
    segment = m.segments.find((s) => s.id === e.segment_id),
    frozen = work.state !== "draft";
  useScreenTop(`${initial.id}:${setup ? "device" : work.stage}`, deviceLoaded);
  useBlocker({
    shouldBlockFn: () => {
      if (recording || gate.current || pendingPhoto.current) {
        setMessage("Encerre a filmagem explicitamente antes de sair.");
        return true;
      }
      return !!queue.current?.error;
    },
    enableBeforeUnload: () => recording || gate.current || pendingPhoto.current || !!queue.current?.error,
  });
  function persist(next: db.Work) {
    latest.current = next;
    setWork(next);
    return queue.current?.save(next) ?? Promise.resolve(false);
  }
  function change(execution: Execution) {
    if (latest.current.state !== "draft") return;
    void persist({ ...latest.current, execution });
  }
  function blockChoice(choice: BlockChoice) {
    if (latest.current.state !== "draft") return;
    setPurpose(choice === "directional" ? "context" : "alert");
    void persist(chooseBlock(latest.current, m, point, choice));
  }
  async function reload() {
    // Refresh media even after a failed save, without replacing retained edits.
    try {
      await queue.current?.requireSaved();
      const w = await db.get<db.Work>("executions", initial.id);
      if (w) {
        const next = compactWork(w);
        latest.current = next;
        setWork(next);
      }
    } catch {
      // DraftPersistence exposes the error and retains the latest edits for retry.
    }
    setMedia((await db.all<db.MediaItem>("media")).filter((v) => v.execution_id === initial.id));
    const p = await db.get<db.Prepared>("exports", initial.id);
    if (p) {
      setReady(p);
      setFile(readyFile(p));
    }
    await onChange();
  }
  async function run(action: () => Promise<void>, allowUnsaved = false) {
    if (gate.current) return;
    gate.current = true;
    setBusy(true);
    setMessage("");
    try {
      if (!allowUnsaved) await queue.current?.requireSaved();
      await action();
      await reload();
    } catch (err) {
      setMessage(err instanceof Error ? err.message : String(err));
      await reload().catch(() => {});
    } finally {
      gate.current = false;
      setBusy(false);
    }
  }
  useEffect(() => {
    alive.current = true;
    const session = new SensorSession(
      initial.id,
      initial.sensors as Sensors | undefined,
      () => update((n) => n + 1),
      m.collection,
    );
    sensors.current = session;
    const instance = new Capture(initial.id, session, (text) => {
      setMessage(text);
      if (instance.recorder?.state !== "recording") {
        setRecording(false);
        void reload().catch(() => {});
      }
    });
    capture.current = instance;
    const timer = setInterval(() => {
      if (instance.recorder?.state === "recording") {
        setElapsed((performance.now() - instance.started) / 1000);
        const seg = m.segments.find((s) => s.id === latest.current.execution.segment_id);
        if (seg)
          session.event(
            "location_check",
            JSON.stringify({
              target: "line",
              status: proximity(session.gpsLast, m, seg, false),
              distance_m: distanceToSegment(session.gpsLast, m, seg, false),
              accuracy_m: session.gpsLast?.accuracy_m ?? null,
            }),
          );
      }
      if (latest.current.state === "draft")
        void persist({ ...latest.current, sensors: structuredClone(session.data) });
    }, 1000);
    void readDevice()
      .then((p) => {
        setPreferences(p);
        setSetup(!p.configured && !frozen);
        setDeviceLoaded(true);
      })
      .catch((err) => setMessage(String(err)));
    if (initial.state === "draft" && initial.presentation_version !== 2)
      void persist(compactWork(initial));
    void reload().catch((err) => setMessage(String(err)));
    const recover = () => {
      if (document.hidden) session.gap("visibility_hidden");
    };
    document.addEventListener("visibilitychange", recover);
    return () => {
      alive.current = false;
      previewRevision.current++;
      clearInterval(timer);
      document.removeEventListener("visibilitychange", recover);
      instance.dispose();
      session.dispose();
      abort.current?.abort();
    };
    // Identity is immutable; route mounts this component per execution.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [initial.id]);
  useEffect(() => {
    const session = sensors.current;
    if (!session || !deviceLoaded) return;
    session.setPolicy(sensorPolicy(m, preferences));
    const active = !setup && !frozen && work.stage <= 3;
    if (active && (preferences.gps || preferences.altitude || preferences.pace))
      void session.requestGPS();
    else session.stopGPS();
    if (active && (preferences.compass || preferences.orientation))
      void session.requestOrientation();
    else session.stopOrientation();
  }, [work.stage, setup, preferences, deviceLoaded, frozen, m]);
  useEffect(() => {
    closeCamera();
    if (![1, 2, 3].includes(work.stage) || setup || frozen || !deviceLoaded) return;
    void openCamera();
    return closeCamera;
    // Opening is tied to step entry, never sensor updates or autosave rerenders.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [work.stage, setup, frozen, deviceLoaded]);
  useEffect(() => {
    let cancelled = false;
    const created: string[] = [];
    void (async () => {
      const next: Record<string, string> = {};
      for (const item of media) {
        if (item.state === "recording" || item.excluded_reason) continue;
        try {
          const blob = await db.mediaBlob(item.id);
          const url = URL.createObjectURL(blob);
          created.push(url);
          next[item.id] = url;
        } catch {
          setMessage("Evidência ilegível; chunks preservados.");
        }
      }
      if (!cancelled) setUrls(next);
    })();
    return () => {
      cancelled = true;
      created.forEach(URL.revokeObjectURL);
    };
  }, [media]);
  if (!segment) return <p role="alert">Segmento não encontrado.</p>;
  const ep = endpoints(m, segment),
    point = work.stage === 3 ? ep.end : ep.start,
    pending = pendingEvidence(m, e);
  async function go(stage: number) {
    if (recording || gate.current || (pendingPhoto.current && stage > latest.current.stage)) return;
    if (stage > latest.current.stage && conditions.current && !conditions.current.commit()) return;
    if (!frozen && stage > work.stage) {
      const blocked = navigationProblem(latest.current, m, media, stage);
      if (blocked) { setMessage(blocked.problem); return; }
    }
    setPurpose("alert");
    if (frozen) setWork({ ...work, stage });
    else if (!(await persist({ ...(work.stage === 4 && stage === 5 ? completeStage(latest.current, 4) : latest.current), stage })))
      setMessage("Etapa não salva; tente novamente.");
  }
  function closeCamera() {
    if (capture.current?.recorder?.state === "recording") return;
    previewRevision.current++;
    capture.current?.closePreview();
    if (camera.current) camera.current.srcObject = null;
    if (alive.current) { setPreviewActive(false); setPreviewPending(false); setPreviewError(""); }
  }
  async function openCamera() {
    if (!alive.current || latest.current.state !== "draft" || !camera.current) return;
    const revision = ++previewRevision.current;
    setPreviewPending(true); setPreviewError("");
    try { await preview(); }
    catch (error) {
      if (alive.current && revision === previewRevision.current)
        setPreviewError(`Não foi possível abrir a câmera: ${error instanceof Error ? error.message : String(error)}. Confira a permissão e toque em Reabrir câmera; anexar original também está disponível.`);
    } finally {
      if (alive.current && revision === previewRevision.current) {
        setPreviewPending(false); setPreviewActive(!!capture.current?.stream?.active);
      }
    }
  }
  async function preview() {
    if (latest.current.state !== "draft") return;
    const revision = previewRevision.current;
    if (camera.current) await capture.current?.preview(camera.current);
    if (alive.current && revision === previewRevision.current) setPreviewActive(!!capture.current?.stream?.active);
  }
  async function fileAttach(f: File, isVideo: boolean, origin: "file" | "native_camera") {
    const id = await attach(e.id, f, {
      endpoint: isVideo ? null : point,
      purpose: isVideo ? "video" : purpose,
      origin,
    });
    await selectEvidence(isVideo ? "video" : roleKey(point, purpose), id);
  }
  async function selectEvidence(key: string, id: string | null) {
    if (!latest.current.evidence_choices || latest.current.state !== "draft") return;
    const ok = await persist({ ...latest.current, evidence_choices: { version: 1, selected: { ...latest.current.evidence_choices.selected, [key]: id } } });
    if (!ok) throw Error("Escolha da evidência não salva; tente novamente.");
  }
  async function confirm(item: db.MediaItem) {
    await db.confirmMedia(item.id);
    if (item.record.kind === "video") {
      await selectEvidence("video", item.id);
      setRetryVideo(false);
    }
  }
  async function saved(retry = false) {
    if (conditions.current && !conditions.current.commit()) throw Error("Corrija a dimensão antes de continuar.");
    const next = {
      ...latest.current,
      sensors: structuredClone(sensors.current?.data ?? null),
    };
    const ok = retry ? await queue.current?.retry(next) : await persist(next);
    if (!ok) throw Error("Alterações não salvas; tente novamente.");
    await queue.current?.requireSaved();
  }
  async function send() {
    if (!frozen) {
      if (pendingPhoto.current) throw Error("Aguarde a foto da ocorrência antes de enviar.");
      const blocked = navigationProblem(latest.current, m, media, 5);
      if (blocked) { await go(blocked.stage); throw Error(blocked.problem); }
      await saved();
      await db.finalize(e.id);
      const finalized = await db.get<db.Work>("executions", e.id);
      if (finalized) {
        latest.current = compactWork(finalized);
        setWork(latest.current);
      }
      setMessage("Vistoria salva. Preparando arquivo…");
    }
    try {
      abort.current = new AbortController();
      const p = await prepare(e.id, abort.current.signal);
      setReady(p);
      setFile(readyFile(p));
      setReadyOpen(true);
      setMessage("Arquivo pronto; entrega não comprovada.");
    } catch (err) {
      setDiagnostics(await diagnoseExecution(e.id));
      setMessage(
        `Vistoria salva; não foi possível preparar o ZIP: ${err instanceof Error ? err.message : String(err)}. Consulte o diagnóstico; os originais permanecem neste aparelho.`,
      );
    }
  }
  async function markOccurrence() {
    const c = capture.current;
    if (!recording || !c?.mediaId || pendingPhoto.current || latest.current.state !== "draft") return;
    const occurrence = markedOccurrence(c.mediaId, (performance.now() - c.started) / 1000);
    const index = latest.current.execution.occurrences.length;
    sensors.current?.event("occurrence");
    const savedMark = persist({ ...latest.current, execution: { ...latest.current.execution, occurrences: [...latest.current.execution.occurrences, occurrence] } });
    pendingPhoto.current = true;
    setPhotoPending(true);
    try {
      if (!(await savedMark)) throw Error("Marcação não salva; tente salvar novamente.");
      if (!c.simultaneousPhoto) throw Error("Foto simultânea indisponível neste navegador.");
      const id = await c.photo(null, "occurrence");
      if (!alive.current || latest.current.state !== "draft") return;
      const occurrences = latest.current.execution.occurrences.map((o, i) => i === index && o.media_id === occurrence.media_id && o.seconds === occurrence.seconds ? { ...o, photo_ids: [...(o.photo_ids ?? []), id] } : o);
      if (!(await persist({ ...latest.current, execution: { ...latest.current.execution, occurrences } })))
        throw Error("Foto guardada, mas vínculo não salvo; tente salvar novamente.");
      setMessage("Ocorrência e foto guardadas.");
    } catch (error) {
      sensors.current?.event("occurrence_photo_failed", String(error));
      if (alive.current) setMessage(`Marcação preservada; foto não capturada ou não vinculada: ${error instanceof Error ? error.message : String(error)} Anexe a foto em Condições depois.`);
    } finally {
      pendingPhoto.current = false;
      if (alive.current) { setPhotoPending(false); await reload().catch(err => setMessage(String(err))); }
    }
  }
  async function startRecording() {
    if (frozen || recording || pendingPhoto.current) return;
    await run(async () => {
      await selectEvidence("video", null);
      await preview();
      const instance = capture.current;
      if (!instance) throw Error("Câmera indisponível");
      await instance.start();
      setRecording(true);
      setRetryVideo(false);
      setElapsed(0);
    });
  }
  async function share() {
    if (!file) return;
    try {
      if (!navigator.canShare?.({ files: [file] }) || !navigator.share) {
        setMessage("Compartilhamento indisponível; baixe o arquivo.");
        return;
      }
      const promise = navigator.share({
        files: [file],
        title: `Vistoria segmento ${segment?.number}`,
      });
      await promise;
      await db.transport(e.id, "share_handoff");
      setMessage("Arquivo encaminhado ao sistema; recebimento não comprovado.");
    } catch (err) {
      setMessage(
        err instanceof DOMException && err.name === "AbortError"
          ? "Compartilhamento cancelado; tudo preservado."
          : "Compartilhamento interrompido; baixe o arquivo.",
      );
    }
  }
  async function linkOccurrencePhoto(index: number, original: Execution["occurrences"][number], id: string, isCurrent:()=>boolean): Promise<PhotoResult> {
    if (!isCurrent() || !alive.current || latest.current.state !== "draft") return "discarded";
    const target=latest.current.execution.occurrences[index];
    if (!target || target.media_id!==original.media_id || target.seconds!==original.seconds) return "discarded";
    const occurrences=latest.current.execution.occurrences.map((o,i)=>i===index ? { ...o, photo_ids:[id] } : o);
    if (!(await persist({ ...latest.current, execution:{ ...latest.current.execution, occurrences } })))
      throw Error("Foto guardada; seleção não salva. Tente salvar novamente.");
    return isCurrent() ? "selected" : "discarded";
  }
  async function occurrencePhoto(index:number, isCurrent:()=>boolean, file?:File): Promise<PhotoResult> {
    if (latest.current.state !== "draft" || !isCurrent()) return "discarded";
    if (pendingPhoto.current) throw Error("Outra foto está em processamento; nenhum novo disparo foi feito.");
    const original=latest.current.execution.occurrences[index], c=capture.current;
    if (!original || !c) throw Error("Ocorrência ou câmera indisponível; nenhuma foto capturada.");
    pendingPhoto.current=true; setPhotoPending(true);
    try {
      await queue.current?.requireSaved();
      if (!isCurrent()) return "discarded";
      const id=file ? await attach(e.id,file,{endpoint:null,purpose:"occurrence",origin:"file"}) : await c.photo(null,"occurrence");
      const result=await linkOccurrencePhoto(index,original,id,isCurrent);
      if (alive.current) await reload();
      return result;
    } finally {
      pendingPhoto.current=false;
      c.closePreview();
      if (alive.current) setPhotoPending(false);
    }
  }
  const validationWork = draftDimension === undefined ? work : { ...work, execution: { ...e, answers: { ...e.answers, tile_size_cm: draftDimension } } };
  const blockedNext = navigationProblem(validationWork,m,media,work.stage+1);
  const blockedSend = navigationProblem(validationWork,m,media,5);
  const continueReason = frozen ? null : busy ? "Operação em andamento." : saveError ? "Use Tentar salvar novamente antes de continuar." : photoPending ? "Foto em processamento; parar filmagem continua disponível." : blockedNext ? `${FLOW[blockedNext.stage]}: ${blockedNext.problem}` : null;
  const sendReason = busy ? "Operação em andamento." : saveError ? "Use Tentar salvar novamente antes de enviar." : !frozen && photoPending ? "Aguarde o processamento da foto; uma ocorrência sem foto pode ser enviada." : blockedSend ? `${FLOW[blockedSend.stage]}: ${blockedSend.problem}` : completionProblem(work, m, media);
  const evidence = (items: db.MediaItem[]) => (
    <EvidenceList
      media={items}
      urls={urls}
      direction={e.direction}
      selectedVideo={work.evidence_choices?.selected["video"]}
      disabled={frozen || busy || recording}
      readOnly={frozen}
      disabledReason={recording ? "Filmagem ainda em encerramento; aguarde as partes serem guardadas antes de aceitar." : busy ? "Preparando ou salvando evidências; aguarde a operação terminar para aceitar." : undefined}
      onConfirm={(item) => void run(() => confirm(item))}
      onRecover={(item) =>
        void run(async () => {
          await db.finishMedia(item.id);
        })
      }
      onExclude={(item, reason) => void run(() => db.excludeInterrupted(item.id, reason))}
    />
  );
  return (
    <section className="tactile-flow">
      <header className="sticky top-0 z-20 border-b border-border bg-background px-3 py-2">
        <div className="flex items-center gap-2">
          <Button
            variant="ghost"
            size="tap"
            aria-label="Voltar às missões"
            title="Voltar às missões"
            disabled={recording || busy || !!saveError}
            onClick={() => {
              void queue.current?.requireSaved().then(() => onBack?.()).catch(err => setMessage(String(err)));
            }}
          >
            <ArrowLeft />
          </Button>
          <div className="flex-1 min-w-0">
            <h1 className="text-lg font-bold">
              Segmento {segment.number} · {e.direction.replace("-", " → ")}
            </h1>
            <p className="text-sm text-muted-foreground">
              {FLOW[work.stage]} · {work.stage + 1}/6
            </p>
            <p className="text-xs text-muted-foreground">{executionDate(e.captured_at)}</p>
            <p className="text-xs text-muted-foreground">{creationLabel(work.created_build)} · <AppVersion /></p>
          </div>
          <Button
            variant="ghost"
            size="tap"
            aria-label="Configuração do aparelho"
            title="Configuração do aparelho"
            disabled={recording || busy}
            onClick={() => setSetup(true)}
          >
            <Settings />
          </Button>
        </div>
        {!setup && (
          <nav aria-label="Etapas da vistoria" className="grid grid-cols-6">
            {FLOW.map((label, i) => {
              const Icon = icons[i] ?? Camera;
              return (
                <Button
                  key={label}
                  variant={i === work.stage ? "secondary" : "ghost"}
                  size="tap"
                  aria-label={`${label} · ${i + 1}/6`}
                  aria-current={i === work.stage ? "step" : undefined}
                  title={label}
                  disabled={busy || recording || (!frozen && i>work.stage && !!navigationProblem(work,m,media,i))}
                  aria-describedby={!frozen && i>work.stage && navigationProblem(work,m,media,i) ? "continue-reason" : undefined}
                  onClick={() => void go(i)}
                >
                  <Icon />
                </Button>
              );
            })}
          </nav>
        )}
      </header>
      {setup ? (
        <DeviceSetup
          preferences={preferences}
          capture={capture.current}
          session={sensors.current}
          onSave={async (p) => {
            await saveDevice(p);
            setPreferences(p);
            sensors.current?.stopGPS();
            sensors.current?.stopOrientation();
            capture.current?.closePreview();
            setSetup(false);
          }}
          onCancel={preferences.configured ? () => setSetup(false) : undefined}
        />
      ) : (
        <>
          <div className="mx-auto max-w-3xl p-4 space-y-4">
            {saveError && (
              <div role="alert" className="border border-destructive rounded-lg p-3">
                <p>
                  Falha ao salvar: {saveError}. Alterações nesta tela preservadas; finalização
                  bloqueada.
                </p>
                <Button
                  variant="outline"
                  size="tap"
                  disabled={busy}
                  onClick={() =>
                    void run(() => saved(true), true)
                  }
                >
                  Tentar salvar novamente
                </Button>
              </div>
            )}
            {message && (
              <p role="status" className="border-l-4 border-warning pl-3 text-sm">
                {message}
              </p>
            )}
            {!frozen && !saveError && <p role="status" className="text-sm text-muted-foreground">{saving ? "Salvando neste aparelho…" : "Salvo localmente neste aparelho"}</p>}
            {work.stage === 0 && (
              <>
                <h2 className="text-lg font-bold">Vá ao ponto {ep.start} — início</h2>
                <LocationMap
                  snapshot={snapshot}
                  segmentId={segment.id}
                  gps={sensors.current?.gpsLast ?? null}
                  gpsEnabled={preferences.gps}
                  onGPS={() => {
                    const p = { ...preferences, gps: !preferences.gps };
                    void run(async () => {
                      await saveDevice(p);
                      setPreferences(p);
                    });
                  }}
                />
                <p className="text-sm">
                  GPS: {proximity(sensors.current?.gpsLast ?? null, m, segment, true)}
                </p>
                <details>
                  <summary className="cursor-pointer font-semibold">Contexto da missão</summary>
                  <p className="mt-2 text-sm">
                    {ep.startDescription} → {ep.endDescription}
                  </p>
                  <p className="text-sm">
                    {m.contexts[segment.id]?.context} {m.instructions}
                  </p>
                </details>
              </>
            )}
            {[1, 2, 3].includes(work.stage) && (
              <>
                <CameraStep
                  stage={work.stage}
                  point={point}
                  description={work.stage === 3 ? ep.endDescription : ep.startDescription}
                  mission={m}
                  execution={e}
                  camera={camera}
                  recording={recording}
                  elapsed={elapsed}
                  disabled={busy || frozen}
                  preview={() => void openCamera()}
                  closePreview={closeCamera}
                  previewPending={previewPending}
                  previewError={previewError}
                  readOnly={frozen}
                  takePhoto={() =>
                    void run(async () => {
                      await preview();
                      const id = await capture.current?.photo(point, purpose);
                      if (id) await selectEvidence(roleKey(point, purpose), id);
                    })
                  }
                  attachFile={(f, video, origin) => void run(() => fileAttach(f, video, origin))}
                  blockChoice={explicitBlockChoice(work, m, point)}
                  chooseBlock={blockChoice}
                  previewActive={previewActive}
                  purpose={purpose}
                  setPurpose={setPurpose}
                  session={sensors.current}
                  selectedPhoto={chosenPhoto(work, media, point, purpose)}
                  rolePhotos={{ alert: chosenPhoto(work, media, point, "alert"), context: chosenPhoto(work, media, point, "context") }}
                  acceptPhoto={() => { const item = chosenPhoto(work, media, point, purpose); if (item) void run(() => confirm(item)); }}
                  retakePhoto={() => void run(async () => { await selectEvidence(roleKey(point, purpose), null); await preview(); })}
                  simultaneous={capture.current?.simultaneousPhoto ?? false}
                  photoPending={photoPending}
                  mark={() => void markOccurrence()}
                  startRecording={() => void startRecording()}
                  retryVideo={() => void run(async () => { await selectEvidence("video", null); setRetryVideo(true); await preview(); })}
                  hasVideo={!retryVideo && media.some(v => v.record.kind === "video")}
                />
                {recording && (
                  <p className="text-xs text-muted-foreground">
                    Proximidade à linha:{" "}
                    {proximity(sensors.current?.gpsLast ?? null, m, segment, false)}
                  </p>
                )}
                {!recording &&
                  evidence(
                    media.filter((v) =>
                      work.stage === 2
                        ? v.record.kind === "video"
                        : v.record.endpoint === point && v.record.purpose !== "occurrence",
                    ),
                  )}
              </>
            )}
            {work.stage === 4 && (
              <ConditionsStep
                ref={conditions}
                draftDimension={draftDimension}
                onDimensionText={setDraftDimension}
                mission={m}
                execution={e}
                disabled={frozen || busy}
                photoPending={photoPending}
                onCloseCamera={()=>capture.current?.closePreview()}
                onChange={change}
                photos={e.media.filter((v) => v.kind !== "video")}
                urls={urls}
                onPreview={async video => { if (latest.current.state !== "draft") return; await capture.current?.preview(video); }}
                onCapture={(i,current)=>occurrencePhoto(i,current)}
                onPhoto={(i,f,current)=>occurrencePhoto(i,current,f)}
              />
            )}
            {work.stage === 5 && (
              <>
                <h2 className="text-xl font-bold">Revisar vistoria</h2>
                <p className="text-sm">
                  {e.media.length} evidências · {e.occurrences.length} ocorrências ·{" "}
                  {frozen
                    ? "Versão preservada; correções exigem nova coleta"
                    : "Salva ao longo do roteiro"}
                </p>
                {frozen || !work.complete_flow ? <p className="text-sm">Cobertura registrada: {e.coverage === "full" ? "Todo o segmento" : e.coverage === "partial" ? "Parte do segmento" : "Não informada"}.</p> : <p className="text-sm">Vistoria completa ao concluir as etapas obrigatórias e finalizar; rascunho ainda não finalizado.</p>}
                <p className="text-sm">
                  Umidade:{" "}
                  {(
                    {
                      dry: "Seco",
                      damp: "Úmido",
                      wet: "Molhado",
                      mixed: "Misto",
                      unknown: "Não sei informar",
                    } as Record<string, string>
                  )[e.answers["wetness"] ?? ""] ?? "Sem resposta"}{" "}
                  · Dimensão:{" "}
                  {e.answers["tile_size_cm"]
                    ? `${e.answers["tile_size_cm"]} cm (${e.answers["tile_size_source"]})`
                    : e.answers["tile_size_source"] === "unknown" ? "Não sei informar" : "Sem resposta"}
                </p>
                <p className="text-sm break-words">Cor dos blocos de alerta: {colourLabel(e.answers["alert_colour"])}</p>
                <p className="text-sm break-words">Cor dos blocos direcionais: {colourLabel(e.answers["directional_colour"])}</p>
                <p className="text-sm break-words">
                  Conservação: {e.answers["condition"] === "unknown" ? "Não sei informar" : ({ good: "Boa", regular: "Regular", bad: "Ruim", blocked: "Obstruído" } as Record<string,string>)[e.answers["condition"] ?? ""] ?? e.answers["condition"] ?? "Sem resposta"} · Limpeza: {e.answers["cleanliness"] === "unknown" ? "Não sei informar" : ({ clean: "Limpo", partly_dirty: "Parcialmente sujo", very_dirty: "Muito sujo" } as Record<string,string>)[e.answers["cleanliness"] ?? ""] ?? e.answers["cleanliness"] ?? "Sem resposta"}
                </p>
                <p className="text-sm break-words">Continuidade interrompida: {e.answers["interruptions"] === "unknown" ? "Não sei informar" : e.answers["interruptions"] === "yes" ? "Sim" : e.answers["interruptions"] === "no" ? "Não" : "Sem resposta"} · Juntas: {e.answers["joints"] === "unknown" ? "Não sei informar" : ({ good: "Boas", irregular: "Irregulares", damaged: "Danificadas" } as Record<string,string>)[e.answers["joints"] ?? ""] ?? e.answers["joints"] ?? "Sem resposta"}</p>
                {e.answers["colour"] !== undefined && <p className="text-sm break-words">Registro anterior — cor genérica: {e.answers["colour"]}</p>}
                <details>
                  <summary className="cursor-pointer font-semibold">
                    Evidências e clipes ({media.length})
                  </summary>
                  {evidence(media)}
                </details>
                <details open={pending.length > 0}>
                  <summary className="font-semibold cursor-pointer">
                    Pendências ({pending.length})
                  </summary>
                  <div className="space-y-3 mt-2">
                    {pending.map((p) => (
                      <label className="block text-sm" key={`${p.request}-${p.endpoint}`}>
                        {requestLabel(p.request)}
                        <input
                          className={field}
                          placeholder="Motivo da pendência"
                          disabled={frozen}
                          value={
                            e.missing_evidence.find(
                              (v) => v.request === p.request && v.endpoint === p.endpoint,
                            )?.reason ?? ""
                          }
                          onChange={(v) =>
                            change({
                              ...latest.current.execution,
                              missing_evidence: [
                                ...latest.current.execution.missing_evidence.filter(
                                  (x) => x.request !== p.request || x.endpoint !== p.endpoint,
                                ),
                                { ...p, reason: v.target.value },
                              ],
                            })
                          }
                        />
                      </label>
                    ))}
                  </div>
                </details>
                <p className="text-xs text-muted-foreground">
                  Sensores opcionais ausentes não impedem salvar. Clipes não são concatenados nem
                  lacunas somadas como percurso contínuo.
                </p>
                <div className="grid gap-3 sm:grid-cols-2">
                  <Button
                    variant="field"
                    size="xl"
                    disabled={!!sendReason}
                    aria-describedby="send-reason"
                    onClick={() => void run(send)}
                  >
                    Enviar agora
                  </Button>
                </div>
                {sendReason && <p id="send-reason" className="text-sm flex items-center gap-2"><CircleAlert aria-hidden="true" />{sendReason}</p>}
                {ready && (
                  <Button variant="outline" size="tap" onClick={() => setReadyOpen(true)}>
                    Abrir arquivo pronto
                  </Button>
                )}
                <details>
                  <summary className="cursor-pointer">E-mail de devolução</summary>
                  <label className="block">
                    E-mail
                    <input
                      className={field}
                      type="email"
                      value={email}
                      onChange={(v) => setEmail(v.target.value)}
                    />
                  </label>
                  <div className="flex flex-wrap gap-2 mt-2">
                    <Button
                      variant="outline"
                      size="tap"
                      onClick={() =>
                        void navigator.clipboard
                          .writeText(email)
                          .catch(() => setMessage("Não foi possível copiar."))
                      }
                    >
                      <Copy />
                      Copiar e-mail
                    </Button>
                    <Button
                      variant="outline"
                      size="tap"
                      onClick={() => {
                        try {
                          window.location.href = mailto(
                            email,
                            String(segment.number),
                            e.id,
                            `Vistoria; ${pending.length} pendências.`,
                          );
                        } catch (err) {
                          setMessage(String(err));
                        }
                      }}
                    >
                      <Mail />
                      Preparar e-mail
                    </Button>
                  </div>
                  <p className="text-xs text-muted-foreground">
                    E-mail abre sem anexo. Anexe o ZIP baixado; arquivos grandes podem exigir
                    compartilhamento como documento ou link obtido por você.
                  </p>
                </details>
              </>
            )}
          </div>
          {diagnostics && <div className="mx-auto max-w-3xl px-4 pb-4"><IntegrityPanel items={diagnostics} busy={busy}
            onDownload={id=>void run(async()=>{ const rec=diagnostics.find(d=>d.id===id)?.recovery?.status==="recovered" ? (await recoverPhoto(id)).blob : undefined; const blob=rec ?? await preservationBlob(id); const item=media.find(v=>v.id===id); downloadBlob(blob,`preservacao-${id}.${item?.record.file.split(".").at(-1) ?? "bin"}`); })}
            onReport={()=>downloadBlob(new Blob([JSON.stringify({ execution_id:e.id, at:new Date().toISOString(), ...diagnosticBuildMeta(work.created_build), media:diagnostics },null,2)],{type:"application/json"}),`diagnostico-${e.id}.json`)}
            onReplacement={()=>void run(async()=>{ await db.start(snapshot,e.segment_id,e.id); setMessage("Nova coleta vinculada criada. Volte às missões para abri-la; esta versão e seus originais permanecem preservados."); })}
          /></div>}
          {frozen && !diagnostics && <div className="mx-auto max-w-3xl px-4 pb-4"><Button variant="outline" size="tap" disabled={busy} onClick={()=>void run(async()=>{setDiagnostics(await diagnoseExecution(e.id));})}>Diagnosticar originais locais</Button></div>}
          {work.stage < 5 && (
            <footer className="tactile-action sticky bottom-0 z-10 border-t border-border bg-background px-4 py-3">
              <Button
                variant={recording ? "destructive" : "field"}
                size="xl"
                className="mx-auto w-full max-w-3xl flex whitespace-normal"
                disabled={recording ? busy : work.stage === 4 && !frozen ? busy || !!saveError || photoPending : !!continueReason}
                aria-describedby="continue-reason"
                onClick={() => {
                  if (frozen) {
                    setWork({ ...work, stage: Math.min(5, work.stage + 1) });
                    return;
                  }
                  if (conditions.current && !conditions.current.commit()) return;
                  void run(async () => {
                    if (work.stage === 0) {
                      sensors.current?.event(
                        "manual_confirmed",
                        "Início localizado visualmente pelo agente",
                      );
                      sensors.current?.event(
                        "location_check",
                        JSON.stringify({
                          target: "start",
                          status: proximity(sensors.current?.gpsLast ?? null, m, segment, true),
                          distance_m: distanceToSegment(
                            sensors.current?.gpsLast ?? null,
                            m,
                            segment,
                            true,
                          ),
                          accuracy_m: sensors.current?.gpsLast?.accuracy_m ?? null,
                        }),
                      );
                      await persist({
                        ...completeStage(latest.current, 0),
                        stage: 1,
                        execution: {
                          ...latest.current.execution,
                          answers: {
                            ...latest.current.execution.answers,
                            context_confirmed: "yes",
                          },
                        },
                      });
                    } else if (work.stage === 2 && recording) {
                      try { await capture.current?.stop(); } finally { setRecording(false); }
                      await saved();
                    } else {
                      const blocked = navigationProblem(latest.current, m, media, work.stage + 1);
                      if (blocked) throw Error(blocked.problem);
                      await persist({ ...completeStage(latest.current, work.stage), stage: Math.min(5, work.stage + 1) });
                      setPurpose("alert");
                    }
                  }, recording);
                }}
              >
                {recording && <Square aria-hidden="true" />}
                {frozen ? "Continuar revisão" : work.stage === 0 ? "Localizei o início" : recording ? "Parar filmagem" : work.stage === 1 ? "Ir para filmar" : work.stage === 2 ? "Continuar" : work.stage === 3 ? "Informar condições" : "Revisar vistoria"}
              </Button>
              {!recording && continueReason && <p id="continue-reason" className="mx-auto max-w-3xl mt-2 text-sm flex items-center gap-2"><CircleAlert aria-hidden="true" />{continueReason}</p>}
            </footer>
          )}
        </>
      )}
      {readyOpen && ready && (
        <div
          className="fixed inset-0 z-50 bg-nav/60 flex items-end sm:items-center justify-center p-4"
          role="dialog"
          aria-modal="true"
          aria-label="Arquivo pronto"
        >
          <div className="w-full max-w-md bg-background rounded-lg p-5 space-y-4">
            <h2 className="text-xl font-bold">Arquivo pronto</h2>
            <p className="break-all text-sm">
              Segmento {segment.number} · {executionDate(e.captured_at)} · {(ready.blob.size / 1048576).toFixed(1)} MiB
            </p>
            <details><summary className="text-sm cursor-pointer">Detalhes técnicos do arquivo</summary><p className="break-all text-xs">{ready.filename}</p></details>
            <Button variant="field" size="xl" className="w-full" onClick={() => void share()}>
              <Share2 />
              Compartilhar
            </Button>
            <Button
              variant="outline"
              size="xl"
              className="w-full"
              onClick={() => {
                downloadBlob(ready.blob, ready.filename);
                void db.transport(e.id, "download_requested");
              }}
            >
              <Download />
              Baixar arquivo
            </Button>
            <Button
              variant="ghost"
              size="tap"
              className="w-full"
              onClick={() => {
                setReadyOpen(false);
                setMessage("Arquivo e vistoria preservados.");
              }}
            >
              Cancelar
            </Button>
            <p className="text-xs text-muted-foreground">
              WhatsApp: envie como documento. Compartilhar não confirma entrega. Limite local 200
              MiB.
            </p>
          </div>
        </div>
      )}
    </section>
  );
}

