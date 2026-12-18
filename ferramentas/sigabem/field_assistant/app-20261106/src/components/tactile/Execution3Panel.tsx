import { useEffect, useRef, useState } from "react";
import { useBlocker } from "@tanstack/react-router";
import { Camera, CameraOff, Download, RotateCcw, Flag, Share2 } from "lucide-react";
import { Button } from "../ui/button";
import { PreparedTraversal } from "./PreparedTraversal";
import { LocationMap } from "./LocationMap";
import { ConditionsStep } from "./ConditionsStep";
import { CameraStep } from "./CameraStep";
import { AppVersion } from "../AppVersion";
import * as db from "@/lib/tactile/db";
import { Capture, attach } from "@/lib/tactile/capture";
import { SensorSession, type Sensors } from "@/lib/tactile/sensors";
import { readDevice, saveDevice, sensorPolicy, DEFAULT_DEVICE } from "@/lib/tactile/device";
import { DeviceSetup } from "./DeviceSetup";
import { TraversalController } from "@/lib/tactile/traversal-controller";
import { createTraversal, readTraversal } from "@/lib/tactile/traversal-store";
import { plan3 } from "@/lib/tactile/serialization3";
import { validateMission3 } from "@/lib/tactile/contract3";
import { endpoints, type Execution } from "@/lib/tactile/contract";
import { prepare, readyFile } from "@/lib/tactile/export";
import { downloadBlob } from "@/lib/exportResults";
import { screens, screenKey, type LocalScreen, type SegmentEvidence } from "@/lib/tactile/traversal-model";
import { IntegrityPanel } from "./IntegrityPanel";
import { diagnoseExecution, exportableBytes, preservationBlob, recoverPhoto, type MediaDiagnostic } from "@/lib/tactile/integrity";
import { diagnosticBuildMeta } from "@/lib/build-info";
import { sensorStatus, conditionLabel } from "@/lib/tactile/presentation3";
import { evidencePatch } from "@/lib/tactile/evidence-patch3";
import type { PhotoResult } from "@/lib/tactile/occurrence-photo";
export function Execution3Panel({ snapshot, initial, onBack, onChange }: { snapshot: db.Snapshot; initial: db.Work; onBack: () => void; onChange: () => Promise<void> }) {
  const [controller, setController] = useState<TraversalController>();
  const [preparedFile, setPreparedFile] = useState<File>();
  const [diagnostics, setDiagnostics] = useState<MediaDiagnostic[]>();
  const [sending, setSending] = useState(false);
  const [message, setMessage] = useState("");
  const [media, setMedia] = useState<db.MediaItem[]>([]);
  const [urls, setUrls] = useState<Record<string, string>>({});
  const [previewActive, setPreviewActive] = useState(false);
  const [purpose, setPurpose] = useState<"context" | "alert">("context");
  const [preferences, setPreferences] = useState(DEFAULT_DEVICE);
  const [setup, setSetup] = useState(false);
  const [, refresh] = useState(0);
  const camera = useRef<HTMLVideoElement>(null), capture = useRef<Capture | null>(null), sensors = useRef<SensorSession | null>(null);
  const frozen = initial.state !== "draft";
  const mission = validateMission3(snapshot.mission);
  const dimension = useRef<{ commit: () => boolean }>(null);
  useBlocker({ shouldBlockFn: () => capture.current?.recorder?.state === "recording" || !!controller?.busy || !!controller?.saveFailed, enableBeforeUnload: () => capture.current?.recorder?.state === "recording" || !!controller?.saveFailed });
  async function loadMedia() { setMedia((await db.all<db.MediaItem>("media")).filter(row => row.execution_id === initial.id)); }
  useEffect(() => {
    let cancelled = false;
    let timer: ReturnType<typeof setInterval> | undefined;
    void (async () => {
      const existing = await readTraversal(initial.id);
      let draft = existing;
      if (!draft) {
        try { draft = await createTraversal(initial.id, plan3(snapshot.mission)); }
        catch (error) { draft = await readTraversal(initial.id); if (!draft) throw error; }
      }
      if (cancelled) return;
      const p = await readDevice(); setPreferences(p);
      const session = new SensorSession(initial.id, draft.sensors ?? initial.sensors as Sensors | undefined, () => refresh(n => n + 1), sensorPolicy(snapshot.mission, p));
      sensors.current = session;
      let flow: TraversalController;
      const instance = new Capture(initial.id, session, text => { setMessage(text); void loadMedia(); if (flow && !flow.busy && flow.draft.takes.at(-1)?.state === "recording" && instance.recorder?.state !== "recording") void flow.interrupted().catch(error => setMessage(String(error))); });
      capture.current = instance;
      flow = new TraversalController(draft, instance);
      if (!frozen) await flow.resume();
      if (cancelled) { instance.dispose(); session.dispose(); return; }
      setController(flow); await loadMedia();
      const prepared = await db.get<db.Prepared>("exports", initial.id); if (prepared) setPreparedFile(readyFile(prepared));
      if (!frozen) {
        if (p.gps || p.altitude || p.pace) void session.requestGPS();
        if (p.compass || p.orientation) void session.requestOrientation();
        timer = setInterval(() => { if (!flow.busy && !flow.saveFailed && flow.draft.state === "draft") void flow.saveSensors(session.data).catch(error => setMessage(String(error))); refresh(n => n + 1); }, 1000);
      }
    })().catch(error => setMessage(String(error)));
    return () => { cancelled = true; if (timer) clearInterval(timer); capture.current?.dispose(); sensors.current?.dispose(); };
  }, [initial.id]);
  const screen = controller?.draft.screen;
  useEffect(() => controller?.subscribe(() => refresh(n => n + 1)), [controller]);
  useEffect(() => {
    if (!screen || frozen || setup) return;
    if (screen.kind === "start" || screen.kind === "end" || screen.kind === "film") {
      if (camera.current) void capture.current?.preview(camera.current).then(() => setPreviewActive(true)).catch(error => setMessage(`Câmera: ${String(error)}. Toque em Reabrir câmera.`));
    } else { capture.current?.closePreview(); setPreviewActive(false); }
  }, [screen?.kind, screen && "segment" in screen ? screen.segment : -1, frozen, setup]);
  useEffect(() => {
    const created: string[] = []; let cancelled = false;
    void (async () => { const next: Record<string, string> = {}; for (const row of media) if (row.state === "saved") { const verified = await exportableBytes(row.id, row.record.kind === "video" ? "Vídeo" : "Foto"); if (cancelled) return; if (!verified.blob) continue; const url = URL.createObjectURL(verified.blob); next[row.id] = url; created.push(url); } if (!cancelled) setUrls(next); })().catch(error => { if (!cancelled) setMessage(String(error)); });
    return () => { cancelled = true; created.forEach(URL.revokeObjectURL); };
  }, [media]);
  async function action(work: () => Promise<void>) { try { await work(); await loadMedia(); } catch (error) { setMessage(error instanceof Error ? error.message : String(error)); } }
  async function send() {
    setSending(true);
    try { if (!frozen) await db.finalize(initial.id);
      const zip = await prepare(initial.id); setPreparedFile(readyFile(zip)); downloadBlob(zip.blob, zip.filename); await onChange();
    } catch(error) { setDiagnostics(await diagnoseExecution(initial.id)); throw error; } finally { setSending(false); }
  }
  async function share() {
    const file=preparedFile;if(!file)return;
    try { if(!navigator.share || !navigator.canShare?.({files:[file]})) {setMessage("Compartilhamento indisponível; baixe o ZIP local.");return;}
      await navigator.share({files:[file],title:"Vistoria de caminho tátil"});await db.transport(initial.id,"share_handoff");setMessage("Arquivo encaminhado ao sistema; recebimento não comprovado.");
    } catch(error) {setMessage(error instanceof DOMException && error.name==="AbortError" ? "Compartilhamento cancelado; tudo preservado." : "Compartilhamento interrompido; baixe o ZIP local.");}
  }
  if (!controller) return <div><p role="status">{message || "Abrindo vistoria…"}</p><Button onClick={onBack}>Voltar às missões</Button></div>;
  function renderEvidence(step: LocalScreen, value: SegmentEvidence) {
    if (!controller) return null;
    if (!("segment" in step)) return null;
    const segment = mission.segments[step.segment]; if (!segment) return null;
    const activeController = controller;
    const patch = (next: Partial<SegmentEvidence>) => activeController.patchEvidence(segment.id, evidencePatch(value, next));
    const ep = endpoints(snapshot.mission, segment), end = step.kind === "end", point = end ? ep.end : ep.start;
    const direction = mission.traversal[step.segment]?.direction ?? "A-B";
    const e: Execution = { ...initial.execution, segment_id: segment.id, segment_rev: segment.rev, direction, answers: { ...value.answers, ...(value.startBlock ? { start_alert: value.startBlock === "alert" ? "present" : "absent" } : {}), ...(value.endBlock ? { end_alert: value.endBlock === "alert" ? "present" : "absent" } : {}) }, occurrences: value.occurrences ?? [], note: value.note ?? "", media: media.map(row => row.record) };
    async function photo(file: Blob, photoPurpose: "context" | "alert" | "occurrence", isCurrent = () => true): Promise<PhotoResult> {
      const id = await attach(initial.id, file, { endpoint: photoPurpose === "occurrence" ? null : point, purpose: photoPurpose, origin: "file", stageDirection: direction });
      if (!isCurrent()) return "discarded";
      if (photoPurpose !== "occurrence") await patch({ [end ? photoPurpose === "alert" ? "endAlert" : "endContext" : photoPurpose === "alert" ? "startAlert" : "startContext"]: id });
      await loadMedia(); return "selected";
    }
    if (step.kind === "conditions") return <ConditionsStep ref={dimension} key={segment.id} mission={snapshot.mission} execution={e} disabled={frozen} onChange={next => void action(() => patch({ answers: next.answers, occurrences: next.occurrences, note: next.note }))} photos={media.filter(row => row.record.kind !== "video").map(row => row.record)} urls={urls} draftDimension={value.dimensionText} onDimensionText={text => void action(() => patch({ dimensionText: text }))} onPhoto={async (index, file, current) => {
      const id = await attach(initial.id, file, { endpoint: null, purpose: "occurrence", origin: "file", stageDirection: direction });
      if (!current()) return "discarded";
      await db.confirmMedia(id);
      if (!current()) return "discarded";
      await activeController.patchEvidence(segment.id, latest => current() ? { ...latest, occurrences: (latest.occurrences ?? []).map((o, i) => i === index ? { ...o, photo_ids: [id] } : o), photoIds: [...new Set([...(latest.photoIds ?? []), id])] } : latest);
      await loadMedia(); return "selected";
    }} />;
    const selectedId = end ? purpose === "alert" ? value.endAlert : value.endContext : purpose === "alert" ? value.startAlert : value.startContext;
    const selected = media.find(row => row.id === selectedId);
    return <CameraStep stage={end ? 3 : 1} point={point} description={end ? ep.endDescription : ep.startDescription} mission={snapshot.mission} execution={e} camera={camera} recording={false} elapsed={0} disabled={frozen || controller?.busy === true} preview={() => void action(async () => { if (camera.current) await capture.current?.preview(camera.current); setPreviewActive(true); })} closePreview={() => { capture.current?.closePreview(); setPreviewActive(false); }} previewActive={previewActive} readOnly={frozen} purpose={purpose} setPurpose={setPurpose} blockChoice={end ? value.endBlock : value.startBlock} chooseBlock={choice => void action(() => patch({ [end ? "endBlock" : "startBlock"]: choice }))} takePhoto={() => void action(async () => { const id = await capture.current?.photo(point, purpose, direction); if (id) { await patch({ [end ? purpose === "alert" ? "endAlert" : "endContext" : purpose === "alert" ? "startAlert" : "startContext"]: id }); } })} attachFile={file => void action(async () => { await photo(file, purpose); })} mark={() => {}} session={sensors.current} selectedPhoto={selected} selectedPhotoUrl={selected ? urls[selected.id] : undefined} requirePhotoPreview rolePhotos={{ context: media.find(row => row.id === (end ? value.endContext : value.startContext)), alert: media.find(row => row.id === (end ? value.endAlert : value.startAlert)) }} acceptPhoto={() => void action(async () => { if (selected) await db.confirmMedia(selected.id); })} retakePhoto={() => void action(() => patch({ [end ? purpose === "alert" ? "endAlert" : "endContext" : purpose === "alert" ? "startAlert" : "startContext"]: undefined }))} simultaneous={false} photoPending={false} startRecording={() => {}} retryVideo={() => {}} hasVideo={true} />;
  }
  
  if (setup && !frozen) return <DeviceSetup preferences={preferences} capture={capture.current} session={sensors.current} onCancel={() => setSetup(false)} onSave={async p => { await saveDevice(p); setPreferences(p); setSetup(false); sensors.current?.setPolicy(sensorPolicy(snapshot.mission, p)); if (p.gps || p.altitude || p.pace) void sensors.current?.requestGPS(); if (p.compass || p.orientation) void sensors.current?.requestOrientation(); }} />;
  return <>
    <div className="flex flex-wrap justify-between gap-2 p-4"><Button variant="ghost" onClick={() => { if (capture.current?.recorder?.state !== "recording" && !controller.busy) onBack(); }}>Voltar às missões</Button><Button variant="outline" disabled={frozen || capture.current?.recorder?.state === "recording"} onClick={() => setSetup(true)}>Configurar aparelho</Button><AppVersion /></div>
    {message && !message.startsWith("Vídeo guardado;") && <p role="alert" className="p-4">{message}</p>}
    {frozen ? <div className="p-4 space-y-4"><h1 className="text-2xl font-bold">Revisar vistoria</h1><p>Somente leitura — vistoria finalizada</p>{initial.execution.segment_results?.map(result => <div key={result.segment_id}><h2>Segmento {mission.segments[result.step_index]?.number} · {result.direction}</h2><LocationMap snapshot={{ ...snapshot, mission: { ...snapshot.mission, locator: mission.locators[result.step_index] } }} segmentId={result.segment_id} gps={null} gpsEnabled={false} onGPS={() => {}} /><>{result.video_intervals.map(interval => <div key={interval.media_id}><p>Trecho do vídeo: {interval.start_ms / 1000}–{interval.end_ms / 1000} s</p><video src={urls[interval.media_id]} controls playsInline aria-label={`Vídeo aceito do segmento ${mission.segments[result.step_index]?.number}`} className="w-full aspect-video" onLoadedMetadata={event => { event.currentTarget.currentTime = interval.start_ms / 1000; }} /></div>)}</><p>{result.coverage === "full" ? "Percurso completo" : "Registro anterior"}</p>{result.photo_ids.map(id => <img key={id} src={urls[id]} alt="Foto aceita da etapa" className="max-h-64" />)}{Object.entries(result.answers).map(([key, v]) => <p key={key}>{conditionLabel(key, v)}</p>)}</div>)}<Button size="xl" onClick={() => void action(send)}><Download />Baixar ZIP local</Button></div> : <PreparedTraversal controller={controller} filmTools={<div className="flex justify-end"><Button variant="outline" size="tap" title="Marcar ocorrência" aria-label="Marcar ocorrência" disabled={capture.current?.recorder?.state !== "recording" || controller.busy || controller.saveFailed || controller.pendingPassage} onClick={() => void action(() => controller.markOccurrence())}><Flag /></Button></div>} camera={<div className="space-y-2"><video ref={camera} muted playsInline className="w-full aspect-video bg-nav" aria-label="Prévia da câmera traseira" /><Button variant="outline" onClick={() => void action(async () => { if (previewActive) { capture.current?.closePreview(); setPreviewActive(false); } else if (camera.current) { await capture.current?.preview(camera.current); setPreviewActive(true); } })}>{previewActive ? <CameraOff /> : <Camera />}{previewActive ? "Fechar câmera" : "Reabrir câmera"}</Button><p>GPS: {sensorStatus(sensors.current?.data.availability.gps.status)} · Bússola: {sensorStatus(sensors.current?.data.availability.compass.status)}</p><Button variant="outline" onClick={() => void sensors.current?.requestOrientation()}>Permitir orientação</Button></div>} renderMap={segment => { const index = mission.segments.findIndex(s => s.id === segment.id); return <LocationMap snapshot={{ ...snapshot, mission: { ...snapshot.mission, locator: mission.locators[index] } }} segmentId={segment.id} gps={sensors.current?.gpsLast ?? null} gpsEnabled={preferences.gps} onGPS={() => void sensors.current?.requestGPS()} />; }} renderEvidence={renderEvidence} beforeNavigate={async target => { const screen = controller.draft.screen; if (screen.kind === "conditions") { const flow = screens(controller.draft.plan); const forward = flow.findIndex(s => screenKey(s) === screenKey(target)) > flow.findIndex(s => screenKey(s) === screenKey(screen)); const valid = dimension.current?.commit() ?? true; if (forward && !valid) throw Error("Corrija a dimensão antes de continuar."); await controller.flush(); } }} beforeReady={async () => { await controller.saveSensors(sensors.current?.data ?? new SensorSession(initial.id).data); }} startTake={async () => { if (camera.current) await capture.current?.preview(camera.current); await capture.current?.start(); }} confirmVideo={async id => { await db.confirmMedia(id); await loadMedia(); }} renderVideo={id => <video src={urls[id]} controls playsInline aria-label="Vídeo do percurso" className="w-full aspect-video" />} onReady={() => void action(send)} />}
    {preparedFile && <Button size="xl" className="m-4" disabled={sending} onClick={() => void share()}><Share2 />Compartilhar ZIP preparado</Button>}
    <Button variant="outline" className="m-4" disabled={sending || controller.busy} onClick={() => void action(async () => setDiagnostics(await diagnoseExecution(initial.id)))}>Diagnosticar originais locais</Button>
    {diagnostics && <div className="p-4"><IntegrityPanel items={diagnostics} busy={sending} onDownload={id => void action(async () => { const recovered=await recoverPhoto(id);const blob=recovered.blob ?? await preservationBlob(id);const item=media.find(row=>row.id===id);downloadBlob(blob,`preservacao-${id}.${item?.record.file.split(".").at(-1) ?? "bin"}`); })} onReport={() => downloadBlob(new Blob([JSON.stringify({execution_id:initial.id,...diagnosticBuildMeta(initial.created_build),media:diagnostics},null,2)],{type:"application/json"}),`diagnostico-${initial.id}.json`)} onReplacement={() => void action(async () => { const segment=mission.segments[0];if(segment) {await db.start(snapshot,segment.id,initial.id);await onChange();onBack();} })} /></div>}
    {!frozen && controller.draft.state === "ready" && <Button size="xl" className="m-4" onClick={() => void action(send)}><RotateCcw />Preparar ZIP novamente</Button>}
  </>;
}
