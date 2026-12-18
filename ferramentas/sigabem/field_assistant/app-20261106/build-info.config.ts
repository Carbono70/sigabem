import { execSync } from "node:child_process";
import type { Plugin } from "vite";

export type BuildInfo = {
  id: string;
  built_at: string;
  git_sha: string | null;
  source: "build" | "dev";
};

function gitSha(): string | null {
  try {
    const sha = execSync("git rev-parse --short=12 HEAD", { stdio: ["ignore", "pipe", "ignore"] }).toString().trim();
    return /^[0-9a-f]{7,40}$/.test(sha) ? sha : null;
  } catch {
    return null;
  }
}

/** Freezes one identifier per build/dev-server start; never computed at page open. */
export function createBuildInfo(command: "build" | "serve", now = new Date()): BuildInfo {
  const built_at = now.toISOString();
  const stamp = built_at.replace(/[-:]/g, "").replace(/\.\d+Z$/, "Z").replace("T", "-");
  const git_sha = gitSha();
  const source = command === "build" ? "build" : "dev";
  return { id: `${stamp}-${git_sha ?? "sem-git"}${source === "dev" ? "-dev" : ""}`, built_at, git_sha, source };
}

export function buildInfoPlugin(): Plugin {
  return {
    name: "app-build-info",
    config(_, env) {
      return { define: { __APP_BUILD__: JSON.stringify(createBuildInfo(env.command)) } };
    },
  };
}

