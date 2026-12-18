import { useEffect, useRef, useState } from "react";
import {
  Camera,
  Video,
  Square,
  Play,
  Flag,
  Download,
  Share2,
  Mail,
  Copy,
  Check,
  ChevronRight,
  LocateFixed,
  Compass,
  Activity,
} from "lucide-react";
import { Button } from "../ui/button";
import {
  type Snapshot,
  type Work,
  type MediaItem,
  saveWork,
  get,
  all,
  mediaBlob,
  finishMedia,
  excludeInterrupted,
  write,
  locked,
  finalize,
  transport,
  mutation,
} from "@/lib/tactile/db";
import { endpoints, pendingEvidence, requests, type Execution } from "@/lib/tactile/contract";
import { Capture, attach } from "@/lib/tactile/capture";
import {
  SensorSession,
  manualSteps,
  proximity,
  distanceToSegment,
  type Sensors,
  sensorNames,
} from "@/lib/tactile/sensors";
import { prepare, readyFile, mailto } from "@/lib/tactile/export";
import { downloadBlob } from "@/lib/exportResults";
import type { Prepared } from "@/lib/tactile/db";
import { DraftPersistence } from "@/lib/tactile/draft-persistence";
import { walkingAlert, mediaLabel, requestLabel } from "@/lib/tactile/presentation";
const stages = [
  "Localizar",
  "Contexto e umidade",
  "Fotos iniciais",
  "Filmar",
  "Fotos finais",
  "Conferir / exportar",
];
const statuses = {
  not_requested: "Não solicitado",
  denied: "Não autorizado",
  unavailable: "Indisponível",
  unreliable: "Sem leitura confiável",
  collected: "Coletado",
};
const field = "min-h-12 w-full rounded-lg border-2 border-input bg-card px-3";
export function ExecutionPanel({
  snapshot,
  initial,
  onChange,
}: {
  snapshot: Snapshot;
  initial: Work;
  onChange: () => Promise<void>;
}) {
  const [work, setWork] = useState(initial),
    [message, setMessage] = useState(""),
    [busy, setBusy] = useState(false),
    [recording, setRecording] = useState(false),
    [elapsed, setElapsed] = useState(0),
    [ready, setReady] = useState<Prepared | null>(null),
    [file, setFile] = useState<File | null>(null),
    [media, setMedia] = useState<MediaItem[]>([]),
    [mediaUrls, setMediaUrls] = useState<Record<string, string>>({}),
    [guides, setGuides] = useState<Record<string, string>>({}),
    [reference, setReference] = useState(false),
    [steps, setSteps] = useState(""),
    [dimension, setDimension] = useState(""),
    [uncertainty, setUncertainty] = useState(""),
    [link, setLink] = useState("");
  const [email, setEmail] = useState(
    snapshot.mission.return_contact?.email ??
      (snapshot.mission.project_id.toLowerCase().includes("gragoata") ||
      snapshot.mission.project_id.toLowerCase().includes("gragoatá")
        ? "contact@example.invalid"
        : ""),
  );
  const [saveError, setSaveError] = useState<string | null>(null);
  const [, refreshSensors] = useState(0);
  const persistence = useRef<DraftPersistence<Work> | null>(null);
  if (!persistence.current) persistence.current = new DraftPersistence(saveWork, setSaveError);
  const [vectorOpen, setVectorOpen] = useState(false);
  const [purpose, setPurpose] = useState<"context" | "alert" | "occurrence">("context");
  const camera = useRef<HTMLVideoElement>(null),
    capture = useRef<Capture | null>(null),
    sensors = useRef<SensorSession | null>(null),
    latest = useRef(work),
    abort = useRef<AbortController | null>(null);
  latest.current = work;
  const m = snapshot.mission,
    e = work.execution,
    segment = m.segments.find((s) => s.id === e.segment_id);
  const frozen = work.state !== "draft";
  useEffect(() => {
    const session = new SensorSession(initial.id, initial.sensors as Sensors | undefined, () => refreshSensors((n) => n + 1), snapshot.mission.collection);
    sensors.current = session;
    const instance = new Capture(initial.id, session, (text) => {
      setMessage(text);
      if (text.includes("guardado") || text.includes("interromp")) {
        setRecording(false);
        void reload();
      }
    });
    capture.current = instance;
    const timer = setInterval(() => {
      if (instance.recorder?.state === "recording")
        setElapsed((performance.now() - instance.started) / 1000);
      const advice = session.paceAdvice(snapshot.mission);
      if (advice) setMessage(advice);
      const seg = snapshot.mission.segments.find((v) => v.id === latest.current.execution.segment_id);
      if (seg && instance.recorder?.state === "recording") {
        const gps = session.gpsLast;
        session.event("location_check", JSON.stringify({ target: "line", status: proximity(gps, snapshot.mission, seg, false),
          distance_m: distanceToSegment(gps, snapshot.mission, seg, false), accuracy_m: gps?.accuracy_m ?? null,
          timestamp: gps?.timestamp ?? null }));
      }
      if (latest.current.state === "draft")
        void persist({ ...latest.current, sensors: structuredClone(session.data) });
    }, 5000);
    void reload();
    return () => {
      clearInterval(timer);
      instance.dispose();
      session.dispose();
      abort.current?.abort();
    };
    // Mount only per execution; immutable identity is the component key.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [initial.id]);
  useEffect(() => {
    const urls: string[] = [];
    void (async () => {
      const pkg = await get<{ files: Record<string, Uint8Array> }>(
        "packages",
        snapshot.manifest.package_id,
      );
      const gs = m.locator
        ? { overview: { file: m.locator.overview_file }, detail: { file: m.locator.detail_file } }
        : segment
          ? m.segment_guides?.[segment.id]
          : null;
      const next: Record<string, string> = {};
      if (pkg && gs)
        for (const name of ["overview", "detail"] as const) {
          const bytes = pkg.files[gs[name].file];
          if (bytes) {
            const url = URL.createObjectURL(new Blob([bytes as BlobPart], { type: "image/png" }));
            urls.push(url);
            next[name] = url;
          }
        }
      setGuides(next);
    })();
    return () => urls.forEach(URL.revokeObjectURL);
  }, [snapshot, segment, m]);
  useEffect(() => {
    const urls: string[] = [];
    void (async () => {
      const next: Record<string, string> = {};
      for (const item of media) {
        let blob: Blob;
        try { blob = await mediaBlob(item.id); }
        catch { setMessage("Não foi possível ler uma evidência; os chunks locais foram preservados."); continue; }
        const url = URL.createObjectURL(blob);
        urls.push(url);
        next[item.id] = url;
      }
      setMediaUrls(next);
    })();
    return () => urls.forEach(URL.revokeObjectURL);
  }, [media]);
  async function reload() {
    const w = await get<Work>("executions", initial.id);
    if (w && !persistence.current?.error) {
      latest.current = w;
      setWork(w);
    }
    setMedia((await all<MediaItem>("media")).filter((v) => v.execution_id === initial.id));
    const p = await get<Prepared>("exports", initial.id);
    if (p) {
      setReady(p);
      setFile(readyFile(p));
    }
    await onChange();
  }
  function persist(next: Work) {
    latest.current = next;
    setWork(next);
    return persistence.current?.save(next) ?? Promise.resolve(false);
  }
  function answer(key: string, value: string) {
    void persist({
      ...latest.current,
      execution: {
        ...latest.current.execution,
        answers: { ...latest.current.execution.answers, [key]: value },
      },
    });
  }
  async function run(action: () => Promise<unknown>, allowUnsaved = false) {
    setBusy(true);
    setMessage("");
    try {
      if (!allowUnsaved) await persistence.current?.requireSaved();
      await action();
      await reload();
    } catch (err) {
      setMessage(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }
  async function addFile(f: File, isVideo: boolean, origin: "file" | "native_camera") {
    if (!segment) return;
    abort.current = new AbortController();
    await run(async () => {
      await attach(
        e.id,
        f,
        {
          endpoint: isVideo ? null : work.stage === 4 ? ep.end : ep.start,
          purpose: isVideo ? "video" : purpose,
          origin,
        },
        abort.current?.signal,
      );

    });
  }
  async function confirmMedia(item: MediaItem) {
    await locked(async () => {
      const w = await get<Work>("executions", e.id);
      if (!w || w.state !== "draft") throw Error("Execução congelada");
      const rec = { ...item.record, legibility: "confirmed" as const };
      const database = await import("@/lib/tactile/db").then((v) => v.openDb());
      const { tx, done } = await mutation(database, ["executions", "media"]);
      tx.objectStore("media").put({ ...item, record: rec });
      tx.objectStore("executions").put({ ...w, execution: {
        ...w.execution, media: w.execution.media.map((v) => v.id === item.id ? rec : v),
      } });
      await done;
    });
  }
  async function share() {
    if (!file) return;
    try {
      if (
        typeof navigator.canShare !== "function" ||
        !navigator.canShare({ files: [file] }) ||
        typeof navigator.share !== "function"
      ) {
        setMessage("Compartilhamento de ZIP indisponível; salve o arquivo.");
        return;
      }
      // Critical: navigator.share is called before any await, with the File already in React state.
      const promise = navigator.share({
        files: [file],
        title: `Vistoria ${segment?.number ?? ""}`,
      });
      await promise;
      setMessage("Arquivo encaminhado ao sistema; envio e recebimento não comprovados.");
      await transport(e.id, "share_handoff");
    } catch (err) {
      if (err instanceof DOMException && err.name === "AbortError") {
        setMessage("Compartilhamento cancelado; ZIP e coleta preservados.");
        return;
      }
      setMessage(
        "Arquivo recusado ou compartilhamento interrompido. Use Salvar ZIP; nada foi apagado.",
      );
      await transport(e.id, "share_error");
    }
  }
  if (!segment) return <p role="alert">Segmento não encontrado no snapshot original.</p>;
  const ep = endpoints(m, segment),
    r = requests(m),
    pending = pendingEvidence(m, e),
    point = work.stage === 4 ? ep.end : ep.start,
    session = sensors.current;
  return (
    <section className="mt-5 space-y-4 border-t border-border pt-5">
      <div>
        <p className="text-xs text-muted-foreground">
          Revisão {String(e.mission_revision)}
        </p>
        <h2 className="text-xl font-bold">
          Segmento {segment.number} · {e.direction}
        </h2>
        <p className="text-sm">Agente de campo: {m.operator.name}</p>
        <p className="text-sm">
          {work.state === "prepared"
            ? "ZIP preparado — não significa entregue"
            : work.state === "finalized"
              ? "Execução finalizada"
              : "Em andamento"}
        </p>
      </div>
      <ol aria-label="Etapas da vistoria" className="grid grid-cols-2 gap-2">
        {stages.map((label, i) => (
          <li key={label}>
            <Button
              variant={work.stage === i ? "field" : "outline"}
              size="tap"
              className="w-full justify-start text-left whitespace-normal"
              disabled={busy || recording}
              onClick={() =>
                frozen
                  ? setWork({ ...work, stage: i })
                  : void persist({ ...latest.current, stage: i })
              }
            >
              <span className="shrink-0">{i + 1}.</span>
              {label}
            </Button>
          </li>
        ))}
      </ol>
      {saveError && (
        <div role="alert" className="border border-destructive rounded-lg p-3 space-y-2">
          <p>Não foi possível salvar: {saveError}. Suas alterações continuam nesta tela; a finalização está bloqueada.</p>
          <Button variant="outline" size="tap" disabled={busy} onClick={() => {
            void (async () => {
              setBusy(true);
              await persistence.current?.retry(latest.current);
              setBusy(false);
            })();
          }}>Tentar salvar novamente</Button>
        </div>
      )}
      {message && (
        <p role="status" className="rounded-lg border border-warning bg-secondary p-3 text-sm">
          {message}
        </p>
      )}
      {work.stage === 0 && (
        <div className="space-y-3">
          <h3 className="font-bold">
            Partida em {ep.start} → chegada em {ep.end}
          </h3>
          <p>
            {ep.startDescription} → {ep.endDescription}
          </p>
          <p className="text-sm">{m.contexts[segment.id]?.context ?? ""}</p>
          <p className="text-sm text-muted-foreground">{m.instructions}</p>
          {["overview", "detail"].map(
            (name) =>
              guides[name] && (
                <figure key={name}>
                  <img
                    src={guides[name]}
                    alt={
                      name === "overview"
                        ? `Mapa geral do segmento ${segment.number}`
                        : `Detalhe do segmento ${segment.number}`
                    }
                    className="max-h-96 w-full object-contain"
                  />
                  <figcaption className="text-xs text-muted-foreground">
                    {name === "overview" ? "Mapa geral" : "Imagem de detalhe"} · A/B geométricos ·
                    EPSG:4326
                  </figcaption>
                </figure>
              ),
          )}
          <details onToggle={(event) => setVectorOpen(event.currentTarget.open)}>
            <summary className="cursor-pointer font-semibold">Mapa vetorial offline</summary>
            {vectorOpen && <LegacyVector snapshot={snapshot} segmentId={segment.id} />}
          </details>
          <p className="font-semibold">GPS: {proximity(session?.gpsLast ?? null, m, segment, true)}</p>
          <Button
            variant="outline"
            size="tap"
            onClick={() => void run(async () => session?.requestGPS())}
          >
            <LocateFixed />
            Solicitar GPS opcional
          </Button>
          <label className="block font-semibold">
            Confirmação visual
            <select
              className={field}
              disabled={frozen}
              value={e.answers["context_confirmed"] ?? "unknown"}
              onChange={(v) => {
                const value = v.target.value;
                session?.event("location_check", JSON.stringify({ target: "start", status: proximity(session.gpsLast, m, segment, true),
                  distance_m: distanceToSegment(session.gpsLast, m, segment, true), accuracy_m: session.gpsLast?.accuracy_m ?? null }));
                if (value === "yes") session?.event("manual_confirmed", "Contexto confirmado visualmente pelo agente");
                void persist({ ...latest.current, sensors: structuredClone(session?.data ?? null), execution: {
                  ...latest.current.execution, answers: { ...latest.current.execution.answers, context_confirmed: value },
                } });
              }}
            >
              <option value="unknown">Não foi possível confirmar</option>
              <option value="yes">Contexto confirmado manualmente</option>
              <option value="no">Contexto não corresponde</option>
            </select>
          </label>
        </div>
      )}
      {work.stage === 1 && (
        <div className="space-y-3">
          {r["wetness"] && (
            <label className="block font-semibold">
              Umidade
              <select
                className={field}
                disabled={frozen}
                value={e.answers["wetness"] ?? "unknown"}
                onChange={(v) => answer("wetness", v.target.value)}
              >
                {[
                  ["dry", "Seco"],
                  ["damp", "Úmido"],
                  ["wet", "Molhado"],
                  ["mixed", "Misto"],
                  ["unknown", "Não foi possível avaliar"],
                ].map(([v, l]) => (
                  <option key={v} value={v}>
                    {l}
                  </option>
                ))}
              </select>
            </label>
          )}
          {(["A", "B"] as const).map((p) => (
            <label key={p} className="block font-semibold">
              Bloco de alerta em {p}
              <select
                className={field}
                disabled={frozen}
                value={
                  e.answers[
                    m.collection ? `${p === ep.start ? "start" : "end"}_alert` : `alert_${p}`
                  ] ??
                  e.answers[`alert_${p}`] ??
                  "unknown"
                }
                onChange={(v) =>
                  answer(
                    m.collection ? `${p === ep.start ? "start" : "end"}_alert` : `alert_${p}`,
                    v.target.value,
                  )
                }
              >
                <option value="unknown">Não foi possível identificar</option>
                <option value="present">Presente</option>
                <option value="absent">Ausente</option>
              </select>
            </label>
          ))}
          <label className="block font-semibold">
            Tipo físico de placa
            <select
              className={field}
              disabled={frozen}
              value={e.answers["tile_type"] ?? "indeterminado"}
              onChange={(v) => answer("tile_type", v.target.value)}
            >
              <option value="indeterminado">Indeterminado</option>
              <option value="direcional">Direcional</option>
              <option value="alerta">Alerta</option>
            </select>
          </label>
          {r["tile_dimension"] && (
            <p className="text-sm">
              Dimensão conhecida da placa:{" "}
              {m.tile_cm === null ? "não informada" : `${m.tile_cm} cm`}. Não pressupõe comprimento
              ou conformidade.
            </p>
          )}
          {r["tile_dimension"] && m.tile_cm === null && (
            <div className="space-y-2">
              <label className="block">
                Dimensão medida da placa (cm)
                <input
                  type="number"
                  step="any"
                  min="0"
                  className={field}
                  disabled={frozen}
                  value={dimension}
                  onChange={(v) => setDimension(v.target.value)}
                />
              </label>
              <label className="block">
                Incerteza informada (cm)
                <input
                  type="number"
                  step="any"
                  min="0"
                  className={field}
                  disabled={frozen}
                  value={uncertainty}
                  onChange={(v) => setUncertainty(v.target.value)}
                />
              </label>
              <Button
                variant="outline"
                size="tap"
                disabled={frozen || dimension === "" || uncertainty === ""}
                onClick={() => {
                  const value = Number(dimension),
                    u = Number(uncertainty);
                  if (
                    !Number.isFinite(value) ||
                    !Number.isFinite(u) ||
                    value <= 0 ||
                    value > 100000 ||
                    u < 0 ||
                    u > 100000
                  ) {
                    setMessage("Medição inválida");
                    return;
                  }
                  void persist({
                    ...latest.current,
                    execution: {
                      ...latest.current.execution,
                      measurements: {
                        ...latest.current.execution.measurements,
                        tile_dimension: { value, uncertainty: u, unit: "cm", method: "ruler" },
                      },
                    },
                  });
                }}
              >
                Registrar medição com régua
              </Button>
              <p className="text-xs text-muted-foreground">
                Sem precisão conhecida, deixe sem medição. Não preencher incerteza zero por ausência
                de informação.
              </p>
            </div>
          )}
          <label className="block">
            Notas / mudanças no segmento
            <textarea
              className={`${field} py-2`}
              disabled={frozen}
              value={e.note}
              onChange={(v) =>
                void persist({
                  ...latest.current,
                  execution: { ...latest.current.execution, note: v.target.value },
                })
              }
            />
          </label>
        </div>
      )}
      {(work.stage === 2 || work.stage === 4) && (
        <div className="space-y-3">
          <h3 className="font-bold">
            Fotos {work.stage === 2 ? "iniciais" : "finais"} · extremo {point}
          </h3>
          <p className="text-sm">{work.stage === 2 ? ep.startDescription : ep.endDescription}</p>
          <p className="text-sm">
            {walkingAlert(m, e, point) === "absent"
              ? "Alerta ausente: foto próxima dispensada; mantenha o contexto."
              : walkingAlert(m, e, point) === "present"
                ? "Alerta presente: registre o contexto e o bloco próximo, quando solicitado."
                : "Não foi possível identificar o alerta; mantenha o contexto e registre a pendência."}
          </p>
          <label className="block">
            Finalidade
            <select
              className={field}
              value={purpose}
              onChange={(v) => setPurpose(v.target.value as typeof purpose)}
            >
              <option value="context">Contexto</option>
              <option value="alert">Bloco de alerta</option>
              <option value="occurrence">Ocorrência</option>
            </select>
          </label>
          <label className="block">
            Capturar foto pela câmera nativa
            <input
              disabled={frozen || busy || recording}
              className="block w-full text-sm"
              type="file"
              accept="image/jpeg,image/png,image/webp"
              capture="environment"
              onChange={(v) => {
                const f = v.target.files?.[0];
                if (f) void addFile(f, false, "native_camera");
                v.target.value = "";
              }}
            />
          </label>
          <label className="block">
            Selecionar foto original
            <input
              disabled={frozen || busy || recording}
              className="block w-full text-sm"
              type="file"
              accept="image/jpeg,image/png,image/webp"
              onChange={(v) => {
                const f = v.target.files?.[0];
                if (f) void addFile(f, false, "file");
                v.target.value = "";
              }}
            />
          </label>
          <p className="text-xs text-muted-foreground">
            Arquivo externo não recebe GPS nem data de captura atuais. Original preservado; confirme
            a legibilidade abaixo.
          </p>
        </div>
      )}
      {work.stage === 3 && (
        <div className="space-y-3">
          <div className="relative aspect-[3/4] overflow-hidden rounded-lg bg-nav">
            <video
              ref={camera}
              muted
              playsInline
              className="h-full w-full object-contain"
              aria-label="Prévia da câmera traseira"
            />
            <div className="absolute inset-x-0 top-0 flex justify-between bg-nav/90 px-3 py-2 text-sm text-nav-foreground">
              <span>
                {segment.number} · {e.direction}
              </span>
              <span>{Math.floor(elapsed)} s</span>
            </div>
            <div className="absolute inset-x-0 bottom-0 flex items-center justify-around gap-2 bg-nav/90 p-2 text-nav-foreground">
              {recording ? (
                <Button
                  variant="destructive"
                  size="tap"
                  onClick={() => void run(() => capture.current?.stop() ?? Promise.resolve(), true)}
                >
                  <Square />
                  Parar
                </Button>
              ) : (
                <Button
                  variant="field"
                  size="tap"
                  disabled={frozen || busy || !capture.current?.stream}
                  onClick={() =>
                    void run(async () => {
                      await capture.current?.start();
                      setRecording(true);
                      setElapsed(0);
                    })
                  }
                >
                  <Video />
                  Gravar
                </Button>
              )}
              <Button
                variant="outline"
                size="tap"
                disabled={frozen}
                onClick={() => {
                  session?.event("occurrence");
                  const current = latest.current.execution;
                  void persist({
                    ...latest.current,
                    execution: {
                      ...current,
                      occurrences: [
                        ...current.occurrences,
                        {
                          description: "Ocorrência marcada; descrever depois",
                          ...(recording && capture.current?.mediaId
                            ? {
                                media_id: capture.current.mediaId,
                                seconds: (performance.now() - capture.current.started) / 1000,
                              }
                            : {}),
                        },
                      ],
                    },
                  });
                }}
              >
                <Flag />
                Ocorrência
              </Button>
            </div>
          </div>
          {recording && (
            <aside aria-label="Sensores durante gravação" className="border-t border-border py-2 text-xs text-muted-foreground space-y-1">
              <p>Proximidade à linha: {proximity(session?.gpsLast ?? null, m, segment, false)}</p>
              <p>GPS: {statuses[session?.data.availability.gps.status ?? "not_requested"]} · Bússola: {statuses[session?.data.availability.compass.status ?? "not_requested"]} · Inclinação: {statuses[session?.data.availability.inclination.status ?? "not_requested"]}</p>
              <p>Altitude: {statuses[session?.data.availability.altitude.status ?? "not_requested"]} · Passos: {statuses[session?.data.availability.steps.status ?? "not_requested"]} · Ritmo: {statuses[session?.data.availability.pace.status ?? "not_requested"]}</p>
            </aside>
          )}
          <Button
            variant="outline"
            size="tap"
            className="w-full"
            disabled={frozen || busy || recording}
            onClick={() =>
              void run(async () => {
                if (!camera.current) return;
                await capture.current?.preview(camera.current);
              })
            }
          >
            <Camera />
            Abrir câmera traseira
          </Button>
          {recording && (
            <Button
              variant="outline"
              size="tap"
              onClick={() => void run(async () => capture.current?.photo(ep.start, "occurrence"))}
            >
              <Camera />
              Foto de ocorrência sem parar
            </Button>
          )}
          <p className="text-xs text-muted-foreground">
            Áudio desligado. Preferência 1080p/30 fps; parâmetros efetivos dependem do aparelho. Sem
            corte automático em 60 s. Painel não é gravado no vídeo.
          </p>
          <label className="block">
            Anexar vídeo original
            <input
              disabled={frozen || busy || recording}
              type="file"
              accept="video/*,.mov,.mp4,.m4v,.webm,.mkv,.avi"
              onChange={(v) => {
                const f = v.target.files?.[0];
                if (f) void addFile(f, true, "file");
                v.target.value = "";
              }}
            />
          </label>
          <label className="block">
            Capturar vídeo pela câmera nativa
            <input
              disabled={frozen || busy || recording}
              type="file"
              accept="video/*"
              capture="environment"
              onChange={(v) => {
                const f = v.target.files?.[0];
                if (f) void addFile(f, true, "native_camera");
                v.target.value = "";
              }}
            />
          </label>
          <p className="text-xs text-muted-foreground">
            Vídeo anexado: sincronização desconhecida. Não há promessa de recuperação integral após
            fechamento forçado.
          </p>
        </div>
      )}
      <details>
        <summary className="cursor-pointer font-semibold">Sensores opcionais</summary>
        <div className="mt-3 space-y-3">
          <ul className="text-sm">
            {sensorNames.map((n) => (
              <li key={n}>
                {
                  {
                    gps: "GPS",
                    compass: "Bússola",
                    inclination: "Inclinação do aparelho",
                    altitude: "Altitude do aparelho",
                    steps: "Passos",
                    pace: "Ritmo",
                  }[n]
                }
                : {statuses[session?.data.availability[n].status ?? "not_requested"]}{" "}
                {session?.data.availability[n].reason}
              </li>
            ))}
          </ul>
          <div className="flex flex-wrap gap-2">
            <Button
              variant="outline"
              size="tap"
              disabled={frozen}
              onClick={() => void run(async () => session?.requestGPS())}
            >
              <LocateFixed />
              GPS / altitude
            </Button>
            <Button
              variant="outline"
              size="tap"
              disabled={frozen}
              onClick={() => void run(async () => session?.requestOrientation())}
            >
              <Compass />
              Bússola / inclinação
            </Button>
            <Button
              variant="outline"
              size="tap"
              disabled={frozen}
              onClick={() => void run(async () => session?.requestMotion())}
            >
              <Activity />
              Movimento experimental
            </Button>
          </div>
          <Button
            variant="outline"
            size="tap"
            disabled={frozen}
            onClick={() => {
              session?.setReference();
              setReference(!!session?.reference);
            }}
          >
            {reference ? "Referência registrada" : "Registrar posição inicial de filmagem"}
          </Button>
          <p className="text-xs text-muted-foreground">
            Pitch/roll são do aparelho, não da calçada. Altitude WGS84 não é cota do piso. Rumo GPS
            não é direção da câmera. Passos por movimento indisponíveis até validação física; sem
            conversão em metros ou placas.
          </p>
          <label className="block">
            Passos manuais opcionais
            <input
              className={field}
              type="number"
              min="0"
              max="1000000"
              disabled={frozen}
              value={steps}
              onChange={(v) => setSteps(v.target.value)}
            />
          </label>
          <Button
            variant="outline"
            size="tap"
            disabled={frozen || steps === ""}
            onClick={() =>
              void run(async () => {
                if (session) {
                  session.data = manualSteps(
                    session.data,
                    Number(steps),
                    e.captured_at,
                    new Date().toISOString(),
                  );
                  await persist({ ...latest.current, sensors: structuredClone(session.data) });
                }
              })
            }
          >
            Registrar informação manual
          </Button>
        </div>
      </details>
      {media.length > 0 && (
        <section className="space-y-3">
          <h3 className="font-bold">Evidências guardadas</h3>
          {media.map((item) => (
            <article key={item.id} className="rounded-lg border border-border p-3">
              <p className="text-sm font-semibold">
                {mediaLabel(item.record, e.direction)} ·{" "}
                {(item.bytes / 1e6).toFixed(1)} MB ·{" "}
                {item.excluded_reason ? "Fora da remessa: " + item.excluded_reason : item.state === "saved" ? "Guardado" : item.state === "recording" ? "Gravando" : "Interrompido"}
              </p>
              {mediaUrls[item.id] &&
                (item.record.kind === "video" ? (
                  <video
                    src={mediaUrls[item.id]}
                    controls
                    playsInline
                    className="mt-2 max-h-72 w-full"
                  />
                ) : (
                  <img
                    src={mediaUrls[item.id]}
                    alt={mediaLabel(item.record, e.direction)}
                    className="mt-2 max-h-72 w-full object-contain"
                  />
                ))}
              {item.state === "interrupted" && !item.excluded_reason && !frozen && (
                <label className="block mt-3 text-sm">
                  Motivo para excluir da remessa (chunks ficam neste aparelho)
                  <input className={field} aria-label="Motivo de exclusão da evidência"
                    id={`exclude-${item.id}`} disabled={busy || recording} />
                  <Button variant="outline" size="tap" disabled={busy || recording}
                    onClick={() => void run(async () => {
                      const input = document.getElementById(`exclude-${item.id}`);
                      if (input instanceof HTMLInputElement) await excludeInterrupted(item.id, input.value);
                    })}>Excluir da remessa com motivo</Button>
                </label>
              )}
              {item.excluded_reason ? null : item.state !== "saved" ? (
                <Button
                  variant="outline"
                  size="tap"
                  disabled={recording || busy || frozen}
                  onClick={() => void run(() => finishMedia(item.id))}
                >
                  Recuperar chunks guardados
                </Button>
              ) : item.record.legibility === "confirmed" ? (
                <p className="text-sm text-success">Legibilidade confirmada pelo agente</p>
              ) : (
                <Button
                  variant="outline"
                  size="tap"
                  disabled={frozen || recording}
                  onClick={() => void run(() => confirmMedia(item))}
                >
                  <Check />
                  Confirmar legibilidade
                </Button>
              )}
            </article>
          ))}
        </section>
      )}
      {work.stage === 5 && (
        <div className="space-y-4">
          <label className="block font-semibold">
            Cobertura deste segmento
            <select
              className={field}
              disabled={frozen}
              value={e.coverage}
              onChange={(v) =>
                void persist({
                  ...latest.current,
                  execution: {
                    ...latest.current.execution,
                    coverage: v.target.value as Execution["coverage"],
                  },
                })
              }
            >
              <option value="unknown">Desconhecida</option>
              <option value="full">Completa</option>
              <option value="partial">Parcial</option>
            </select>
          </label>
          {e.occurrences.map((o, i) => (
            <label key={i} className="block">
              Ocorrência {i + 1}
              <textarea
                className={field}
                disabled={frozen}
                value={o.description}
                onChange={(v) => {
                  const occurrences = [...latest.current.execution.occurrences];
                  occurrences[i] = { ...o, description: v.target.value };
                  void persist({
                    ...latest.current,
                    execution: { ...latest.current.execution, occurrences },
                  });
                }}
              />
            </label>
          ))}
          <h3 className="font-bold">Pendências ({pending.length})</h3>
          {pending.map((p) => (
            <label key={`${p.request}-${p.endpoint}`} className="block text-sm">
              {requestLabel(p.request)}
              <input
                className={field}
                placeholder="Motivo de não obtenção"
                disabled={frozen}
                value={
                  e.missing_evidence.find(
                    (v) => v.request === p.request && v.endpoint === p.endpoint,
                  )?.reason ?? ""
                }
                onChange={(v) => {
                  const missing = latest.current.execution.missing_evidence.filter(
                    (x) => x.request !== p.request || x.endpoint !== p.endpoint,
                  );
                  missing.push({ ...p, reason: v.target.value });
                  void persist({
                    ...latest.current,
                    execution: { ...latest.current.execution, missing_evidence: missing },
                  });
                }}
              />
            </label>
          ))}
          {!frozen && (
            <Button
              variant="field"
              size="xl"
              className="w-full"
              disabled={busy || recording || !!saveError}
              onClick={() =>
                void run(async () => {
                  const saved = await persist({
                    ...latest.current,
                    sensors: structuredClone(session?.data ?? null),
                  });
                  if (!saved) throw Error("Não foi possível salvar; tente novamente antes de finalizar.");
                  await persistence.current?.requireSaved();
                  await finalize(e.id);
                })
              }
            >
              <Check />
              Finalizar esta execução
            </Button>
          )}
          {work.state === "finalized" && !ready && (
            <Button
              variant="field"
              size="xl"
              className="w-full"
              disabled={busy}
              onClick={() => {
                abort.current = new AbortController();
                void run(async () => {
                  const p = await prepare(e.id, abort.current?.signal);
                  setReady(p);
                  setFile(readyFile(p));
                });
              }}
            >
              <Download />
              Preparar ZIP desta execução
            </Button>
          )}
          {ready && (
            <>
              <p className="break-all text-sm font-semibold">
                {ready.filename} · {(ready.blob.size / 1e6).toFixed(1)} MB
              </p>
              <p className="text-xs break-all text-muted-foreground">SHA-256 {ready.hash}</p>
              <Button
                variant="field"
                size="xl"
                className="w-full"
                onClick={() => {
                  downloadBlob(ready.blob, ready.filename);
                  void transport(e.id, "download_requested");
                }}
              >
                <Download />
                Salvar / Baixar ZIP
              </Button>
              <Button
                variant="outline"
                size="xl"
                className="w-full"
                disabled={!file}
                onClick={() => void share()}
              >
                <Share2 />
                Enviar resultado
              </Button>
              <p className="text-sm">
                Escolha WhatsApp ou app compatível e envie como documento. O sistema não comprova
                entrega.
              </p>
            </>
          )}
          <label className="block">
            E-mail de devolução
            <input
              className={field}
              type="email"
              value={email}
              onChange={(v) => setEmail(v.target.value)}
            />
          </label>
          <Button
            variant="outline"
            size="tap"
            onClick={() => void run(() => navigator.clipboard.writeText(email))}
          >
            <Copy />
            Copiar e-mail
          </Button>
          <label className="block">
            Link HTTPS já obtido (opcional)
            <input className={field} value={link} onChange={(v) => setLink(v.target.value)} />
          </label>
          <Button
            variant="outline"
            size="tap"
            onClick={() => {
              try {
                window.location.href = mailto(
                  email,
                  String(segment.number),
                  e.id,
                  `Cobertura ${e.coverage}; ${pending.length} pendências.`,
                  link,
                );
              } catch (err) {
                setMessage(err instanceof Error ? err.message : String(err));
              }
            }}
          >
            <Mail />
            Preparar e-mail
          </Button>
          <p className="text-sm text-muted-foreground">
            O e-mail abre sem anexo: anexe o ZIP salvo ou um link acessível. Gmail pessoal: 25 MB;
            retornos de 80–100 MB normalmente exigem link ou WhatsApp como documento (até 2 GB,
            sujeito ao aparelho/destino). Nenhum upload automático.
          </p>
          <label className="flex items-start gap-2 text-sm">
            <input
              type="checkbox"
              onChange={(v) => {
                if (v.target.checked) void transport(e.id, "agent_declared_sent");
              }}
            />
            Declaro que concluí o envio no meu aplicativo (não comprova recebimento).
          </label>
        </div>
      )}
      {busy && (
        <Button variant="outline" size="tap" onClick={() => abort.current?.abort()}>
          Cancelar preparação / anexo
        </Button>
      )}
      {work.stage < 5 && (
        <Button
          variant="field"
          size="tap"
          className="w-full"
          disabled={busy || recording}
          onClick={() =>
            frozen
              ? setWork({ ...work, stage: work.stage + 1 })
              : void persist({ ...latest.current, stage: latest.current.stage + 1 })
          }
        >
          Próxima etapa
          <ChevronRight />
        </Button>
      )}
    </section>
  );
}
function LegacyVector({ snapshot, segmentId }: { snapshot: Snapshot; segmentId: string }) {
  const [assets, setAssets] = useState<import("@/lib/db").MapAssets | null>(null);
  const [Map, setMap] = useState<typeof import("../LazyMap").LazyMap | null>(null);
  useEffect(() => {
    void import("../LazyMap").then((v) => setMap(() => v.LazyMap));
    void get<{ files: Record<string, Uint8Array> }>("packages", snapshot.manifest.package_id).then(
      (p) => {
        if (p?.files["map.geojson"])
          setAssets({
            project_id: snapshot.manifest.project_id,
            package_id: snapshot.manifest.package_id,
            geojson: JSON.parse(new TextDecoder().decode(p.files["map.geojson"])),
            background: null,
            backgroundBlob: null,
          });
      },
    );
  }, [snapshot]);
  const mission = {
    id: snapshot.mission.id,
    revision: 1 as const,
    campaign_id: snapshot.mission.campaign || snapshot.mission.id,
    campaign_name: snapshot.mission.campaign,
    operator: snapshot.mission.operator,
    title: snapshot.mission.title,
    mode: "validate" as const,
    instructions: snapshot.mission.instructions,
    photo_targets: [],
    segments: snapshot.mission.segments.map((s) => ({
      ...s,
      rev: typeof s.rev === "number" ? s.rev : 0,
      number: String(s.number),
    })),
  };
  return (
    <div className="h-80">
      {Map && <Map assets={assets} mission={mission} highlightSegmentId={segmentId} />}
    </div>
  );
}

