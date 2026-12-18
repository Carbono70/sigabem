import type { Mission, Segment } from "./contract";
export type Status = "not_requested" | "denied" | "unavailable" | "unreliable" | "collected";
export type Availability = { status: Status; reason?: string };
export const sensorNames = ["gps", "compass", "inclination", "altitude", "steps", "pace"] as const;
export type SensorName = (typeof sensorNames)[number];
export type Sample = {
  t_ms: number;
  elapsed_ms?: number;
  timestamp: string;
  latitude?: number;
  longitude?: number;
  accuracy_m?: number;
  altitude_m: number | null;
  altitude_accuracy_m: number | null;
  altitude_reference: "wgs84_ellipsoid" | "unknown";
  altitude_source: "web_geolocation" | "unknown";
  gps_heading_deg?: number;
  heading_deg?: number;
  heading_reference?: "magnetic" | "true" | "unknown";
  heading_accuracy_deg?: number;
  pitch_deg?: number;
  roll_deg?: number;
  screen_orientation?: string;
  speed_m_s?: number;
};
export type Sensors = {
  schema_version: 2;
  execution_id: string;
  time_origin: string;
  availability: Record<SensorName, Availability>;
  endpoints?: { start?: Sample; end?: Sample };
  streams: {
    media_id: string;
    time_origin: string | null;
    sync: "monotonic" | "unknown";
    samples: Sample[];
    gaps: {
      start_ms: number;
      end_ms: number;
      start_elapsed_ms?: number;
      end_elapsed_ms?: number;
      start_media_t_ms?: number;
      end_media_t_ms?: number;
      reason: string;
    }[];
  }[];
  events: {
    at: string;
    t_ms: number | null;
    elapsed_ms?: number;
    media_t_ms?: number;
    media_id: string | null;
    type: string;
    detail?: string;
  }[];
  steps: {
    total: number | null;
    source: "native" | "motion_estimate" | "manual" | "unavailable";
    method: string | null;
    method_version: string | null;
    quality: "experimental" | "reported" | "unavailable";
    start_at: string | null;
    end_at: string | null;
    gaps: unknown[];
  };
};
export function initialSensors(id: string): Sensors {
  return {
    schema_version: 2,
    execution_id: id,
    time_origin: new Date().toISOString(),
    availability: Object.fromEntries(
      sensorNames.map((n) => [n, { status: "not_requested" }]),
    ) as Record<SensorName, Availability>,
    streams: [],
    events: [],
    steps: {
      total: null,
      source: "unavailable",
      method: null,
      method_version: null,
      quality: "unavailable",
      start_at: null,
      end_at: null,
      gaps: [],
    },
  };
}
const finite = (n: unknown): n is number => typeof n === "number" && Number.isFinite(n);
export function gpsSample(p: GeolocationPosition, t_ms: number): Sample {
  const c = p.coords;
  return {
    t_ms,
    timestamp: new Date(p.timestamp).toISOString(),
    latitude: c.latitude,
    longitude: c.longitude,
    accuracy_m: c.accuracy,
    altitude_m: finite(c.altitude) ? c.altitude : null,
    altitude_accuracy_m: finite(c.altitudeAccuracy) ? c.altitudeAccuracy : null,
    altitude_reference: finite(c.altitude) ? "wgs84_ellipsoid" : "unknown",
    altitude_source: finite(c.altitude) ? "web_geolocation" : "unknown",
    ...(finite(c.heading) ? { gps_heading_deg: c.heading } : {}),
    ...(finite(c.speed) && c.accuracy <= 10 ? { speed_m_s: c.speed } : {}),
  };
}
const distance = (a: [number, number], b: [number, number]) => {
  const r = Math.PI / 180,
    x = (a[0] - b[0]) * r * Math.cos(((a[1] + b[1]) * r) / 2),
    y = (a[1] - b[1]) * r;
  return Math.hypot(x, y) * 6371000;
};
export function distanceToSegment(
  sample: Sample | null,
  m: Mission,
  s: Segment,
  atStart: boolean,
): number | null {
  if (!sample || !finite(sample.latitude) || !finite(sample.longitude)) return null;
  const coords = s.geometry.coordinates,
    pos: [number, number] = [sample.longitude, sample.latitude];
  let d: number;
  if (atStart) {
    const first = m.contexts[s.id]?.direction === "B-A" ? coords[coords.length - 1] : coords[0];
    if (!first) return null;
    d = distance(pos, first);
  } else {
    d = Infinity;
    for (let i = 1; i < coords.length; i++) {
      const a = coords[i - 1],
        b = coords[i];
      if (!a || !b) continue;
      const cos = Math.cos((pos[1] * Math.PI) / 180),
        ax = (a[0] - pos[0]) * cos,
        ay = a[1] - pos[1],
        bx = (b[0] - pos[0]) * cos,
        by = b[1] - pos[1],
        dx = bx - ax,
        dy = by - ay,
        t = Math.max(0, Math.min(1, -(ax * dx + ay * dy) / (dx * dx + dy * dy || 1)));
      d = Math.min(d, ((Math.hypot(ax + t * dx, ay + t * dy) * Math.PI) / 180) * 6371000);
    }
  }
  return Number.isFinite(d) ? d : null;
}
export function proximity(
  sample: Sample | null,
  m: Mission,
  s: Segment,
  atStart: boolean,
  now = Date.now(),
): "parece próximo" | "aparentemente afastado" | "precisão insuficiente" | "sem GPS" {
  if (!sample || !finite(sample.latitude) || !finite(sample.longitude)) return "sem GPS";
  const p = m.capture_parameters ?? {};
  if (
    !finite(sample.accuracy_m) ||
    sample.accuracy_m > (p.gps_max_accuracy_m ?? 30) ||
    !Number.isFinite(Date.parse(sample.timestamp)) ||
    now - Date.parse(sample.timestamp) < 0 ||
    now - Date.parse(sample.timestamp) > (p.gps_max_age_ms ?? 15000)
  )
    return "precisão insuficiente";
  const d = distanceToSegment(sample, m, s, atStart);
  if (d === null) return "sem GPS";
  const radius = m.locator?.advisory_radius_m ?? p.gps_tolerance_m ?? 25;
  return d + sample.accuracy_m <= radius
    ? "parece próximo"
    : d - sample.accuracy_m > radius
      ? "aparentemente afastado"
      : "precisão insuficiente";
}
export function orientationSample(event: DeviceOrientationEvent, t_ms: number): Partial<Sample> {
  const web = event as DeviceOrientationEvent & {
    webkitCompassHeading?: number;
    webkitCompassAccuracy?: number;
  };
  return {
    t_ms,
    timestamp: new Date().toISOString(),
    ...(finite(event.beta) ? { pitch_deg: event.beta } : {}),
    ...(finite(event.gamma) ? { roll_deg: event.gamma } : {}),
    ...(typeof screen !== "undefined" && screen.orientation?.type
      ? { screen_orientation: screen.orientation.type }
      : {}),
    // Only an explicitly absolute source can be called north. Relative alpha is never heading.
    ...(finite(web.webkitCompassHeading) &&
    finite(web.webkitCompassAccuracy) &&
    web.webkitCompassAccuracy >= 0 &&
    web.webkitCompassAccuracy <= 30
      ? {
          heading_deg: web.webkitCompassHeading,
          heading_reference: "magnetic" as const,
          heading_accuracy_deg: web.webkitCompassAccuracy,
        }
      : event.absolute && finite(event.alpha)
        ? { heading_deg: (360 - event.alpha) % 360, heading_reference: "true" as const }
        : {}),
  };
}
export function manualSteps(s: Sensors, total: number, start_at: string, end_at: string): Sensors {
  if (
    !Number.isInteger(total) ||
    total < 0 ||
    total > 1_000_000 ||
    Date.parse(end_at) < Date.parse(start_at)
  )
    throw Error("Passos/intervalo inválidos");
  return {
    ...s,
    availability: {
      ...s.availability,
      steps: { status: "collected", reason: "Informação manual declarada pelo agente" },
    },
    steps: {
      total,
      source: "manual",
      method: "agent_report",
      method_version: "1",
      quality: "reported",
      start_at,
      end_at,
      gaps: [],
    },
  };
}
export class SensorSession {
  data: Sensors;
  gpsLast: Sample | null = null;
  orientationLast: Partial<Sample> | null = null;
  get last(): Sample | null {
    if (this.gpsLast) return { ...this.orientationLast, ...this.gpsLast };
    return this.orientationLast
      ? ({
          altitude_m: null,
          altitude_accuracy_m: null,
          altitude_reference: "unknown",
          altitude_source: "unknown",
          ...this.orientationLast,
        } as Sample)
      : null;
  }
  reference: { pitch: number; roll: number } | null = null;
  private watch: number | null = null;
  private gpsGeneration = 0;
  private orientationGeneration = 0;
  private listeners: (() => void)[] = [];
  private active: { id: string; mono: number; at: string } | null = null;
  private lastPace = 0;
  private fastSince: number | null = null;
  private monoOrigin = performance.now();
  private elapsedOrigin = 0;
  private lastElapsed = 0;
  private sampleCount = 0;
  private limitReported = false;
  constructor(
    id: string,
    existing?: Sensors,
    onUpdate?: () => void,
    private policy?: Mission["collection"],
  ) {
    this.data = existing ?? initialSensors(id);
    this.update = onUpdate ?? (() => {});
    this.sampleCount = this.data.streams.reduce((n, stream) => n + stream.samples.length, 0);
    this.elapsedOrigin = Math.max(
      0,
      Date.now() - Date.parse(this.data.time_origin),
      ...this.data.streams.flatMap((stream) => stream.samples.map((v) => v.elapsed_ms ?? v.t_ms)),
      this.data.endpoints?.end?.elapsed_ms ?? 0,
    );
    this.lastElapsed = this.elapsedOrigin;
  }
  update: () => void;
  setPolicy(policy: Mission["collection"]) { this.policy = policy; }
  private elapsed(observed = performance.now()) {
    this.lastElapsed = Math.max(
      this.lastElapsed,
      this.elapsedOrigin + observed - this.monoOrigin,
    );
    return this.lastElapsed;
  }
  private mediaTime(observed = performance.now()) {
    return this.active ? Math.max(0, observed - this.active.mono) : 0;
  }
  event(type: string, detail?: string, observed = performance.now()) {
    const elapsed_ms = this.elapsed(observed);
    this.data.events.push({
      at: new Date().toISOString(),
      t_ms: elapsed_ms,
      elapsed_ms,
      ...(this.active ? { media_t_ms: this.mediaTime(observed) } : {}),
      media_id: this.active?.id ?? null,
      type,
      ...(detail ? { detail } : {}),
    });
    this.update();
  }
  begin(id: string, observed = performance.now()) {
    this.active = { id, mono: observed, at: new Date().toISOString() };
    this.data.streams.push({
      media_id: id,
      time_origin: this.active.at,
      sync: "monotonic",
      samples: [],
      gaps: [],
    });
    return this.active;
  }
  end(observed = performance.now()) {
    if (!this.active) return;
    this.event("media_stop", undefined, observed);
    this.active = null;
  }
  private sample(partial: Partial<Sample>) {
    const sample = {
      timestamp: new Date().toISOString(),
      altitude_m: null,
      altitude_accuracy_m: null,
      altitude_reference: "unknown",
      altitude_source: "unknown",
      ...partial,
      // Session clocks are authoritative; source partials must not reset either clock.
      t_ms: this.mediaTime(),
      elapsed_ms: this.elapsed(),
    } as Sample;
    const stream = this.data.streams.find((v) => v.media_id === this.active?.id);
    // Reserve two positions for endpoint readings in the execution-wide budget.
    const limit = this.policy?.sensors.gps_endpoints ? 19998 : 20000;
    if (stream && this.sampleCount < limit) {
      stream.samples.push(sample);
      this.sampleCount++;
    } else if (stream && !this.limitReported) {
      this.limitReported = true;
      this.event("sample_limit", "20000 amostras por execução; vídeo continua");
    }
    this.update();
  }
  ingestGPS(p: GeolocationPosition) {
    const sample = gpsSample(p, this.active ? performance.now() - this.active.mono : 0);
    sample.elapsed_ms = this.elapsed();
    this.gpsLast = sample; // Replace GPS values: never inherit speed from a previous fix.
    this.data.availability.gps = { status: p.coords.accuracy <= 30 ? "collected" : "unreliable" };
    this.data.availability.altitude = {
      status: sample.altitude_m === null ? "unavailable" : "collected",
      reason:
        sample.altitude_m === null
          ? "Sem altitude disponível"
          : "Altitude do aparelho, elipsoide WGS84",
    };
    if (this.policy?.sensors.gps_endpoints) {
      const endpoints = this.data.endpoints ?? {};
      if (!endpoints.start) endpoints.start = sample;
      endpoints.end = sample;
      this.data.endpoints = endpoints;
    }
    if (!this.policy || this.policy.sensors.gps_track) this.sample(sample);
    else {
      // Live GPS is advisory; without track authorization do not retain coordinates in streams.
      if (this.policy.sensors.altitude || this.policy.sensors.pace)
        this.sample({
          timestamp: sample.timestamp,
          altitude_m: this.policy.sensors.altitude ? sample.altitude_m : null,
          altitude_accuracy_m: this.policy.sensors.altitude ? sample.altitude_accuracy_m : null,
          altitude_reference: sample.altitude_reference,
          altitude_source: sample.altitude_source,
          ...(this.policy.sensors.pace && sample.speed_m_s !== undefined
            ? { speed_m_s: sample.speed_m_s }
            : {}),
        });
    }
    this.update();
  }
  ingestOrientation(e: DeviceOrientationEvent) {
    const s = orientationSample(e, this.mediaTime());
    this.orientationLast = s;
    this.sample(s);
    this.data.availability.compass = {
      status: finite(s.heading_deg) ? "collected" : "unreliable",
      reason: "Orientação do aparelho; não é automaticamente rumo da câmera",
    };
    this.data.availability.inclination = {
      status: finite(s.pitch_deg) && finite(s.roll_deg) ? "collected" : "unreliable",
    };
    this.update();
  }
  async requestGPS() {
    const generation = ++this.gpsGeneration;
    if (!isSecureContext || !navigator.geolocation) {
      this.data.availability.gps = { status: "unavailable", reason: "GPS web indisponível" };
      this.update();
      return;
    }
    if (this.watch !== null) navigator.geolocation.clearWatch(this.watch);
    this.data.availability.gps = { status: "unreliable", reason: "Aguardando leitura" };
    this.watch = navigator.geolocation.watchPosition(
      (p) => { if (generation === this.gpsGeneration) this.ingestGPS(p); },
      (e) => {
        if (generation !== this.gpsGeneration) return;
        this.data.availability.gps = {
          status: e.code === 1 ? "denied" : "unavailable",
          reason: e.message,
        };
        this.data.availability.altitude = { ...this.data.availability.gps };
        this.update();
      },
      { enableHighAccuracy: true, maximumAge: 0, timeout: 15000 },
    );
  }
  stopGPS() {
    this.gpsGeneration++;
    if (this.watch !== null) navigator.geolocation?.clearWatch(this.watch);
    this.watch = null;
    this.gpsLast = null;
    this.update();
  }
  stopOrientation() {
    this.orientationGeneration++;
    this.listeners.forEach((v) => v());
    this.listeners = [];
    this.orientationLast = null;
    this.update();
  }
  async requestOrientation() {
    this.stopOrientation();
    const generation = this.orientationGeneration;
    if (!isSecureContext || typeof DeviceOrientationEvent === "undefined") {
      for (const n of ["compass", "inclination"] as const)
        this.data.availability[n] = { status: "unavailable" };
      this.update();
      return;
    }
    const ctor = DeviceOrientationEvent as typeof DeviceOrientationEvent & {
      requestPermission?: () => Promise<string>;
    };
    try {
      if (ctor.requestPermission && (await ctor.requestPermission()) !== "granted") {
        if (generation !== this.orientationGeneration) return;
        for (const n of ["compass", "inclination"] as const)
          this.data.availability[n] = { status: "denied" };
        this.update();
        return;
      }
      if (generation !== this.orientationGeneration) return;
      for (const n of ["compass", "inclination"] as const)
        this.data.availability[n] = {
          status: "unreliable",
          reason: "Aguardando leitura confiável",
        };
      const fn = (e: DeviceOrientationEvent) => { if (generation === this.orientationGeneration) this.ingestOrientation(e); };
      window.addEventListener("deviceorientation", fn);
      this.listeners.push(() => window.removeEventListener("deviceorientation", fn));
    } catch {
      for (const n of ["compass", "inclination"] as const)
        this.data.availability[n] = { status: "denied" };
    }
    this.update();
  }
  setReference() {
    if (finite(this.orientationLast?.pitch_deg) && finite(this.orientationLast?.roll_deg)) {
      this.reference = {
        pitch: this.orientationLast.pitch_deg,
        roll: this.orientationLast.roll_deg,
      };
      this.event("inclination_reference", JSON.stringify(this.reference));
    }
  }
  async requestMotion() {
    this.data.availability.steps = {
      status: "unavailable",
      reason:
        "Estimativa por movimento não validada na posição de filmagem; use informação manual opcional",
    };
    if (typeof DeviceMotionEvent === "undefined" || !isSecureContext) {
      this.data.availability.pace = { status: "unavailable" };
      this.update();
      return;
    }
    const ctor = DeviceMotionEvent as typeof DeviceMotionEvent & {
      requestPermission?: () => Promise<string>;
    };
    try {
      if (ctor.requestPermission && (await ctor.requestPermission()) !== "granted") {
        this.data.availability.pace = { status: "denied" };
        this.update();
        return;
      }
      this.data.availability.pace = {
        status: "unreliable",
        reason: "Movimento da mão não fornece velocidade confiável",
      };
    } catch {
      this.data.availability.pace = { status: "denied" };
    }
    this.update();
  }
  paceAdvice(m: Mission) {
    const s = this.gpsLast,
      now = Date.now();
    if (
      !s ||
      !finite(s.speed_m_s) ||
      !finite(s.accuracy_m) ||
      s.accuracy_m > 10 ||
      now - Date.parse(s.timestamp) < 0 ||
      now - Date.parse(s.timestamp) > (m.capture_parameters?.gps_max_age_ms ?? 15000)
    ) {
      this.fastSince = null;
      return null;
    }
    if (s.speed_m_s > 2) {
      this.fastSince ??= now;
      if (
        now - this.fastSince > 8000 &&
        now - this.lastPace > (m.capture_parameters?.pace_min_interval_ms ?? 15000)
      ) {
        this.lastPace = now;
        this.data.availability.pace = {
          status: "collected",
          reason: "Aviso experimental por GPS confiável sustentado",
        };
        this.event("pace_warning", "Movimento aparentemente rápido; sem critério normativo");
        return "Movimento aparentemente rápido";
      }
    } else this.fastSince = null;
    return null;
  }
  gap(reason: string) {
    if (this.active) {
      const t = this.mediaTime(),
        elapsed = this.elapsed();
      this.data.streams
        .find((v) => v.media_id === this.active?.id)
        ?.gaps.push({
          start_ms: t,
          end_ms: t,
          start_elapsed_ms: elapsed,
          end_elapsed_ms: elapsed,
          start_media_t_ms: t,
          end_media_t_ms: t,
          reason,
        });
    }
    this.event(reason);
  }
  dispose() {
    this.stopGPS();
    this.stopOrientation();
  }
}

