import * as db from "./db";
import { type Media, LIMITS } from "./contract";
import type { SensorSession } from "./sensors";
export const preferredCodecs = [
  "video/webm;codecs=vp9",
  "video/webm;codecs=vp8",
  "video/mp4",
  "video/webm",
];
export function recorderMime() {
  return typeof MediaRecorder === "undefined"
    ? ""
    : (preferredCodecs.find((v) => MediaRecorder.isTypeSupported(v)) ?? "");
}
export class Capture {
  stream: MediaStream | null = null;
  recorder: MediaRecorder | null = null;
  mediaId: string | null = null;
  started = 0;
  private seq = 0;
  private writes: Promise<void> = Promise.resolve();
  private failure: unknown = null;
  private cleanup: (() => void)[] = [];
  constructor(
    private executionId: string,
    private sensors: SensorSession,
    private report: (message: string) => void,
  ) {}
  async preview(video: HTMLVideoElement) {
    if (!isSecureContext || !navigator.mediaDevices?.getUserMedia)
      throw Error("Câmera web indisponível; anexe vídeo original");
    this.stream = await navigator.mediaDevices.getUserMedia({
      audio: false,
      video: {
        facingMode: { ideal: "environment" },
        width: { ideal: 1920 },
        height: { ideal: 1080 },
        frameRate: { ideal: 30 },
      },
    });
    video.srcObject = this.stream;
    await video.play();
    for (const track of this.stream.getTracks())
      for (const name of ["ended", "mute", "unmute"]) {
        const fn = () => {
          this.sensors.gap(`track_${name}`);
          if (name === "ended" && this.recorder?.state === "recording") this.recorder.stop();
        };
        track.addEventListener(name, fn);
        this.cleanup.push(() => track.removeEventListener(name, fn));
      }
  }
  async start() {
    if (!this.stream || typeof MediaRecorder === "undefined")
      throw Error("Gravação web indisponível; use vídeo original");
    const codec = recorderMime(),
      id = crypto.randomUUID();
    this.mediaId = id;
    this.seq = 0;
    this.failure = null;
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
    await db.createMedia(this.executionId, record);
    this.recorder = new MediaRecorder(this.stream, codec ? { mimeType: codec } : undefined);
    this.started = performance.now();
    this.sensors.begin(id);
    this.recorder.ondataavailable = (e) => {
      if (!e.data.size) return;
      const seq = this.seq++;
      this.writes = this.writes
        .then(() => db.appendChunk(id, seq, e.data))
        .catch((error) => {
          this.failure = error;
          this.sensors.event(
            "storage_error",
            error instanceof Error ? error.message : String(error),
          );
          this.report("Sem espaço ou erro ao guardar vídeo; chunks anteriores preservados");
          if (this.recorder?.state === "recording") this.recorder.stop();
        });
    };
    const visibility = () => {
      this.sensors.gap(`visibility_${document.visibilityState}`);
      if (document.hidden) this.report("App oculto; filmagem em segundo plano não é garantida");
    };
    document.addEventListener("visibilitychange", visibility);
    this.cleanup.push(() => document.removeEventListener("visibilitychange", visibility));
    this.recorder.onerror = (e) => {
      this.failure = e;
      this.sensors.gap("recorder_error");
      this.report("Gravação interrompida; recupere os chunks guardados");
    };
    this.recorder.onstop = () => {
      void this.persistStopped(id);
    };
    this.recorder.start(1000);
    this.sensors.event("media_start", "Áudio desligado");
  }
  private async persistStopped(id: string) {
    await this.writes;
    const duration_s = Math.max(0, (performance.now() - this.started) / 1000);
    this.sensors.end();
    try {
      if (this.failure) {
        await db.interruptMedia(id);
        return;
      }
      await db.finishMedia(id, { duration_s });
      this.report("Vídeo guardado; confirme a legibilidade");
    } catch (e) {
      await db.interruptMedia(id);
      this.report(e instanceof Error ? e.message : String(e));
    }
  }
  async stop() {
    if (this.recorder?.state === "recording") {
      this.sensors.event("stop_requested");
      const recorder = this.recorder,
        id = this.mediaId;
      if (!id) throw Error("Identidade da gravação ausente");
      await new Promise<void>((resolve, reject) => {
        recorder.onstop = () => {
          void this.persistStopped(id).then(resolve, reject);
        };
        recorder.stop();
      });
    } else throw Error("Nenhuma gravação ativa");
  }
  async photo(endpoint: "A" | "B", purpose: "context" | "alert" | "occurrence") {
    if (!this.stream) throw Error("Abra a câmera");
    const track = this.stream.getVideoTracks()[0];
    const ctor = (
      window as unknown as {
        ImageCapture?: new (t: MediaStreamTrack) => { takePhoto: () => Promise<Blob> };
      }
    ).ImageCapture;
    if (!ctor || !track)
      throw Error("Foto simultânea indisponível; marque ocorrência e fotografe após parar");
    const blob = await new ctor(track).takePhoto();
    return attach(this.executionId, blob, {
      endpoint,
      purpose,
      origin: "app",
      captured_at: new Date().toISOString(),
    });
  }
  dispose() {
    if (this.recorder?.state === "recording") {
      this.sensors.gap("capture_unmount");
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
  },
  signal?: AbortSignal,
) {
  if (blob.size > LIMITS.zip) throw Error("Arquivo excede 200 MiB; não será recomprimido");
  const isVideo = options.purpose === "video";
  const metadata = await inspectMedia(blob, isVideo ? "video" : "photo");
  const work = await db.get<db.Work>("executions", executionId);
  if (!work || work.state !== "draft") throw Error("Execução congelada ou ausente");
  const startEndpoint = work.execution.direction === "B-A" ? "B" : "A";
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
          ? options.endpoint === startEndpoint ? "start_alert_photo" : "end_alert_photo"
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
  await db.createMedia(executionId, record);
  try {
    let seq = 0;
    for (let offset = 0; offset < blob.size; offset += 1024 * 1024) {
      signal?.throwIfAborted();
      await db.appendChunk(id, seq++, blob.slice(offset, offset + 1024 * 1024, blob.type));
    }
    await db.finishMedia(id);
    return id;
  } catch (e) {
    await db.interruptMedia(id);
    throw e;
  }
}
