import { describe, expect, it, vi } from "vitest";
import { strToU8, zipSync } from "fflate";
import { APP_VERSION, checkCompatibility, compareAppVersions, safeVoiceSource } from "../lib/package/compatibility";
import { validateManifest } from "../lib/package/schema";
import { parsePackageFile, createMemoryStore, importPackage, sha256Hex, verifyStoredPackage } from "../lib/package/importer";
import { downloadRelease } from "../lib/package/repository";
import { createLocalMutationGuard } from "../lib/prototype";
import { resume, startSession } from "../lib/navigation";
import { bundleManifest } from "./bundle-fixture";
const json = (m: unknown) => strToU8(JSON.stringify(m));
const zip = (m: unknown) => zipSync({ "manifest.json": json(m) });
describe("bundle compatibility (app 0.25.0)", () => {
  it("accepts schema1 without contract and independent old bundle version", async () => {
    const m = bundleManifest(); m.schema_version = 1; m.package_version = "0.3"; delete m.compatibility; delete m.voice_info;
    expect(validateManifest(m).ok).toBe(true);
    expect((await parsePackageFile("old.json", json(m))).manifest.package_version).toBe("0.3");
  });
  it("accepts exact schema2 contract and independent 0.6.2237-1 bundle version", async () => {
    expect(APP_VERSION).toBe("0.25.0");
    const pkg = await parsePackageFile("new.zip", zip(bundleManifest()));
    expect(pkg.manifest.schema_version).toBe(2);
    expect(pkg.manifest.voice_info?.name).toBe("Dii");
    expect(pkg.manifest.package_version).toBe("0.6.2237-1");
  });
  it("validates an explicit contract even in schema1", () => {
    const m = bundleManifest(); m.schema_version = 1;
    expect(validateManifest(m).ok).toBe(true);
    expect(validateManifest({ ...m, compatibility: { ...m.compatibility, min_app_version: "0.26.0" } }).ok).toBe(false);
  });
  it.each([null, [], 2, "text", { required_features: [] }])("refuses malformed compatibility %j", compatibility => {
    expect(validateManifest({ ...bundleManifest(), compatibility }).ok).toBe(false);
  });
  it.each([null, {}, "map-info-v1", [null], [3], [[]], [""]])("refuses malformed feature lists %j", required_features => {
    expect(checkCompatibility({ ...bundleManifest(), compatibility: { app_id: "sigabem", min_app_version: "0.6.0", required_features } }).ok).toBe(false);
  });
  it.each(["0.6", "0.6.0-beta", "01.6.0", "x.y.z", 6, null])("refuses malformed minimum %j", min_app_version => {
    expect(checkCompatibility({ ...bundleManifest(), compatibility: { app_id: "sigabem", min_app_version, required_features: [] } }).ok).toBe(false);
  });
  it("rejects a future numeric minimum", () => {
    const m = bundleManifest(); if (!m.compatibility) throw new Error("Missing fixture contract");
    m.compatibility.min_app_version = "0.26.0";
    const result = checkCompatibility(m);
    expect(result.ok).toBe(false);
    if (result.ok) throw new Error("Future minimum accepted");
    expect(result.requiredVersion).toBe("0.26.0");
  });
  it("compares 10 vs 2 numerically, including minor and patch components", () => {
    expect(compareAppVersions("10.0.0", "2.0.0")).toBe(1);
    expect(compareAppVersions("0.10.0", "0.2.0")).toBe(1);
    expect(compareAppVersions("0.6.10", "0.6.2")).toBe(1);
    expect(compareAppVersions("2.0.0", "10.0.0")).toBe(-1);
  });
  it("refuses unknown required feature", () => {
    expect(checkCompatibility({ ...bundleManifest(), compatibility: { app_id: "sigabem", min_app_version: "0.6.0", required_features: ["unknown-feature"] } }).ok).toBe(false);
  });
  it("refuses another app_id", () => {
    expect(checkCompatibility({ ...bundleManifest(), compatibility: { app_id: "other", min_app_version: "0.6.0", required_features: [] } }).ok).toBe(false);
  });
  it.each([undefined, null, [], { name: "Dii" }])("schema2 requires complete voice metadata %j", voice_info => {
    expect(validateManifest({ ...bundleManifest(), voice_info }).ok).toBe(false);
  });
  it.each(["id", "name", "locale", "engine", "model_revision", "model_sha256", "config_sha256", "license", "attribution", "source_url", "use_restriction"])('rejects malformed voice field %s', key => {
    const m = bundleManifest(); expect(validateManifest({ ...m, voice_info: { ...m.voice_info, [key]: 2 } }).ok).toBe(false);
  });
  it("rejects invalid voice hashes and unsafe source URLs", () => {
    const m = bundleManifest();
    expect(validateManifest({ ...m, voice_info: { ...m.voice_info, model_sha256: "bad" } }).ok).toBe(false);
    for (const source_url of ["http://example.test", "javascript:alert(1)", "https://user:pass@example.test", "https://example.test/#secret"]) {
      expect(safeVoiceSource(source_url)).toBe(false);
      expect(validateManifest({ ...m, voice_info: { ...m.voice_info, source_url } }).ok).toBe(false);
    }
  });
  it("refuses future schema and missing schema2 compatibility", () => {
    expect(validateManifest({ ...bundleManifest(), schema_version: 3 }).ok).toBe(false);
    const m = bundleManifest(); delete m.compatibility;
    expect(validateManifest(m).ok).toBe(false);
  });
  it("preserves optional extras without declaring incompatibility", () => {
    const m = bundleManifest();
    expect(validateManifest({ ...m, future_optional: { arbitrary: true }, compatibility: { ...m.compatibility, optional: ["future"] }, voice_info: { ...m.voice_info, optional: {} } }).ok).toBe(true);
  });
  it.each([null, [], 3, { ...bundleManifest(), routes: {} }, { ...bundleManifest(), instructions: [null] }])("malformed containers never crash validation %j", m => {
    expect(validateManifest(m).ok).toBe(false);
  });
  it("ZIP/JSON rejection preserves active and previous", async () => {
    const store = createMemoryStore(); const old = await parsePackageFile("old.json",json(bundleManifest())); await store.commit(old);
    for (const [name,data] of [["future.zip",zip({ ...bundleManifest(), schema_version: 9 })], ["future.json",json({ ...bundleManifest(), schema_version: 9 })]] as const) {
      await expect(importPackage(store,name,data,{ navigationActive: false })).rejects.toThrow(/não é compatível/);
    }
    expect(await store.getActive()).toBe(old); expect(await store.getPrevious()).toBeNull();
  });
  it("repository ZIP refusal runs before session ending consent", async () => {
    const bytes = zip({ ...bundleManifest(), schema_version: 3 });
    const release = { package_id: "synthetic-regression", package_version: "0.6.2237-1", release_sequence: 2, map_name: "synthetic", publication_status: "lab", description: "", url: "https://repository.example.test/zip", bytes: bytes.length, sha256: await sha256Hex(bytes) };
    const confirm = vi.fn(), end = vi.fn(), commit = vi.fn();
    await expect(createLocalMutationGuard().run(() => downloadRelease(release,"source",{ fetcher: async () => new Response(bytes) }),() => true,confirm,end,commit)).rejects.toThrow(/não é compatível/);
    expect(confirm).not.toHaveBeenCalled(); expect(end).not.toHaveBeenCalled(); expect(commit).not.toHaveBeenCalled();
  });
  it("stored restoration validation rejects before consent, preserving session", async () => {
    const m = bundleManifest(); const session = startSession(m,"grouped");
    const p = await parsePackageFile("good.json",json(m)); Object.assign(p.manifest, { schema_version: 3 });
    const confirm = vi.fn(), end = vi.fn(), commit = vi.fn();
    await expect(createLocalMutationGuard().run(async () => { await verifyStoredPackage(p); return p; },() => true,confirm,end,commit)).rejects.toThrow(/não é compatível/);
    expect(confirm).not.toHaveBeenCalled(); expect(end).not.toHaveBeenCalled(); expect(commit).not.toHaveBeenCalled(); expect(session.confirmedIndex).toBe(-1);
  });
  it("start and resume refuse incompatible manifests without replacing the current session", () => {
    const m = bundleManifest(); const s = startSession(m,"grouped"); const bad = { ...m, compatibility: { ...m.compatibility, min_app_version: "10.0.0" } } as typeof m;
    expect(() => startSession(bad,"grouped",s)).toThrow(/não é compatível/);
    expect(resume(s,bad).ok).toBe(false); expect(s.confirmedIndex).toBe(-1);
    expect(startSession(m,"grouped",s)).toBe(s);
  });
});
