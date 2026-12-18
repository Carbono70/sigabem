import { verifyStoredPackage, type PackageStore, type StoredPackage } from "./importer";

const DB = "campus-acessivel";
const OS = "slots";

function open(): Promise<IDBDatabase> {
  return new Promise((res, rej) => {
    const r = indexedDB.open(DB, 1);
    r.onupgradeneeded = () => r.result.createObjectStore(OS);
    r.onsuccess = () => res(r.result);
    r.onerror = () => rej(r.error);
  });
}

async function get(key: string): Promise<StoredPackage | null> {
  const db = await open();
  return new Promise((res, rej) => {
    const q = db.transaction(OS).objectStore(OS).get(key);
    q.onsuccess = () => res((q.result as StoredPackage) ?? null);
    q.onerror = () => rej(q.error);
  });
}

async function tx(fn: (os: IDBObjectStore, cur: { a: StoredPackage | null; p: StoredPackage | null }) => void) {
  const db = await open();
  await new Promise<void>((res, rej) => {
    const t = db.transaction(OS, "readwrite");
    const os = t.objectStore(OS);
    const ga = os.get("active");
    ga.onsuccess = () => {
      const gp = os.get("previous");
      gp.onsuccess = () => fn(os, { a: ga.result ?? null, p: gp.result ?? null });
    };
    t.oncomplete = () => res();
    t.onerror = () => rej(t.error);
    t.onabort = () => rej(t.error ?? new Error("Transação abortada"));
  });
}

export function createIdbStore(): PackageStore {
  return {
    getActive: () => get("active"),
    getPrevious: () => get("previous"),
    commit: async (next) => {
      await verifyStoredPackage(next);
      await tx((os, { a }) => {
        if (a) os.put(a, "previous");
        os.put(next, "active");
      });
    },
    restorePrevious: async () => {
      const previous = await get("previous");
      if (!previous) return;
      await verifyStoredPackage(previous);
      await tx((os, { a, p }) => {
        if (!p) return;
        if (JSON.stringify(p.manifest) !== JSON.stringify(previous.manifest)) { os.transaction.abort(); return; }
        os.put(p, "active");
        if (a) os.put(a, "previous");
      });
    },
  };
}

