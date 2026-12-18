import { z } from "zod";
import { sensorKeys } from "./coordinated";
import type { Sensors, Sample } from "./sensors";
import type { Mission } from "./contract";
const nullable = (low: number, high = Infinity) =>
  z.number().finite().min(low).max(high).nullable().optional();
const capability = z
  .object({
    requested: z.boolean(),
    available: z.boolean().nullable(),
    permission: z.enum(["granted", "denied", "prompt", "not_required", "unknown"]),
    status: z.enum([
      "collected",
      "unavailable",
      "denied",
      "not_requested",
      "not_collected",
      "interrupted",
    ]),
  })
  .passthrough();
export const telemetrySchema = z
  .object({
    schema_version: z.literal(2),
    capabilities: z
      .record(capability)
      .default({})
      .refine((v) =>
        Object.keys(v).every((k) => sensorKeys.includes(k as (typeof sensorKeys)[number])),
      ),
    samples: z
      .array(
        z
          .object({
            elapsed_ms: z.number().finite().nonnegative(),
            media_t_ms: z.number().finite().nonnegative().optional(),
            timestamp: z
              .string()
              .refine((v) => /T.*(?:Z|[+-]\d\d:\d\d)$/.test(v) && Number.isFinite(Date.parse(v)))
              .optional(),
            gps: z
              .object({
                longitude: z.number().finite().min(-180).max(180),
                latitude: z.number().finite().min(-90).max(90),
                accuracy_m: nullable(0),
              })
              .passthrough()
              .nullable()
              .optional(),
            altitude: z
              .object({
                meters: nullable(-15000, 100000),
                accuracy_m: nullable(0),
                source: z.enum(["geolocation", "barometer", "manual", "unknown"]),
                reference: z.enum(["wgs84_ellipsoid", "mean_sea_level", "relative", "unknown"]),
              })
              .passthrough()
              .nullable()
              .optional(),
            compass: z
              .object({
                degrees: nullable(0, 360),
                accuracy_deg: nullable(0, 360),
                reference: z.enum(["magnetic", "true", "unknown"]),
              })
              .passthrough()
              .nullable()
              .optional(),
            orientation: z
              .object({
                pitch_deg: nullable(-180, 180),
                roll_deg: nullable(-180, 180),
                screen: z.enum(["landscape", "portrait", "unknown"]),
              })
              .passthrough()
              .nullable()
              .optional(),
            pace: z
              .object({
                speed_m_s: nullable(0),
                steps_per_min: nullable(0),
                source: z.enum(["gps", "motion_estimate", "manual", "unknown"]),
              })
              .passthrough()
              .nullable()
              .optional(),
          })
          .passthrough(),
      )
      .max(20000)
      .default([])
      .refine((v) => v.every((s, i) => i === 0 || s.elapsed_ms >= (v[i - 1]?.elapsed_ms ?? 0))),
    steps: z
      .object({
        count: z.number().int().nonnegative().nullable(),
        source: z.enum(["native", "motion_estimate", "manual", "unknown"]),
        method: z.string().max(200),
        version: z.string().max(200),
        quality: z.string().max(200),
        start_ms: z.number().finite(),
        end_ms: z.number().finite(),
      })
      .passthrough()
      .refine((v) => v.end_ms >= v.start_ms)
      .nullable()
      .optional(),
  })
  .passthrough();
export function telemetryPayload(s: Sensors, m: Mission) {
  const mapping = {
    gps_endpoints: "gps",
    gps_track: "gps",
    compass: "compass",
    orientation: "inclination",
    pace: "pace",
    altitude: "altitude",
    steps: "steps",
  } as const;
  const capabilities = Object.fromEntries(
    sensorKeys.map((k) => {
      const a = s.availability[mapping[k]],
        requested = m.collection?.sensors[k] ?? false,
        status = !requested
          ? "not_requested"
          : a.status === "unreliable"
            ? "not_collected"
            : a.status === "not_requested"
              ? "not_collected"
              : a.status;
      return [
        k,
        {
          requested,
          available:
            status === "unavailable"
              ? false
              : ["collected", "not_collected"].includes(status) && a.status !== "not_requested"
                ? true
                : null,
          permission:
            status === "denied"
              ? "denied"
              : status === "collected"
                ? k === "steps" && s.steps.source === "manual"
                  ? "not_required"
                  : "granted"
                : "unknown",
          status,
          reason:
            a.reason ??
            (status === "not_collected"
              ? "Sem leitura confiável nesta captura"
              : status === "not_requested"
                ? "Não solicitado pela missão"
                : ""),
          quality:
            a.status === "unreliable"
              ? "insufficient"
              : status === "collected"
                ? "reported_or_sensor"
                : "not_collected",
        },
      ];
    }),
  );
  const samples: Record<string, unknown>[] = [];
  let offset = 0;
  const transform = (v: Sample, media_id: string, endpoint?: string, sync = "unknown") => {
    const out: Record<string, unknown> = {
      elapsed_ms: Math.max(0, v.elapsed_ms ?? offset + v.t_ms),
      timestamp: v.timestamp,
      ...(media_id ? { media_id } : {}),
      ...(media_id && sync === "monotonic" ? { media_t_ms: v.t_ms } : {}),
      ...(endpoint ? { endpoint } : {}),
    };
    if (
      (m.collection?.sensors.gps_track || (endpoint && m.collection?.sensors.gps_endpoints)) &&
      v.longitude !== undefined &&
      v.latitude !== undefined
    )
      out["gps"] = {
        longitude: v.longitude,
        latitude: v.latitude,
        accuracy_m: v.accuracy_m ?? null,
      };
    if (m.collection?.sensors.altitude)
      out["altitude"] = {
        meters: v.altitude_m,
        accuracy_m: v.altitude_accuracy_m,
        source: v.altitude_source === "web_geolocation" ? "geolocation" : "unknown",
        reference: v.altitude_reference,
      };
    if (m.collection?.sensors.compass && v.heading_deg !== undefined)
      out["compass"] = {
        degrees: v.heading_deg,
        accuracy_deg: v.heading_accuracy_deg ?? null,
        reference: v.heading_reference ?? "unknown",
      };
    if (
      m.collection?.sensors.orientation &&
      (v.pitch_deg !== undefined || v.roll_deg !== undefined)
    )
      out["orientation"] = {
        pitch_deg: v.pitch_deg ?? null,
        roll_deg: v.roll_deg ?? null,
        screen: v.screen_orientation?.startsWith("landscape")
          ? "landscape"
          : v.screen_orientation?.startsWith("portrait")
            ? "portrait"
            : "unknown",
      };
    if (m.collection?.sensors.pace && v.speed_m_s !== undefined)
      out["pace"] = { speed_m_s: v.speed_m_s, steps_per_min: null, source: "gps" };
    return out;
  };
  for (const stream of s.streams) {
    const ordered = [...stream.samples].sort((a, b) => a.t_ms - b.t_ms);
    for (const v of ordered) {
      if (samples.length < 20000) samples.push(transform(v, stream.media_id, undefined, stream.sync));
    }
    offset =
      Math.max(
        offset,
        (samples[samples.length - 1]?.["elapsed_ms"] as number | undefined) ?? offset,
      ) + 1;
  }
  if (m.collection?.sensors.gps_endpoints) {
    for (const point of ["start", "end"] as const) {
      const v = s.endpoints?.[point];
      if (v && samples.length < 20000) samples.push(transform(v, "", point));
    }
  }
  samples.sort((a, b) => Number(a["elapsed_ms"]) - Number(b["elapsed_ms"]));
  const duration = Math.max(
      0,
      (samples[samples.length - 1]?.["elapsed_ms"] as number | undefined) ?? 0,
    ),
    start = s.steps.start_at
      ? Math.max(0, Date.parse(s.steps.start_at) - Date.parse(s.time_origin))
      : 0,
    end = s.steps.end_at
      ? Math.max(start, Date.parse(s.steps.end_at) - Date.parse(s.time_origin))
      : duration;
  return telemetrySchema.parse({
    schema_version: 2,
    execution_id: s.execution_id,
    time_origin: s.time_origin,
    capabilities,
    samples,
    steps: s.steps.total === null ? null : {
      count: s.steps.total,
      source: s.steps.source === "unavailable" ? "unknown" : s.steps.source,
      method: s.steps.method ?? "not_collected",
      version: s.steps.method_version ?? "not_collected",
      quality: s.steps.quality,
      start_ms: start,
      end_ms: end,
    },
    events: s.events.map(({ media_t_ms, ...event }) => ({
      ...event,
      ...(event.elapsed_ms !== undefined ? { elapsed_ms: event.elapsed_ms } : {}),
      ...(media_t_ms !== undefined && s.streams.some((stream) => stream.media_id === event.media_id && stream.sync === "monotonic")
        ? { media_t_ms } : {}),
    })),
    streams: s.streams.map(({ samples: _samples, gaps, ...rest }) => ({ ...rest,
      gaps: gaps.map(({ start_media_t_ms, end_media_t_ms, ...gap }) => ({ ...gap,
        ...(rest.sync === "monotonic" ? {
          start_media_t_ms: start_media_t_ms ?? gap.start_ms,
          end_media_t_ms: end_media_t_ms ?? gap.end_ms,
        } : {}),
      })),
    })),
    sync: s.streams.length > 0 && s.streams.every((stream) => stream.sync === "monotonic") ? "monotonic" : "unknown",
  });
}

