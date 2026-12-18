/** Browser-safe contract checks. Independent of schema/importer to avoid cycles. */
export const APP_VERSION = "0.25.0";
export const APP_ID = "sigabem";
export const REQUIRED_FEATURES = ["recorded-interface-test-v1", "screen-reader-text-v1", "departure-preparation-coverage-v1", "producer-access-choices-v1", "map-info-v1", "recorded-audio-v1", "voice-info-v1", "mp3-audio-v1", "large-package-v1", "locality-navigation-v1", "locality-units-v1", "locality-roles-v1", "navigation-texts-v1", "guidance-transitions-v1", "recorded-audio-playlists-v1", "producer-route-ranking-v1", "navigation-phase-timing-v1"] as const;
// 0.17.0 rejects recorded-audio-playlists-v1 as unknown and any min_app_version above it.
export interface Compatibility { app_id: string; min_app_version: string; required_features: string[]; [key: string]: unknown }
export interface VoiceInfo {
  id: string; name: string; locale: string; engine: string; model_revision: string;
  model_sha256: string; config_sha256: string; license: string; attribution: string;
  source_url: string; use_restriction: string; [key: string]: unknown;
}
export const INCOMPATIBLE_BUNDLE = "Este mapa não é compatível com esta versão do SigaBem.";
export function hasModernFeature(input: { compatibility?: Compatibility }, feature: string): boolean {
  const c = input['compatibility'];
  return !!c && c['required_features'].includes(feature) && compareAppVersions(c['min_app_version'], "0.10.0") !== null && compareAppVersions(c['min_app_version'], "0.10.0") !== -1;
}
const record = (v: unknown): v is Record<string, unknown> => typeof v === "object" && v !== null && !Array.isArray(v);
const text = (v: unknown): v is string => typeof v === "string" && v.trim().length > 0;
/** Exact numeric x.y.z, without suffixes, signs or leading zeroes. */
export function strictVersion(v: unknown): v is string {
  return typeof v === "string" && /^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)$/.test(v);
}
export function compareAppVersions(a: string, b: string): number | null {
  if (!strictVersion(a) || !strictVersion(b)) return null;
  const x = a.split(".").map(BigInt), y = b.split(".").map(BigInt);
  for (let i = 0; i < 3; i++) {
    const left = x[i], right = y[i];
    if (left !== undefined && right !== undefined && left !== right) return left < right ? -1 : 1;
  }
  return 0;
}
export function safeVoiceSource(v: unknown): v is string {
  if (!text(v)) return false;
  try { const u = new URL(v); return u.protocol === "https:" && !!u.hostname && !u.username && !u.password && !u.hash; } catch { return false; }
}
export function voiceInfoErrors(v: unknown): string[] {
  if (!record(v)) return ["voice_info deve ser objeto válido."];
  const errors: string[] = [];
  for (const key of ["id", "name", "locale", "engine", "model_revision", "model_sha256", "config_sha256", "license", "attribution", "source_url", "use_restriction"]) {
    if (!text(v[key])) errors.push(`voice_info.${key} deve ser texto não vazio.`);
  }
  for (const key of ["model_sha256", "config_sha256"]) {
    if (typeof v[key] !== "string" || !/^[a-f0-9]{64}$/i.test(v[key])) errors.push(`voice_info.${key} deve ser SHA256 válido.`);
  }
  if (!safeVoiceSource(v["source_url"])) errors.push("voice_info.source_url deve ser HTTPS seguro, sem credenciais ou fragmento.");
  return errors;
}
export const SCREEN_READER_TEXT_FEATURE = "screen-reader-text-v1";
export function isScreenReaderText(input: unknown): boolean {
  if (!record(input) || input["schema_version"] !== 2 || input["audio_mode"] !== "screen_reader" || !record(input["compatibility"])) return false;
  const c = input["compatibility"];
  return Array.isArray(c["required_features"]) && c["required_features"].includes(SCREEN_READER_TEXT_FEATURE) && typeof c["min_app_version"] === "string" && compareAppVersions(c["min_app_version"], "0.23.0") !== null && compareAppVersions(c["min_app_version"], "0.23.0")! >= 0;
}
export const RECORDED_INTERFACE_TEST_FEATURE = 'recorded-interface-test-v1';
export function isRecordedInterfaceTest(input: unknown): boolean {
  if (!record(input) || input['schema_version'] !== 2 || input['publication_status'] !== 'interface_test' || !record(input['compatibility']) || !Array.isArray(input['audio']) || !input['audio'].length || isScreenReaderText(input)) return false;
  const c = input['compatibility'];
  return Array.isArray(c['required_features']) && c['required_features'].includes(RECORDED_INTERFACE_TEST_FEATURE) && typeof c['min_app_version'] === 'string' && compareAppVersions(c['min_app_version'],'0.25.0') !== null && compareAppVersions(c['min_app_version'],'0.25.0')! >= 0;
}
export type CompatibilityResult = { ok: true } | { ok: false; reasons: string[]; requiredVersion?: string; message: string };
export function checkCompatibility(input: unknown, options: { compatibilityOnly?: boolean } = {}): CompatibilityResult {
  const reasons: string[] = [];
  let requiredVersion: string | undefined;
  if (!record(input)) reasons.push("O conteúdo deve ser objeto JSON.");
  else {
    if (input["schema_version"] !== 1 && input["schema_version"] !== 2) reasons.push("Versão de esquema não suportada; este aplicativo aceita 1 e 2.");
    const c = input["compatibility"];
    if (input["schema_version"] === 2 || c !== undefined) {
      if (!record(c)) reasons.push("compatibility deve ser objeto válido.");
      else {
        if (c["app_id"] !== APP_ID) reasons.push("compatibility.app_id deve identificar sigabem.");
        if (!strictVersion(c["min_app_version"])) reasons.push("compatibility.min_app_version deve ser versão numérica x.y.z válida.");
        else {
          requiredVersion = c["min_app_version"];
          if (compareAppVersions(APP_VERSION, requiredVersion) === -1) reasons.push("O mapa exige uma versão mais recente do aplicativo.");
        }
        if (c["max_app_version"] !== undefined) {
          if (!strictVersion(c["max_app_version"])) reasons.push("compatibility.max_app_version deve ser versão numérica x.y.z válida.");
          else if (compareAppVersions(APP_VERSION,c["max_app_version"]) === 1) reasons.push("O mapa exige uma versão anterior do aplicativo.");
          if (strictVersion(c["min_app_version"]) && strictVersion(c["max_app_version"]) && compareAppVersions(c["min_app_version"], c["max_app_version"]) === 1) reasons.push("Intervalo de compatibilidade inválido.");
        }
        if (!Array.isArray(c["required_features"]) || !c["required_features"].every(text)) reasons.push("compatibility.required_features deve ser lista de textos não vazios.");
        else for (const f of c["required_features"]) if (!(REQUIRED_FEATURES as readonly string[]).includes(f)) reasons.push(`Recurso obrigatório desconhecido: ${f}.`);
      }
    }
    if (!options.compatibilityOnly) {
      if (record(c) && Array.isArray(c['required_features']) && c['required_features'].includes(RECORDED_INTERFACE_TEST_FEATURE) && !isRecordedInterfaceTest(input)) reasons.push('Ensaio com áudio exige pacote gravado, interface_test e versão mínima 0.25.0.');
      const declared = record(c) && Array.isArray(c["required_features"]) && c["required_features"].includes(SCREEN_READER_TEXT_FEATURE);
      if ((declared || input["audio_mode"] === "screen_reader") && !isScreenReaderText(input)) reasons.push("Pacote para leitor de tela exige screen-reader-text-v1, audio_mode screen_reader e min_app_version >=0.23.0.");
      if (!isScreenReaderText(input) && (input["schema_version"] === 2 || input["voice_info"] !== undefined)) reasons.push(...voiceInfoErrors(input["voice_info"]));
    }
  }
  if (!reasons.length) return { ok: true };
  return { ok: false, reasons, ...(requiredVersion ? { requiredVersion } : {}), message: `${INCOMPATIBLE_BUNDLE} ${reasons.join(" ")} Versão do aplicativo: ${APP_VERSION}.${requiredVersion ? ` Versão requerida: ${requiredVersion}.` : ""} Atualize o aplicativo ou escolha outro mapa.` };
}

