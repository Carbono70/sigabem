declare const __APP_BUILD__: {
  id: string;
  built_at: string;
  git_sha: string | null;
  source: "build" | "dev";
} | undefined;

export type RunningBuild = {
  id: string;
  built_at: string | null;
  git_sha: string | null;
  source: "build" | "dev" | "unavailable";
};

/** Identifier embedded in the bundle that is actually running; no remote lookup. */
export const RUNNING_BUILD: RunningBuild =
  typeof __APP_BUILD__ !== "undefined" && __APP_BUILD__
    ? { ...__APP_BUILD__ }
    : { id: "identificador-indisponivel", built_at: null, git_sha: null, source: "unavailable" };

export type CreationBuild = { id: string; built_at: string | null; git_sha: string | null };

export function creationBuild(b: RunningBuild = RUNNING_BUILD): CreationBuild {
  return { id: b.id, built_at: b.built_at, git_sha: b.git_sha };
}

/** Never attributes the running build to a capture that did not record one. */
export function creationLabel(b: CreationBuild | undefined) {
  return b?.id ? `Criada na versão ${b.id}` : "Versão de criação não registrada";
}

export function diagnosticBuildMeta(created: CreationBuild | undefined, running: RunningBuild = RUNNING_BUILD) {
  return {
    running_build: running,
    running_build_origin: "embedded_bundle",
    execution_created_build: created ?? "nao_registrada",
  };
}

export function builtAtLabel(iso: string | null) {
  if (!iso) return "Data de geração não disponível";
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? "Data de geração não disponível" : d.toLocaleString("pt-BR");
}

