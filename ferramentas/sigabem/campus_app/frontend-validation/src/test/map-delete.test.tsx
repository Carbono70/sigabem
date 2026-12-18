import { IDBFactory, IDBObjectStore } from "fake-indexeddb";
import { act, cleanup, render, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { strToU8 } from "fflate";
import { createIdbStore } from "../lib/package/idb-store";
import { parsePackageFile, type StoredPackage } from "../lib/package/importer";
import { installedKey } from "../lib/package/library";
import { startSession } from "../lib/navigation";
import { AppStateProvider, useApp } from "../lib/app-state";
import { bundleManifest } from "./bundle-fixture";

vi.mock("../integrations/supabase/client", () => ({ supabase: { auth: { onAuthStateChange: () => ({ data: { subscription: { unsubscribe() {} } } }), signOut: async () => {} } } }));
// Fictitious fixtures only.
const make = (id: string) => parsePackageFile(`${id}.json`, strToU8(JSON.stringify({ ...bundleManifest(), package_id: id })));
beforeEach(() => vi.stubGlobal("indexedDB", new IDBFactory()));
afterEach(() => { cleanup(); vi.unstubAllGlobals(); localStorage.clear(); app = undefined; });
let app: ReturnType<typeof useApp> | undefined;
function Probe() { app = useApp(); return null; }
const cur = () => { if (!app) throw new Error("provider"); return app; };
async function seed(): Promise<[StoredPackage, StoredPackage, StoredPackage]> {
  const s = createIdbStore(); const a = await make("ficticio-a"), b = await make("ficticio-b"), c = await make("ficticio-c");
  await s.commit(a); await s.commit(b); await s.commit(c); return [a, b, c]; // a inactive, b previous, c active
}
async function mount() { render(<AppStateProvider><Probe /></AppStateProvider>); await waitFor(() => expect(cur().ready).toBe(true)); }
async function answer(choice: boolean) { await waitFor(() => expect(document.querySelector('[role="alertdialog"]')).not.toBeNull()); const name = choice ? /^Apagar mapa/ : /^Cancelar$/; const btn = [...document.querySelectorAll("button")].find(x => name.test(x.textContent ?? "")); act(() => btn!.click()); }

describe("store removal transaction", () => {
  it("removes payload/metadata and only the exactly matching slot; reopening does not resurrect", async () => {
    const [a, b, c] = await seed(); const s = createIdbStore();
    await s.removeInstalled!(installedKey(c));
    expect(await s.getActive()).toBeNull(); expect((await s.getPrevious())?.manifest.package_id).toBe("ficticio-b");
    await s.removeInstalled!(installedKey(b)); expect(await s.getPrevious()).toBeNull();
    const reopened = createIdbStore();
    expect((await reopened.listInstalled!()).map(m => m.packageId)).toEqual(["ficticio-a"]);
    expect(await reopened.getInstalled!(installedKey(c))).toBeNull(); expect(await reopened.getActive()).toBeNull();
    expect(await reopened.getInstalled!(installedKey(a))).not.toBeNull();
  });
  it("unknown key aborts without deleting anything", async () => {
    await seed(); const s = createIdbStore();
    await expect(s.removeInstalled!('["nada","0","x"]')).rejects.toThrow(/não encontrado/);
    expect(await s.listInstalled!()).toHaveLength(3); expect(await s.getActive()).not.toBeNull();
  });
});

describe("provider deletion", () => {
  it("cancel preserves maps, slots and session", async () => {
    const [, , c] = await seed(); localStorage.setItem("ca.session", JSON.stringify(startSession(c.manifest, "grouped")));
    await mount(); const before = localStorage.getItem("ca.session");
    let done!: Promise<boolean>; act(() => { done = cur().deleteInstalled(installedKey(c)); });
    await answer(false); expect(await done).toBe(false);
    expect(cur().installedMaps).toHaveLength(3); expect(cur().pkg?.manifest.package_id).toBe("ficticio-c"); expect(localStorage.getItem("ca.session")).toBe(before);
  });
  it("deleting active linked map warns about ending, then clears session after commit", async () => {
    const [, , c] = await seed(); localStorage.setItem("ca.session", JSON.stringify(startSession(c.manifest, "grouped")));
    await mount();
    let done!: Promise<boolean>; act(() => { done = cur().deleteInstalled(installedKey(c)); });
    await waitFor(() => expect(document.body.textContent).toMatch(/trajeto em andamento com este mapa será encerrado/));
    expect(document.body.textContent).toMatch(/importá-lo novamente/); expect(document.body.textContent).toMatch(/versão 0\.6\.2237-1/);
    expect(() => cur().beginSession("grouped")).toThrow(/Aguarde/);
    await answer(true); expect(await done).toBe(true);
    await waitFor(() => expect(cur().installedMaps).toHaveLength(2)); expect(cur().session).toBeNull(); expect(localStorage.getItem("ca.session")).toBeNull(); expect(cur().pkg).toBeNull();
    expect(cur().installedMaps.map(m => m.packageId).sort()).toEqual(["ficticio-a", "ficticio-b"]);
  });
  it("deleting an inactive map keeps the other map's session and active slot", async () => {
    const [a, , c] = await seed(); const s = JSON.stringify(startSession(c.manifest, "grouped")); localStorage.setItem("ca.session", s);
    await mount();
    let done!: Promise<boolean>; act(() => { done = cur().deleteInstalled(installedKey(a)); });
    await waitFor(() => expect(document.body.textContent).toMatch(/Apagar mapa deste aparelho/));
    expect(document.body.textContent).not.toMatch(/será encerrado/);
    await answer(true); expect(await done).toBe(true);
    await waitFor(() => expect(cur().installedMaps).toHaveLength(2)); expect(localStorage.getItem("ca.session")).toBe(s); expect(cur().pkg?.manifest.package_id).toBe("ficticio-c");
  });
  it("commit failure preserves map and session", async () => {
    const [, , c] = await seed(); const s = JSON.stringify(startSession(c.manifest, "grouped")); localStorage.setItem("ca.session", s);
    await mount();
    const realOpen = indexedDB.open.bind(indexedDB); let n = 0;
    vi.spyOn(indexedDB, "open").mockImplementation((...args: Parameters<IDBFactory["open"]>) => { n++; if (n === 2) throw new Error("falha simulada"); return realOpen(...args); });
    let done!: Promise<boolean>; act(() => { done = cur().deleteInstalled(installedKey(c)); });
    await answer(true); await expect(done).rejects.toThrow(/falha simulada/);
    expect(localStorage.getItem("ca.session")).toBe(s); expect(cur().session).not.toBeNull();
    vi.restoreAllMocks();
    expect((await createIdbStore().getActive())?.manifest.package_id).toBe("ficticio-c");
  });
});

describe("legacy aliases and real transaction abort", () => {
  const legacy = async (id: string, at: string) => { const p = await make(id); delete (p as Partial<StoredPackage>).sourceSha256; return { ...p, importedAt: at }; };
  async function seedV1(active: StoredPackage, previous: StoredPackage) {
    const db = await new Promise<IDBDatabase>((res, rej) => { const r = indexedDB.open("campus-acessivel", 1); r.onupgradeneeded = () => r.result.createObjectStore("slots"); r.onsuccess = () => res(r.result); r.onerror = () => rej(r.error); });
    await new Promise<void>((res, rej) => { const t = db.transaction("slots", "readwrite"); t.objectStore("slots").put(active, "active"); t.objectStore("slots").put(previous, "previous"); t.oncomplete = () => res(); t.onerror = () => rej(t.error); });
    db.close();
  }
  it("v1 unhashed previous restored creates alias; deleting removes every exact alias and slot, keeps other map, no resurrection", async () => {
    const a = await legacy("ficticio-a", "2020-01-01T00:00:00.000Z"), b = await legacy("ficticio-b", "2020-01-02T00:00:00.000Z");
    await seedV1(a, b);
    const s = createIdbStore(); await s.restorePrevious(); // b becomes active under an alias key, a goes to previous
    const rows = await s.listInstalled!(); expect(rows.filter(r => r.packageId === "ficticio-b")).toHaveLength(2);
    const bKey = rows.find(r => r.packageId === "ficticio-b" && r.key.includes("legacy:previous"))!.key;
    await s.removeInstalled!(bKey);
    const re = createIdbStore();
    expect((await re.listInstalled!()).length).toBeGreaterThan(0);
    expect((await re.listInstalled!()).some(r => r.packageId === "ficticio-b")).toBe(false);
    expect(await re.getActive()).toBeNull(); expect((await re.getPrevious())?.manifest.package_id).toBe("ficticio-a");
  });
  it("same id/version but different unhashed payload is not treated as alias", async () => {
    const a = await legacy("ficticio-a", "2020-01-01T00:00:00.000Z"); const other = { ...a, importedAt: "2021-01-01T00:00:00.000Z" };
    await seedV1(a, other); const s = createIdbStore();
    const key = (await s.listInstalled!()).find(r => r.key.includes("legacy:active"))!.key;
    await s.removeInstalled!(key);
    expect(await s.getActive()).toBeNull(); expect((await s.getPrevious())?.importedAt).toBe("2021-01-01T00:00:00.000Z"); expect(await s.listInstalled!()).toHaveLength(1);
  });
  it("real abort after deletes are queued restores payload, metadata, media and slots", async () => {
    const [, , c] = await seed(); const s = createIdbStore(); const key = installedKey(c);
    const orig = IDBObjectStore.prototype.delete;
    const spy = vi.spyOn(IDBObjectStore.prototype, "delete").mockImplementation(function (this: IDBObjectStore, k: IDBValidKey | IDBKeyRange) { const r = orig.call(this, k); if (this.name === "slots") this.transaction.abort(); return r; });
    await expect(s.removeInstalled!(key)).rejects.toBeTruthy();
    spy.mockRestore();
    expect(await s.getInstalled!(key)).not.toBeNull(); expect((await s.listInstalled!()).some(r => r.key === key)).toBe(true);
    expect((await s.getActive())?.manifest.package_id).toBe("ficticio-c");
    const { readInstalledMedia } = await import("../lib/package/idb-store"); expect(await readInstalledMedia(key)).toBeDefined();
    const db = await new Promise<IDBDatabase>((res) => { const r = indexedDB.open("campus-acessivel"); r.onsuccess = () => res(r.result); });
    const m = await new Promise<unknown>(res => { const q = db.transaction("installed-media").objectStore("installed-media").get(key); q.onsuccess = () => res(q.result); }); db.close();
    expect(m).toBeDefined();
  });
});
