import { DEFAULT_ROUTE_PREFERENCES, readRoutePreferences, type RoutePreferences } from "./route-preferences";

/** Local preferences (pure). outputMode chooses imported recordings vs the user's own screen reader. */
export type FontScale = 100 | 125 | 150 | 200;
export type OutputMode = "app_audio" | "screen_reader";
export interface Prefs {
  fontScale: FontScale;
  highContrast: boolean;
  outputMode: OutputMode;
  audioChoiceMade: boolean;
  detailMode: "trecho" | "detalhado";
  routePreferences: RoutePreferences;
  routePreferencesCompleted: boolean;
}
export const DEFAULT_PREFS: Prefs = {
  fontScale: 100, highContrast: false, outputMode: "app_audio", audioChoiceMade: false, detailMode: "trecho",
  routePreferences: DEFAULT_ROUTE_PREFERENCES, routePreferencesCompleted: false,
};

export function parsePrefs(raw: string | null): Prefs {
  let o: Record<string, unknown> = {};
  try { const v = JSON.parse(raw ?? "{}"); if (v && typeof v === "object" && !Array.isArray(v)) o = v; } catch { /* ignore */ }
  const fontScale = [100, 125, 150, 200].includes(o["fontScale"] as number) ? (o["fontScale"] as FontScale) : 100;
  const outputMode: OutputMode = o["outputMode"] === "screen_reader" || o["outputMode"] === "app_audio"
    ? o["outputMode"] : o["screenReaderMode"] === true ? "screen_reader" : "app_audio";
  const legacyChoice = o["outputMode"] === "screen_reader" || o["outputMode"] === "app_audio" || typeof o["screenReaderMode"] === "boolean";
  const savedRoute = readRoutePreferences(o["routePreferences"]);
  return {
    fontScale,
    highContrast: o["highContrast"] === true,
    outputMode,
    audioChoiceMade: typeof o["audioChoiceMade"] === "boolean" ? o["audioChoiceMade"] : legacyChoice,
    detailMode: o["detailMode"] === "detalhado" ? "detalhado" : "trecho",
    routePreferences: savedRoute.preferences,
    routePreferencesCompleted: o["routePreferencesCompleted"] === true && savedRoute.valid,
  };
}

/** Recorded playback is allowed only in app-audio mode; never in screen-reader mode. */
/** Imported overview recording for a route, only when recordings are allowed. Never fetched externally. */
export function playableOverview(p: Prefs, route: { overview_audio_id?: string | null }, audio: Record<string, Blob> | undefined): Blob | undefined {
  if (p.outputMode !== "app_audio" || !route.overview_audio_id) return undefined;
  return audio?.[route.overview_audio_id];
}

export const recordedAudioAllowed = (p: Prefs) => p.outputMode === "app_audio";

