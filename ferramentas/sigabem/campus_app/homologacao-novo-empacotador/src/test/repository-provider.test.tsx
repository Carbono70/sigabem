import { act, render, waitFor, cleanup } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { AppStateProvider, useApp } from "../lib/app-state";
import { createMemoryStore, parsePackageFile, sha256Hex } from "../lib/package/importer";
import { syntheticManifest, syntheticZip } from "./navigation-fixture";
import { bundleManifest } from "./bundle-fixture";
import { strToU8, zipSync } from "fflate";
import { startSession } from "../lib/navigation";
import type { MapRelease } from "../lib/package/repository";
import { Blob as NodeBlob } from "node:buffer";
import { DEFAULT_PREFS } from "../lib/prefs";

const state = vi.hoisted(() => ({ store: null as ReturnType<typeof createMemoryStore> | null, listener: undefined as ((event: string, session: { access_token: string } | null) => void) | undefined }));
vi.mock("../lib/repository-config", () => ({ MAP_CATALOG_URL: "sigabem-private-distribution-v1", DISTRIBUTION_CLOUD_URL: "https://repository.example.test", DISTRIBUTION_PUBLISHABLE_KEY: "mock-publishable" }));
vi.mock("../integrations/homologation/client", () => ({ supabase: { auth: {
  onAuthStateChange: (listener: typeof state.listener) => { state.listener = listener; queueMicrotask(() => listener?.("SIGNED_IN", { access_token: "mock-token" })); return { data: { subscription: { unsubscribe() {} } } }; },
  signOut: async () => state.listener?.("SIGNED_OUT", null),
} } }));
vi.mock("../lib/package/idb-store", () => ({ createIdbStore: () => state.store }));
let app: ReturnType<typeof useApp> | undefined;
function Probe() { app = useApp(); return null; }
beforeEach(() => { localStorage.setItem("ca.prefs", JSON.stringify({ ...DEFAULT_PREFS, routePreferencesCompleted: true })); });
afterEach(() => { cleanup(); vi.unstubAllGlobals(); localStorage.clear(); app = undefined; });
function current() { if (!app) throw new Error("provider missing"); return app; }
describe("repository provider safety", () => {
  it("reopening incompatible active keeps stored slots and session, allows restoration recovery", async () => {
    const p = await parsePackageFile("previous.json",strToU8(JSON.stringify(bundleManifest())));
    const s = startSession(p.manifest,"grouped"); localStorage.setItem("ca.session",JSON.stringify(s));
    const bad = { ...p, manifest: { ...p.manifest, compatibility: { app_id: "other", min_app_version: "0.6.0", required_features: [] } } };
    state.store = createMemoryStore(); await state.store.commit(p); await state.store.commit(bad);
    vi.stubGlobal("fetch", async () => Response.json(true));
    render(<AppStateProvider><Probe /></AppStateProvider>);
    await waitFor(() => expect(current().ready).toBe(true));
    expect(current().pkg).toBeNull(); expect(current().previous).toBe(p); expect(current().hasPrevious).toBe(true);
    expect(current().packageError).toMatch(/não é compatível/);
    expect(current().session?.confirmedIndex).toBe(-1);
    expect(await state.store.getActive()).toBe(bad); expect(localStorage.getItem("ca.session")).toBe(JSON.stringify(s));
    expect(() => current().beginSession("grouped")).toThrow(/Importe o mapa/);
    act(() => current().setSession(null));
    await act(async () => current().restorePrevious());
    expect(current().pkg).toBe(p); expect(await state.store.getActive()).toBe(p);
  });
  it("incompatible import and restore refuse before consent and preserve the running session", async () => {
    const p = await parsePackageFile("current.json",strToU8(JSON.stringify(bundleManifest())));
    const bad = { ...p, manifest: { ...p.manifest, compatibility: { app_id: "other", min_app_version: "0.6.0", required_features: [] } } };
    state.store = createMemoryStore(); await state.store.commit(bad); await state.store.commit(p);
    vi.stubGlobal("fetch", async () => Response.json(true));
    const view = render(<AppStateProvider><Probe /></AppStateProvider>);
    await waitFor(() => expect(current().ready).toBe(true));
    act(() => current().beginSession("grouped")); const session = current().session;
    const bytes = zipSync({"manifest.json":strToU8(JSON.stringify(bad.manifest))});
    await act(async () => { await expect(current().importFile({name:"bad.zip",size:bytes.length,arrayBuffer:async () => bytes.buffer} as File)).rejects.toThrow(/não é compatível/); });
    await act(async () => { await expect(current().restorePrevious()).rejects.toThrow(/não é compatível/); });
    expect(current().session).toBe(session); expect(current().pkg).toBe(p);
    expect(await state.store.getActive()).toBe(p); expect(await state.store.getPrevious()).toBe(bad);
    expect(view.queryByRole("alertdialog")).toBeNull();
  });
  it("keep-current sends no ZIP request and preserves package/session; checks deduplicate", async () => {
    vi.stubGlobal("Blob", NodeBlob);
    const bytes = await syntheticZip(); const old = await parsePackageFile("old.zip", bytes);
    state.store = createMemoryStore(); await state.store.commit(old);
    const release: MapRelease = { package_id: old.manifest.package_id, map_name: "synthetic", package_version: "8", release_sequence: 1, url: "https://repository.example.test/new.zip", bytes: bytes.length, sha256: await sha256Hex(bytes), publication_status: "lab", description: "" };
    const fetcher = vi.fn<typeof fetch>(async url => String(url).includes("/rpc/can_read_distribution") ? Response.json(true) : Response.json([{ ...release, object_path: "packages/synthetic/new.zip" }]));
    vi.stubGlobal("fetch", fetcher);
    render(<AppStateProvider><Probe /></AppStateProvider>);
    await waitFor(() => expect(current().ready).toBe(true));
    await waitFor(() => expect(current().catalogState).toBe("ready"));
    act(() => current().beginSession("grouped")); const session = current().session;
    act(() => current().keepCurrentMap());
    expect(current().session).toBe(session); expect(await state.store.getActive()).toBe(old); expect(await state.store.getPrevious()).toBeNull();
    await act(async () => { await Promise.all([current().checkUpdates(), current().checkUpdates(), current().checkUpdates(true)]); });
    expect(fetcher).toHaveBeenCalledTimes(2);
    expect(fetcher.mock.calls.every(([url]) => String(url).startsWith("https://repository.example.test/rest/v1/"))).toBe(true);
    await act(async () => current().signOutRepository());
    expect(current().catalog).toBeNull(); expect(current().repositoryAuth).toBe("signed-out");
    expect(current().session).toBe(session); expect(await state.store.getActive()).toBe(old);
    await act(async () => current().checkUpdates(true)); expect(fetcher).toHaveBeenCalledTimes(2);
  });
  it("blocks a preference-incompatible start in the provider before changing session state", async () => {
    const m = syntheticZipManifestWithStairs();
    const p = await parsePackageFile("preferences.json", strToU8(JSON.stringify(m)));
    state.store = createMemoryStore(); await state.store.commit(p);
    localStorage.setItem("ca.prefs", JSON.stringify({ ...DEFAULT_PREFS, routePreferencesCompleted: true, routePreferences: { conditions: { tactile_discontinuity: "no_preference", stairs_or_steps: "must_avoid", ramps: "no_preference", vehicles: "no_preference" }, distance: "other_preferences" } }));
    vi.stubGlobal("fetch", async () => Response.json(true));
    render(<AppStateProvider><Probe /></AppStateProvider>);
    await waitFor(() => expect(current().ready).toBe(true));
    expect(() => current().beginSession("grouped")).toThrow(/não atende às suas exigências/);
    expect(current().session).toBeNull();
  });
  it("requires completed preferences for new starts but never blocks the same pinned session", async () => {
    const m = syntheticZipManifestWithStairs();
    const p = await parsePackageFile("preferences-resume.json", strToU8(JSON.stringify(m)));
    const pinned = startSession(m, "grouped");
    localStorage.setItem("ca.session", JSON.stringify(pinned));
    localStorage.setItem("ca.prefs", JSON.stringify({ ...DEFAULT_PREFS, routePreferencesCompleted: true, routePreferences: { conditions: { tactile_discontinuity: "no_preference", stairs_or_steps: "must_avoid", ramps: "no_preference", vehicles: "no_preference" }, distance: "other_preferences" } }));
    state.store = createMemoryStore(); await state.store.commit(p);
    vi.stubGlobal("fetch", async () => Response.json(true));
    render(<AppStateProvider><Probe /></AppStateProvider>);
    await waitFor(() => expect(current().ready).toBe(true));
    act(() => current().beginSession("grouped"));
    expect(current().session).toMatchObject({ id: pinned.id, routeId: "grouped", packageVersion: "7", confirmedIndex: -1 });
    act(() => current().setSession(null));
    localStorage.setItem("ca.prefs", JSON.stringify(DEFAULT_PREFS));
    await act(async () => { current().setPrefs(DEFAULT_PREFS); await Promise.resolve(); });
    expect(() => current().beginSession("grouped")).toThrow(/Salve as preferências/);
    expect(current().session).toBeNull();
  });
});

function syntheticZipManifestWithStairs() {
  const m = syntheticManifest();
  m.routes = [m.routes[0]!];
  m.instructions.forEach(instruction => { delete instruction.audio_id; });
  m.segments = [{ id: "stairs", escada: true }];
  m.routes[0]!.segment_ids = ["stairs"];
  return m;
}
