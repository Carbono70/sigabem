import { syntheticManifest } from "./navigation-fixture";
import type { Manifest } from "../lib/package/schema";
/** Contract provided by the user; only used in tests. */
export const diiVoice = {
  id: "dii", name: "Dii", locale: "pt-BR", engine: "piper-tts-1.3.0",
  model_revision: "38281189bdbc6a0346041925b56da6d71d6fba3d",
  model_sha256: "fb15a447ba7482b922e1d2fefea71c1031f760e72be24cce7794e26fe11d086b",
  config_sha256: "306998295ac96a449d43a19c8aad65b31e040341e15decbdf4aa68d88670ec84",
  license: "CC-BY-NC-ND-4.0", attribution: "TigreGotico Lda; distribuição OpenVoiceOS",
  source_url: "https://huggingface.co/OpenVoiceOS/pipertts_pt-BR_dii",
  use_restriction: "Uso não comercial; voz utilizada nesta fase de testes.",
};
export function bundleManifest(): Manifest {
  const m = syntheticManifest();
  m.instructions.forEach(i => { delete i.audio_id; });
  return { ...m, schema_version: 2, package_version: "0.6.2237-1",
    compatibility: { app_id: "sigabem", min_app_version: "0.6.0", required_features: ["map-info-v1", "recorded-audio-v1", "voice-info-v1"] },
    voice_info: { ...diiVoice }, map_info: { location: "Local sintético" },
  };
}

