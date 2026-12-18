import { describe, expect, it } from "vitest";
import "fake-indexeddb/auto";
import { createBuildInfo } from "../../build-info.config";
import { RUNNING_BUILD, creationBuild, creationLabel, diagnosticBuildMeta } from "@/lib/build-info";

describe("build identifier", () => {
  it("freezes the given build time into the identifier, not page-open time", () => {
    const b = createBuildInfo("build", new Date("2026-11-07T13:50:12.345Z"));
    expect(b.built_at).toBe("2026-11-07T13:50:12.345Z");
    expect(b.id.startsWith("20261107-135012Z-")).toBe(true);
    expect(b.source).toBe("build");
    expect(b.id.endsWith(b.git_sha ?? "sem-git")).toBe(true);
  });
  it("marks dev-server builds explicitly", () => {
    expect(createBuildInfo("serve", new Date("2026-11-07T00:00:00Z")).id.endsWith("-dev")).toBe(true);
  });
  it("uses an explicit fallback when nothing was embedded", () => {
    expect(RUNNING_BUILD).toEqual({ id: "identificador-indisponivel", built_at: null, git_sha: null, source: "unavailable" });
  });
  it("history without a recorded build is never attributed to the running build", () => {
    expect(creationLabel(undefined)).toBe("Versão de criação não registrada");
    expect(diagnosticBuildMeta(undefined).execution_created_build).toBe("nao_registrada");
    const created = creationBuild({ id: "X", built_at: "2026-01-01T00:00:00Z", git_sha: "abc1234", source: "build" });
    expect(diagnosticBuildMeta(created).execution_created_build).toEqual({ id: "X", built_at: "2026-01-01T00:00:00Z", git_sha: "abc1234" });
    expect(diagnosticBuildMeta(created).running_build_origin).toBe("embedded_bundle");
  });
});

