import { sha256 } from "@noble/hashes/sha2.js";
import { bytesToHex } from "@noble/hashes/utils.js";
import * as db from "./db";
import { type Media, LIMITS } from "./contract";
import type { SensorSession } from "./sensors";
export const preferredCodecs = [
  "video/webm;codecs=vp9",
  "video/webm;codecs=vp8",
  "video/mp4",
  "video/webm",
];
/** Storage port only: walking owns its records separately, without tactile Work/snapshots. */
export type CaptureStorage = Pick<typeof db, "createMedia" | "appendChunk" | "finishMedia" | "interruptMedia">;
export function recorderMime() {
  return typeof MediaRecorder === "undefined"
    ? ""
    : (preferredCodecs.find((v) => MediaRecorder.isTypeSupported(v)) ?? "");
}
type Take = {
  id: string;
  started: number;
  ended?: number;
  seq: number;
  writes: Promise<void>;
  failure: unknown;
  done: Promise<void>;
  resolve: () => void;
  reject: (error: unknown) => void;
};
export class Capture {
  stream: MediaStream | null = null;
  recorder: MediaRecorder | null = null;
  mediaId: string | null = null;
  started = 0;
  private take: Take | null = null;
  private cleanup: (() => void)[] = [];
  private starting = false;
  private stopping: Promise<void> | null = null;
  private wake: { release: () => Promise<void> } | null = null;
  private photoBusy = false;
  private disposed = false;
  private previewRevision = 0;
  private previewRequest: Promise<void> | null = null;
  get simultaneousPhoto() {
    return !!this.stream?.getVideoTracks()[0] && typeof window !== "undefined" && "ImageCapture" in window;
  }
  /** Read synchronously before awaiting local transitions; never reconstruct after reload. */
  observe() {
    const take = this.take;
    if (!take || take.ended !== undefined || this.recorder?.state !== "recording") return null;
    return { media_id: take.id, media_t_ms: Math.max(0, performance.now() - take.started), observed_at: new Date().toISOString() };
  }
  origin() {
    const take = this.take;
    if (!take || this.recorder?.state !== "recording") return null;
    return { media_id: take.id, media_t_ms: 0, observed_at: new Date(Date.now() - (performance.now() - take.started)).toISOString() };
  }
  constructor(
    private executionId: string,
    private sensors: SensorSession,
    private report: (message: string) => void,
    private storage: CaptureStorage = db,
  ) {}
  async preview(video: HTMLVideoElement): Promise<void> {
    if (this.disposed) return;
    // Serialize permission requests, including a cancelled request still pending in Safari.
    if (this.previewRequest) {
      const revision = this.previewRevision;
      await this.previewRequest;
      if (this.disposed || revision !== this.previewRevision) return;
      return this.preview(video);
    }
    const request = this.openPreview(video);
    this.previewRequest = request;
    try { await request; }
    finally { if (this.previewRequest === request) this.previewRequest = null; }
  }
  private async openPreview(video: HTMLVideoElement) {
    if (this.stream?.active) {
      video.srcObject = this.stream;
      await video.play();
      return;
    }
    if (!isSecureContext || !navigator.mediaDevices?.getUserMedia)
      throw Error("Câmera web indisponível; anexe vídeo original");
    const revision = this.previewRevision;
    let stream: MediaStream;
    try { stream = await navigator.mediaDevices.getUserMedia({
      audio: false,
      video: {
        facingMode: { ideal: "environment" },
        width: { ideal: 1920 },
        height: { ideal: 1080 },
        frameRate: { ideal: 30 },
      },
    }); } catch (error) {
      if (this.disposed || revision !== this.previewRevision) return;
      throw error;
    }
    if (this.disposed || revision !== this.previewRevision) {
      stream.getTracks().forEach(t=>t.stop());
      return;
    }
    this.stream = stream;
    video.srcObject = this.stream;
    try { await video.play(); }
    catch (error) {
      if (this.disposed || revision !== this.previewRevision) return;
      this.closePreview();
      video.srcObject = null;
      throw error;
    }
    if (this.disposed || revision !== this.previewRevision || this.stream !== stream) return;
    for (const track of this.stream.getTracks())
      for (const name of ["ended", "mute", "unmute"]) {
        const fn = () => {
          this.sensors.gap(`track_${name}`);
          if (name === "ended") this.report("Câmera interrompida externamente; confira o clipe preservado antes de repetir.");
          if (name === "ended" && this.recorder?.state === "recording") {
            if (this.take) this.take.failure = Error("Pista de câmera encerrada externamente");
            this.freezeStop();
            this.recorder.stop();
          }
        };
        track.addEventListener(name, fn);
        this.cleanup.push(() => track.removeEventListener(name, fn));
      }
  }
  async start() {
    if (this.starting || this.take || this.stopping || this.recorder?.state === "recording") throw Error("Gravação já iniciada ou ainda sendo guardada");
    this.starting = true;
    try {
      if (!this.stream || typeof MediaRecorder === "undefined")
        throw Error("Gravação web indisponível; use vídeo original");
      const codec = recorderMime(),
        id = crypto.randomUUID();
      this.mediaId = id;
      const settings = this.stream.getVideoTracks()[0]?.getSettings();
      const record: Media = {
        id,
        kind: "video",
        file: `media/${id}.${codec.includes("mp4") ? "mp4" : "webm"}`,
        endpoint: null,
        purpose: "video",
        origin: "app",
        legibility: "unconfirmed",
        media_sync: "monotonic",
        captured_at: new Date().toISOString(),
        ...(settings?.width ? { width: settings.width } : {}),
        ...(settings?.height ? { height: settings.height } : {}),
        ...(settings?.frameRate ? { fps: settings.frameRate } : {}),
        codec: codec || "browser_default",
      };
      await this.storage.createMedia(this.executionId, record);
      try { this.recorder = new MediaRecorder(this.stream, codec ? { mimeType: codec } : undefined); }
      catch (error) { await this.storage.interruptMedia(id); throw error; }
      this.started = performance.now();
      let resolve: () => void = () => {};
      let reject: (error: unknown) => void = () => {};
      const done = new Promise<void>((yes, no) => { resolve = yes; reject = no; });
      void done.catch(() => {}); // External stops report failures without an awaiting caller.
      const take: Take = { id, started: this.started, seq: 0, writes: Promise.resolve(), failure: null, done, resolve, reject };
      this.take = take;
      this.recorder.ondataavailable = (e) => {
        if (!e.data.size) return;
        const seq = take.seq++;
        take.writes = take.writes
          .then(() => this.storage.appendChunk(id, seq, e.data))
          .catch((error) => {
            take.failure = error;
            this.sensors.event(
              "storage_error",
              error instanceof Error ? error.message : String(error),
            );
            this.report("Sem espaço ou erro ao guardar vídeo; chunks anteriores preservados");
            if (this.take === take && this.recorder?.state === "recording") { this.freezeStop(); this.recorder.stop(); }
          });
      };
      const visibility = () => {
        this.sensors.gap(`visibility_${document.visibilityState}`);
        if (document.hidden) this.report("App oculto; filmagem em segundo plano não é garantida");
      };
      document.addEventListener("visibilitychange", visibility);
      this.cleanup.push(() => document.removeEventListener("visibilitychange", visibility));
      this.recorder.onerror = (e) => {
        take.failure = e;
        this.sensors.gap("recorder_error");
        this.report("Gravação interrompida; recupere os chunks guardados");
      };
      this.recorder.onstop = () => {
        this.freezeStop();
        void this.persistStopped(take).then(take.resolve, take.reject);
      };
      try { this.recorder.start(1000); }
      catch (error) { this.take = null; take.resolve(); await this.storage.interruptMedia(id); throw error; }
      this.sensors.begin(id, take.started);
      this.sensors.event("media_start", "Áudio desligado");
      const nav = navigator as Navigator & {
        wakeLock?: { request: (type: "screen") => Promise<{ release: () => Promise<void> }> };
      };
      void nav.wakeLock
        ?.request("screen")
        .then((lock) => {
          this.wake = lock;
        })
        .catch(() => {});
    } finally {
      this.starting = false;
    }
  }
  private freezeStop() {
    const take = this.take;
    if (!take || take.ended !== undefined) return;
    take.ended = performance.now();
    this.sensors.end(take.ended);
  }
  private async persistStopped(take: Take) {
    const { id, ended } = take;
    if (ended === undefined) throw Error("Instante de parada ausente");
    const duration_s = Math.max(0, (ended - take.started) / 1000);
    await take.writes;
    void this.wake?.release().catch(() => {});
    this.wake = null;
    try {
      if (take.failure) {
        await this.storage.interruptMedia(id);
        throw Error(
          "Gravação interrompida; chunks preservados. Recupere ou exclua com motivo antes de continuar.",
        );
      }
      await this.storage.finishMedia(id, { duration_s });
      this.report("Vídeo guardado; reproduza e aceite o clipe para continuar.");
    } catch (e) {
      await this.storage.interruptMedia(id);
      this.report(e instanceof Error ? e.message : String(e));
      throw e;
    } finally {
      if (this.take === take) this.take = null;
    }
  }
  async stop(observed?: number) {
    if (this.stopping) return this.stopping;
    if (this.recorder?.state === "recording") {
      this.sensors.event("stop_requested");
      const recorder = this.recorder, take = this.take;
      if (!take) throw Error("Identidade da gravação ausente");
      if (observed !== undefined && this.take && this.take.ended === undefined) {
        this.take.ended = this.take.started + Math.max(0, Math.floor(observed));
        this.sensors.end(this.take.ended);
      } else this.freezeStop();
      this.stopping = take.done;
      recorder.stop();
      try {
        await this.stopping;
      } finally {
        this.stopping = null;
      }
    } else if (this.take) return this.take.done;
    else throw Error("Nenhuma gravação ativa");
  }
  closePreview() {
    if (this.recorder?.state === "recording") return;
    this.previewRevision++;
    this.stream?.getTracks().forEach((t) => t.stop());
    this.stream = null;
    this.cleanup.forEach((v) => v());
    this.cleanup = [];
  }
  async photo(endpoint: "A" | "B" | null, purpose: "context" | "alert" | "occurrence", stageDirection?: "A-B" | "B-A") {
    if (!this.stream || this.disposed) throw Error("Abra a câmera");
    if (this.photoBusy) throw Error("Uma foto está em captura");
    const track = this.stream.getVideoTracks()[0];
    const ctor = (
      window as unknown as {
        ImageCapture?: new (t: MediaStreamTrack) => { takePhoto: () => Promise<Blob> };
      }
    ).ImageCapture;
    if (!ctor || !track)
      throw Error("Foto simultânea indisponível; marque ocorrência e fotografe após parar");
    this.photoBusy = true;
    const captured_at = new Date().toISOString();
    let timer: ReturnType<typeof setTimeout> | undefined;
    try {
      const blob = await Promise.race([
        new ctor(track).takePhoto(),
        new Promise<never>((_, reject) => { timer = setTimeout(() => reject(Error("Foto não respondeu; marque ou anexe uma foto depois.")), 12000); }),
      ]);
      if (this.disposed) throw Error("Captura encerrada; foto não anexada");
      return await attach(this.executionId, blob, { endpoint, purpose, origin: "app", captured_at, ...(stageDirection ? { stageDirection } : {}) }, undefined, this.storage === db ? undefined : { ...this.storage, editable: () => Promise.resolve(true), direction: () => Promise.resolve("A-B") });
    } finally {
      clearTimeout(timer);
      this.photoBusy = false;
    }
  }
  dispose() {
    this.disposed = true;
    this.previewRevision++;
    if (this.recorder?.state === "recording") {
      this.sensors.gap("capture_unmount");
      this.freezeStop();
      this.recorder.stop();
    }
    this.stream?.getTracks().forEach((t) => t.stop());
    this.cleanup.forEach((v) => v());
  }
}
export async function inspectMedia(blob: Blob, kind: "video" | "photo") {
  if (kind === "photo") {
    if (blob.size > LIMITS.photo) throw Error("Foto excede 32 MiB");
    const bytes = new Uint8Array(await blob.slice(0, 16).arrayBuffer());
    const jpg = bytes[0] === 255 && bytes[1] === 216,
      png = bytes[0] === 137 && bytes[1] === 80,
      webp =
        new TextDecoder().decode(bytes.subarray(0, 4)) === "RIFF" &&
        new TextDecoder().decode(bytes.subarray(8, 12)) === "WEBP";
    if (!jpg && !png && !webp) throw Error("Foto deve ser JPEG, PNG ou WebP original");
    const bitmap = await createImageBitmap(blob);
    const { width, height } = bitmap;
    bitmap.close();
    if (width * height > LIMITS.pixels) throw Error("Foto excede 36 MP");
    return { width, height, extension: jpg ? "jpg" : png ? "png" : "webp" };
  }
  const bytes = new Uint8Array(await blob.slice(0, 16).arrayBuffer()),
    text = new TextDecoder().decode(bytes);
  const webm = bytes[0] === 0x1a && bytes[1] === 0x45 && bytes[2] === 0xdf && bytes[3] === 0xa3,
    mp4 = text.slice(4, 8) === "ftyp" || text.slice(4, 8) === "moov" || text.slice(4, 8) === "mdat",
    avi = text.startsWith("RIFF") && text.slice(8, 11) === "AVI";
  if (!webm && !mp4 && !avi) throw Error("Assinatura do vídeo não reconhecida");
  return {
    extension: webm
      ? "webm"
      : avi
        ? "avi"
        : blob instanceof File && /\.mov$/i.test(blob.name)
          ? "mov"
          : "mp4",
  };
}
export async function attach(
  executionId: string,
  blob: Blob,
  options: {
    endpoint: "A" | "B" | null;
    purpose: "context" | "alert" | "occurrence" | "video";
    origin: Media["origin"];
    captured_at?: string;
    stageDirection?: "A-B" | "B-A";
  },
  signal?: AbortSignal,
  storage: CaptureStorage & { editable: (id:string) => Promise<boolean>; direction: (id:string) => Promise<"A-B" | "B-A"> } = {
    ...db,
    editable: async id => (await db.get<db.Work>("executions", id))?.state === "draft",
    direction: async id => (await db.get<db.Work>("executions", id))?.execution.direction ?? "A-B",
  },
) {
  if (blob.size > LIMITS.zip) throw Error("Arquivo excede 200 MiB; não será recomprimido");
  const isVideo = options.purpose === "video";
  const metadata = await inspectMedia(blob, isVideo ? "video" : "photo");
  if (!await storage.editable(executionId)) throw Error("Execução congelada ou ausente");
  const startEndpoint = (options.stageDirection ?? await storage.direction(executionId)) === "B-A" ? "B" : "A";
  const id = crypto.randomUUID();
  const record: Media = {
    id,
    kind: isVideo
      ? "video"
      : options.purpose === "context"
        ? options.endpoint === startEndpoint
          ? "start_photo"
          : "end_photo"
        : options.purpose === "alert"
          ? options.endpoint === startEndpoint
            ? "start_alert_photo"
            : "end_alert_photo"
          : "detail_photo",
    file: `media/${id}.${metadata.extension}`,
    endpoint: options.endpoint,
    purpose: options.purpose,
    origin: options.origin,
    legibility: "unconfirmed",
    media_sync: "unknown",
    ...(options.captured_at ? { captured_at: options.captured_at } : {}),
    ...("width" in metadata ? { width: metadata.width, height: metadata.height } : {}),
  };
  await storage.createMedia(executionId, record);
  try {
    let seq = 0;
    const oracle = sha256.create();
    for (let offset = 0; offset < blob.size; offset += 1024 * 1024) {
      signal?.throwIfAborted();
      const expected = Math.min(1024 * 1024, blob.size - offset);
      // WebKit can persist File/Blob slices as the whole source after reload; store owned bytes.
      const bytes = new Uint8Array(await blob.slice(offset, offset + expected).arrayBuffer());
      if (bytes.length !== expected) throw Error("Leitura da parte com tamanho inesperado; original não gravado");
      oracle.update(bytes);
      await storage.appendChunk(id, seq++, new Blob([bytes], { type: blob.type }));
    }
    await storage.finishMedia(id, {}, bytesToHex(oracle.digest()));
    return id;
  } catch (e) {
    await storage.interruptMedia(id);
    throw e;
  }
}

