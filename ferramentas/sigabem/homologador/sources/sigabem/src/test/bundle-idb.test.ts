import { IDBFactory } from "fake-indexeddb";
import { beforeEach, afterEach, expect, it, vi } from "vitest";
import { strToU8 } from "fflate";
import { createIdbStore } from "../lib/package/idb-store";
import { parsePackageFile } from "../lib/package/importer";
import { bundleManifest } from "./bundle-fixture";
beforeEach(() => vi.stubGlobal("indexedDB", new IDBFactory()));
afterEach(() => vi.unstubAllGlobals());
it("IDB commit refuses an incompatible candidate without replacing active", async () => {
  const store = createIdbStore(); const p = await parsePackageFile("good.json",strToU8(JSON.stringify(bundleManifest())));
  await store.commit(p);
  await expect(store.commit({ ...p, manifest: { ...p.manifest, compatibility: { app_id: "other", min_app_version: "0.6.0", required_features: [] } } })).rejects.toThrow(/não é compatível/);
  expect((await store.getActive())?.manifest.compatibility?.app_id).toBe("sigabem"); expect(await store.getPrevious()).toBeNull();
});
it("IDB restore refuses corrupted stored previous and keeps both slots", async () => {
  const store = createIdbStore(); const p = await parsePackageFile("good.json",strToU8(JSON.stringify(bundleManifest())));
  await store.commit(p); await store.commit({ ...p, fileName: "active.json" });
  const db = await new Promise<IDBDatabase>((resolve,reject) => { const r = indexedDB.open("campus-acessivel",1); r.onsuccess = () => resolve(r.result); r.onerror = () => reject(r.error); });
  await new Promise<void>((resolve,reject) => { const tx = db.transaction("slots","readwrite"); tx.objectStore("slots").put({ ...p, manifest: { ...p.manifest, schema_version: 9 } },"previous"); tx.oncomplete=() => resolve(); tx.onerror=() => reject(tx.error); });
  await expect(store.restorePrevious()).rejects.toThrow(/não é compatível/);
  expect((await store.getActive())?.fileName).toBe("active.json"); expect((await store.getPrevious())?.manifest.schema_version).toBe(9);
});
