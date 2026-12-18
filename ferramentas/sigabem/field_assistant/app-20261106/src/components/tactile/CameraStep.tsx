import { useState, type RefObject } from "react";
import { Camera, CameraOff, Flag, Circle, Check, CheckCheck, RotateCcw } from "lucide-react";
import { Button } from "../ui/button";
import type { Execution, Mission } from "@/lib/tactile/contract";
import { walkingAlert } from "@/lib/tactile/presentation";
import { knownPace } from "@/lib/tactile/flow";
import type { MediaItem } from "@/lib/tactile/db";
import { BlocksIcon, PathIcon } from "./TactileIcons";
import type { SensorSession } from "@/lib/tactile/sensors";
import type { BlockChoice } from "@/lib/tactile/block-choice";
export function CameraStep({
  stage,
  point,
  description,
  mission,
  execution,
  camera,
  recording,
  elapsed,
  disabled,
  preview,
  takePhoto,
  attachFile,
  blockChoice,
  chooseBlock,
  previewActive,
  previewPending = false,
  previewError = "",
  readOnly = false,
  closePreview,
  purpose,
  setPurpose,
  mark,
  session,
  selectedPhoto,
  selectedPhotoUrl,
  requirePhotoPreview = false,
  rolePhotos,
  acceptPhoto,
  retakePhoto,
  simultaneous,
  photoPending,
  startRecording,
  retryVideo,
  hasVideo,
}: {
  stage: number;
  point: "A" | "B";
  description: string;
  mission: Mission;
  execution: Execution;
  camera: RefObject<HTMLVideoElement | null>;
  recording: boolean;
  elapsed: number;
  disabled: boolean;
  preview: () => void;
  takePhoto: () => void;
  attachFile: (file: File, video: boolean, origin: "file" | "native_camera") => void;
  blockChoice?: BlockChoice | undefined;
  chooseBlock: (choice: BlockChoice) => void;
  previewActive: boolean;
  previewPending?: boolean;
  previewError?: string;
  readOnly?: boolean;
  closePreview?: () => void;
  purpose: "context" | "alert";
  setPurpose: (p: "context" | "alert") => void;
  mark: () => void;
  session: SensorSession | null;
  selectedPhoto: MediaItem | undefined;
  selectedPhotoUrl?: string | undefined;
  requirePhotoPreview?: boolean;
  rolePhotos: { alert: MediaItem | undefined; context: MediaItem | undefined };
  acceptPhoto: () => void;
  retakePhoto: () => void;
  simultaneous: boolean;
  photoPending: boolean;
  startRecording: () => void;
  retryVideo: () => void;
  hasVideo: boolean;
}) {
  const [loadedPhoto, setLoadedPhoto] = useState("");
  const photoVisible = !!selectedPhotoUrl && loadedPhoto === selectedPhotoUrl;
  const alert = walkingAlert(mission, execution, point),
    end = stage === 3,
    filming = stage === 2;
  return (
    <div className="space-y-3">
      {!filming && (
        <>
          <h2 className="text-lg font-bold">{end ? "Final" : "Início"} do segmento · {point}</h2>
          <p className="text-sm">{description}</p>
          <fieldset disabled={disabled} className="space-y-2">
            <legend className="text-sm">
            Blocos no {end ? "final" : "início"} do segmento
            </legend>
            <div className="grid grid-cols-2 gap-2">
              {(["alert", "directional"] as const).map(choice => <Button key={choice} className="relative min-h-24 flex-col justify-center px-2" variant={blockChoice === choice ? "chosen" : "outline"} size="tap" disabled={disabled} aria-pressed={blockChoice === choice} title={choice === "alert" ? "Placa com pontos: Alerta" : "Placa com linhas: Direcional"} onClick={() => chooseBlock(choice)}>
                <span className="[&_svg]:size-14!">{choice === "alert" ? <BlocksIcon className="size-14" /> : <PathIcon className="size-14" />}</span><span>{choice === "alert" ? "Alerta" : "Direcional"}</span>{blockChoice === choice && <Check className="absolute right-2 top-2" aria-hidden="true" />}
              </Button>)}
            </div>
            {!blockChoice && <p className="text-xs text-muted-foreground">{alert === "absent" ? "Registro anterior: não há blocos de alerta; tipo direcional não confirmado." : alert === "present" ? "Registro anterior: há blocos de alerta." : alert === "unknown" ? "Não informado — escolha o tipo observado." : `Registro anterior: ${alert}`}</p>}
          </fieldset>
        </>
      )}
      {filming && recording && <div className="flex justify-end">
        <Button variant="outline" size="tap" className="min-h-12 min-w-12" disabled={photoPending} onClick={mark}
          aria-label={simultaneous ? "Fotografar ocorrência" : "Marcar ocorrência"} title={simultaneous ? "Fotografar ocorrência" : "Marcar ocorrência"}>
          {simultaneous ? <Camera /> : <Flag />}<span className="text-xs">{photoPending ? "Capturando…" : "Ocorrência"}</span>
        </Button>
      </div>}
      <div className="tactile-camera relative overflow-hidden rounded-lg bg-nav">
        <video
          ref={camera}
          muted
          playsInline
          className="h-full w-full object-contain"
          aria-label="Prévia da câmera traseira"
        />
        <div
          className="pointer-events-none absolute inset-8 border border-nav-foreground/40 rounded-lg"
          aria-hidden
        />
        <div className="absolute inset-x-0 top-0 bg-nav/90 text-nav-foreground px-3 py-2 text-sm flex justify-between gap-2">
          <span>{recording ? "Gravando" : "Enquadramento"}</span>
          {filming && <span>{Math.floor(elapsed)} s</span>}
        </div>
      </div>
      {filming ? (
        <>
          <p role="status" className="text-sm">
            {knownPace(session?.gpsLast ?? null) && (session?.gpsLast?.speed_m_s ?? 0) > 2
              ? "Mantenha estável; reduza o ritmo"
              : session?.orientationLast
                ? "Mantenha o enquadramento estável"
                : "Mantenha o bloco visível e estável"}
            {elapsed >= 60 ? " · 60 s atingidos; filmagem continua" : ""}
          </p>
          <div className="flex items-center justify-between gap-2">
            <span className="text-xs text-muted-foreground">
              Ritmo:{" "}
              {knownPace(session?.gpsLast ?? null) ? "estimativa GPS" : "estimativa indisponível"}
            </span>
          </div>
          <details>
            <summary className="text-sm cursor-pointer">Sensores e posição</summary>
            <p className="text-xs text-muted-foreground">
              GPS: {session?.data.availability.gps.reason ?? "Sem leitura confirmada"} · Bússola:{" "}
              {session?.data.availability.compass.reason ?? "Não verificada"} · Altitude:{" "}
              {session?.gpsLast?.altitude_m ?? "indisponível"} · Passos:{" "}
              {session?.data.steps.total ?? "não coletados"}
            </p>
          </details>
        </>
      ) : (
        <>
          <div className="grid grid-cols-2 gap-2">
            <Button variant={purpose === "alert" ? "chosen" : "outline"} size="tap" className="min-h-12 whitespace-normal" disabled={disabled || alert === "absent"}
              onClick={() => setPurpose("alert")} title={end ? "Blocos finais" : "Blocos iniciais"}>
              <BlocksIcon />{end ? "Blocos finais" : "Blocos iniciais"}
              {rolePhotos.alert && (rolePhotos.alert.record.legibility === "confirmed" ? <CheckCheck aria-label="Blocos: foto aceita" /> : <Check aria-label="Blocos: foto persistida" />)}
            </Button>
            <Button variant={purpose === "context" ? "chosen" : "outline"} size="tap" className="min-h-12 whitespace-normal" disabled={disabled}
              onClick={() => setPurpose("context")} title="Foto do caminho"><PathIcon />Foto do caminho
              {rolePhotos.context && (rolePhotos.context.record.legibility === "confirmed" ? <CheckCheck aria-label="Caminho: foto aceita" /> : <Check aria-label="Caminho: foto persistida" />)}
            </Button>
          </div>
          {selectedPhoto && requirePhotoPreview && <figure className="space-y-2 border-t border-border pt-3">
            <figcaption className="font-semibold">Foto guardada · {end ? "final" : "início"} · {point}</figcaption>
            {selectedPhotoUrl ? <img key={selectedPhotoUrl} src={selectedPhotoUrl} alt={`Foto guardada ${purpose === "alert" ? "dos blocos" : "do caminho"} no ${end ? "final" : "início"} · ${point}`} className="w-full max-h-96 object-contain rounded-lg bg-nav" onLoad={() => setLoadedPhoto(selectedPhotoUrl)} onError={() => setLoadedPhoto("")} /> : <p role="status" className="text-sm">Foto ainda não disponível para conferência; aguarde a verificação ou abra o diagnóstico dos originais.</p>}
          </figure>}
          {selectedPhoto && <p role="status" className="flex gap-2 text-sm text-success">
            {selectedPhoto.record.legibility === "confirmed" ? <CheckCheck aria-label="Foto aceita" /> : <Check aria-label="Foto persistida" />}
            {selectedPhoto.record.legibility === "confirmed" ? "Foto aceita" : "Foto guardada; confira antes de aceitar"}
          </p>}
          <div className="flex justify-center gap-3">
            {!readOnly && <Button variant="outline" size="tap" className="min-h-12 min-w-12" disabled={disabled} onClick={previewActive || previewPending ? closePreview : preview} aria-label={previewActive || previewPending ? "Fechar câmera" : "Reabrir câmera"} title={previewActive || previewPending ? "Fechar câmera" : "Reabrir câmera"} aria-pressed={previewActive || previewPending}>{previewActive || previewPending ? <CameraOff /> : <Camera />}</Button>}
            <Button variant="outline" size="tap" className="min-h-12 min-w-12" disabled={disabled || !previewActive} onClick={takePhoto} aria-label={`Fotografar ${purpose === "alert" ? "blocos" : "caminho"}`} title="Fotografar"><Circle className="fill-destructive text-destructive" /></Button>
            {selectedPhoto && <Button variant="outline" size="tap" className="min-h-12 min-w-12" disabled={disabled} onClick={retakePhoto} aria-label="Tirar outra foto" title="Tirar outra foto"><RotateCcw /></Button>}
            {selectedPhoto && selectedPhoto.record.legibility !== "confirmed" && <Button variant="field" size="tap" className="min-h-12" disabled={disabled || (requirePhotoPreview && !photoVisible)} onClick={acceptPhoto}><Check />Aceitar foto</Button>}
          </div>
          {readOnly && <p className="text-sm text-muted-foreground">Somente leitura — câmera desligada.</p>}
        </>
      )}
      {!readOnly && previewPending && <p role="status" className="text-sm">Aguardando câmera ou permissão; você pode fechar a câmera.</p>}
      {!readOnly && previewError && <p role="alert" className="text-sm text-destructive">{previewError}</p>}
      {filming && !recording && !disabled && <div className="flex gap-2 flex-wrap">
        {!previewActive && !hasVideo && <Button variant="outline" size="tap" className="min-h-12" onClick={preview} aria-label="Ativar câmera" title="Ativar câmera"><Camera />Ativar câmera</Button>}
        {hasVideo ? <Button variant="outline" size="tap" className="min-h-12" onClick={retryVideo}><RotateCcw />Gravar novamente</Button> :
          <Button variant="field" size="tap" className="min-h-12" onClick={startRecording} aria-label="Gravar vídeo" title="Gravar vídeo"><Circle className="fill-destructive text-destructive" />Gravar</Button>}
      </div>}
      {!recording && (
        <details>
          <summary className="cursor-pointer text-sm">Anexar original / câmera nativa</summary>
          <div className="space-y-3 mt-2">
            {(["file", "native_camera"] as const).map((origin) => (
              <label className="block text-sm" key={origin}>
                {filming ? "Vídeo" : "Foto"} {origin === "file" ? "original" : "pela câmera nativa"}
                <input
                  aria-label={`${filming ? "Vídeo" : "Foto"} ${origin === "file" ? "original" : "nativa"}`}
                  type="file"
                  accept={filming ? "video/*" : "image/jpeg,image/png,image/webp"}
                  capture={origin === "native_camera" ? "environment" : undefined}
                  disabled={disabled}
                  onChange={(v) => {
                    const f = v.target.files?.[0];
                    if (f) attachFile(f, filming, origin);
                    v.target.value = "";
                  }}
                />
              </label>
            ))}
            <p className="text-xs text-muted-foreground">
              Anexo não recebe GPS ou hora atuais como captura original. Sincronização de vídeo
              anexado desconhecida.
            </p>
          </div>
        </details>
      )}
    </div>
  );
}

