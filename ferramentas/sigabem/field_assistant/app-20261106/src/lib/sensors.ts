import { useEffect, useRef, useState } from "react";
import { cameraAzimuth, normDeg } from "./geo";
import type { NorthReference } from "./contract";

export type GpsFix = { lon: number; lat: number; accuracy: number | null; at: number };
export type GpsState = { fix: GpsFix | null; error: string | null; supported: boolean };

export function useGps(active: boolean): GpsState & { latest: React.MutableRefObject<GpsFix | null> } {
  const [st, setSt] = useState<GpsState>({ fix: null, error: null, supported: true });
  const latest = useRef<GpsFix | null>(null);
  useEffect(() => {
    if (!active) return;
    if (!("geolocation" in navigator)) {
      setSt({ fix: null, error: "Este aparelho não oferece GPS ao navegador.", supported: false });
      return;
    }
    const id = navigator.geolocation.watchPosition(
      (p) => {
        const fix = { lon: p.coords.longitude, lat: p.coords.latitude, accuracy: Number.isFinite(p.coords.accuracy) ? p.coords.accuracy : null, at: Date.now() };
        latest.current = fix;
        setSt({ fix, error: null, supported: true });
      },
      (e) =>
        setSt((s) => ({
          ...s,
          error: e.code === 1 ? "Permissão de localização negada." : e.code === 3 ? "GPS sem resposta (tempo esgotado)." : "Posição indisponível.",
        })),
      { enableHighAccuracy: true, maximumAge: 0, timeout: 20000 },
    );
    return () => navigator.geolocation.clearWatch(id);
  }, [active]);
  return { ...st, latest };
}

export type HeadingReading = { heading: number; elevation: number; at: number; reliable: boolean; reason?: string; north: NorthReference };
export type CompassState = {
  needsPermission: boolean;
  status: "idle" | "listening" | "denied" | "unsupported" | "no-absolute";
  reading: HeadingReading | null;
};

type IOSOrientationEvent = DeviceOrientationEvent & { webkitCompassHeading?: number; webkitCompassAccuracy?: number };

/**
 * Bússola: usa deviceorientationabsolute (Android/Chrome) ou webkitCompassHeading (iOS).
 * Calcula o azimute do eixo da câmera traseira com alpha/beta/gamma (compensa inclinação).
 * Leituras relativas (alpha sem referência absoluta) são descartadas: nunca inventamos rumo.
 */
export function useCompass(active: boolean) {
  const [st, setSt] = useState<CompassState>({ needsPermission: false, status: "idle", reading: null });
  const latest = useRef<HeadingReading | null>(null);
  const [enabled, setEnabled] = useState(false);

  useEffect(() => {
    if (typeof window === "undefined") return;
    const DOE = (window as unknown as { DeviceOrientationEvent?: { requestPermission?: () => Promise<string> } }).DeviceOrientationEvent;
    if (!DOE) setSt((s) => ({ ...s, status: "unsupported" }));
    else if (typeof DOE.requestPermission === "function") setSt((s) => ({ ...s, needsPermission: true }));
    else setEnabled(true);
  }, []);

  const requestPermission = async () => {
    const DOE = (window as unknown as { DeviceOrientationEvent?: { requestPermission?: () => Promise<string> } }).DeviceOrientationEvent;
    try {
      const r = await DOE?.requestPermission?.();
      if (r === "granted") {
        setSt((s) => ({ ...s, needsPermission: false }));
        setEnabled(true);
      } else setSt((s) => ({ ...s, status: "denied" }));
    } catch {
      setSt((s) => ({ ...s, status: "denied" }));
    }
  };

  useEffect(() => {
    if (!active || !enabled) return;
    let gotAbsolute = false;
    const handle = (ev: Event) => {
      const e = ev as IOSOrientationEvent;
      if (e.alpha == null || e.beta == null || e.gamma == null) return;
      let alpha: number | null = null;
      let reason: string | undefined;
      if (typeof e.webkitCompassHeading === "number" && e.webkitCompassHeading >= 0) {
        alpha = normDeg(360 - e.webkitCompassHeading);
        if (typeof e.webkitCompassAccuracy === "number" && (e.webkitCompassAccuracy < 0 || e.webkitCompassAccuracy > 25))
          reason = "Bússola com baixa precisão (calibre movendo o celular em 8).";
      } else if (e.absolute || ev.type === "deviceorientationabsolute") {
        alpha = e.alpha;
      }
      if (alpha === null) return;
      gotAbsolute = true;
      const { heading, elevation } = cameraAzimuth(alpha, e.beta, e.gamma);
      if (Math.abs(elevation) > 60) reason = "Câmera muito inclinada (aponte para o horizonte).";
      const r: HeadingReading = { heading, elevation, at: Date.now(), reliable: !reason, ...(reason ? { reason } : {}), north: "magnetic" };
      latest.current = r;
      setSt((s) => ({ ...s, status: "listening", reading: r }));
    };
    const hasAbs = "ondeviceorientationabsolute" in window;
    const evName = hasAbs ? "deviceorientationabsolute" : "deviceorientation";
    window.addEventListener(evName, handle);
    setSt((s) => ({ ...s, status: "listening" }));
    const t = setTimeout(() => {
      if (!gotAbsolute) setSt((s) => ({ ...s, status: "no-absolute" }));
    }, 3000);
    return () => {
      clearTimeout(t);
      window.removeEventListener(evName, handle);
    };
  }, [active, enabled]);

  return { ...st, latest, requestPermission };
}
