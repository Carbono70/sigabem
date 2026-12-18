import { useEffect, useState } from "react";
import { Camera, Compass, LocateFixed, X } from "lucide-react";
import { Button } from "../ui/button";
import { permissionState, type DevicePreferences } from "@/lib/tactile/device";
import type { Capture } from "@/lib/tactile/capture";
import type { SensorSession } from "@/lib/tactile/sensors";
const names = {
  gps: "GPS",
  compass: "Bússola",
  orientation: "Orientação",
  pace: "Ritmo",
  altitude: "Altitude",
  steps: "Passos",
} as const;
export function DeviceSetup({
  preferences,
  capture,
  session,
  onSave,
  onCancel,
}: {
  preferences: DevicePreferences;
  capture: Capture | null;
  session: SensorSession | null;
  onSave: (p: DevicePreferences) => Promise<void>;
  onCancel?: (() => void) | undefined;
}) {
  const [draft, setDraft] = useState(preferences),
    [cameraState, setCameraState] = useState("Não verificada"),
    [gpsState, setGpsState] = useState("Desconhecida"),
    [busy, setBusy] = useState(false),
    [error, setError] = useState("");
  const [, update] = useState(0);
  useEffect(() => {
    void permissionState("camera").then((v) =>
      setCameraState(v === "denied" ? "Sem permissão" : "Acesso precisa ser reconferido"),
    );
    void permissionState("geolocation").then((v) =>
      setGpsState(
        v === "denied"
          ? "Sem permissão"
          : v === "granted"
            ? "Permitido; leitura não verificada"
            : "Acesso não verificado",
      ),
    );
    return () => { session?.stopGPS(); session?.stopOrientation(); capture?.closePreview(); };
  }, []);
  return (
    <section aria-label="Configuração do aparelho" className="mx-auto max-w-xl space-y-4 p-4">
      <div className="flex justify-between items-center">
        <h2 className="text-xl font-bold">Configuração do aparelho</h2>
        {onCancel && (
          <Button variant="ghost" size="tap" onClick={onCancel} aria-label="Fechar configurações">
            <X />
          </Button>
        )}
      </div>
      <p className="text-sm text-muted-foreground">
        Sensores opcionais. Escolhas salvas; permissões e leituras são reconferidas.
      </p>
      <div className="space-y-2">
        {Object.entries(names).map(([key, label]) => (
          <label
            key={key}
            className="flex min-h-12 items-center justify-between border-b border-border gap-3"
          >
            <span>{label}</span>
            <input
              type="checkbox"
              checked={draft[key as keyof typeof names]}
              onChange={(v) => setDraft({ ...draft, [key]: v.target.checked })}
            />
          </label>
        ))}
      </div>
      <p className="text-sm">
        GPS: {gpsState} · Câmera: {cameraState}
      </p>
      <div className="flex flex-wrap gap-2">
        <Button
          variant="outline"
          size="tap"
          onClick={() => {
            if (!navigator.geolocation) { setGpsState("Indisponível"); return; }
            navigator.geolocation.getCurrentPosition(() => setGpsState("Permitido; leitura pontual disponível"), err => setGpsState(err.code === 1 ? "Sem permissão" : "Sem leitura disponível"), { maximumAge: 0, timeout: 15000 });
          }}
        >
          <LocateFixed />
          Verificar GPS
        </Button>
        <Button
          variant="outline"
          size="tap"
          onClick={() => {
            void session?.requestOrientation().then(() => update((n) => n + 1));
          }}
        >
          <Compass />
          Autorizar orientação
        </Button>
        <Button
          variant="outline"
          size="tap"
          onClick={() => {
            void (async () => {
              try {
                if (!capture) return;
                const video = document.createElement("video");
                video.muted = true;
                await capture.preview(video);
                const s = capture.stream?.getVideoTracks()[0]?.getSettings();
                setCameraState(
                  `${s?.facingMode === "environment" ? "Traseira" : "Lente não identificada"} · ${s?.width ?? "?"} × ${s?.height ?? "?"} · ${s?.frameRate ?? "?"} fps; foto: resolução não consultada`,
                );
                capture.closePreview();
              } catch (e) {
                setCameraState(e instanceof Error ? e.message : String(e));
              }
            })();
          }}
        >
          <Camera />
          Verificar câmera
        </Button>
      </div>
      <p className="text-xs text-muted-foreground">
        Vídeo: preferência 1080p/30, sem áudio. HDR e lentes dependem do navegador. Passos web não
        estimados. Altitude não é cota do piso.
      </p>
      <p className="text-sm">
        Orientação: {session?.data.availability.inclination.reason ?? "Leitura não verificada"} ·
        Bússola: {session?.data.availability.compass.reason ?? "Leitura não verificada"}
      </p>
      {error && (
        <p role="alert" className="text-destructive">
          {error}
        </p>
      )}
      <Button
        variant="field"
        size="xl"
        className="w-full whitespace-normal"
        disabled={busy}
        onClick={() => {
          setBusy(true);
          void onSave({ ...draft, configured: true })
            .catch((e) => setError(String(e)))
            .finally(() => setBusy(false));
        }}
      >
        Pronto, ir para o início
      </Button>
    </section>
  );
}

