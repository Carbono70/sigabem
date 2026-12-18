// Local-only IndexedDB store for annotated-mode drafts, separate from the map database.
import type { ReviewAnnotation } from "./model";

const DB = "sigabem-review"; const STORE = "annotations"; const SCHEMES = "schemes";
/** Immutable validated scheme bytes captured with an annotation, keyed by SHA-256 (deduped). */
export interface StoredSchemeBytes {
  sha256: string;
  scheme_id: string;
  scheme_version: string;
  route_id: string;
  package_id: string;
  package_version: string;
  bytes: Uint8Array;
}
function open(): Promise<IDBDatabase> {
  return new Promise((resolve, reject) => {
    const r = indexedDB.open(DB, 2);
    r.onupgradeneeded = () => {
      const db = r.result;
      if (!db.objectStoreNames.contains(STORE)) db.createObjectStore(STORE, { keyPath: "id" }).createIndex("user_id", "user_id");
      if (!db.objectStoreNames.contains(SCHEMES)) db.createObjectStore(SCHEMES, { keyPath: "sha256" });
    };
    r.onsuccess = () => resolve(r.result); r.onerror = () => reject(r.error ?? new Error("Armazenamento local indisponível."));
  });
}
async function tx<T>(mode: IDBTransactionMode, run: (s: IDBObjectStore) => IDBRequest<T> | void, store: string = STORE): Promise<T | undefined> {
  const db = await open();
  try {
    return await new Promise<T | undefined>((resolve, reject) => {
      const t = db.transaction(store, mode); let result: T | undefined;
      const req = run(t.objectStore(store)); if (req) req.onsuccess = () => { result = req.result; };
      // Only a completed transaction counts as saved.
      t.oncomplete = () => resolve(result);
      t.onerror = () => reject(t.error ?? new Error("Falha ao gravar."));
      t.onabort = () => reject(t.error ?? new Error("Gravação interrompida (espaço insuficiente?)."));
    });
  } finally { db.close(); }
}
export interface ReviewStore {
  list(userId: string): Promise<ReviewAnnotation[]>;
  get(userId: string, id: string): Promise<ReviewAnnotation | null>;
  put(a: ReviewAnnotation): Promise<void>;
  remove(userId: string, id: string): Promise<void>;
  /** Save immutable scheme bytes referenced by an annotation (idempotent by hash). */
  putScheme(s: StoredSchemeBytes): Promise<void>;
  getScheme(sha256: string): Promise<StoredSchemeBytes | null>;
}
export function createReviewStore(): ReviewStore {
  return {
    async putScheme(s) {
      if (!/^[0-9a-fA-F]{64}$/.test(s.sha256) || !s.bytes?.length) throw new Error("Esquema inválido.");
      await tx("readwrite", st => st.put(s), SCHEMES);
    },
    async getScheme(sha256) {
      return (await tx<StoredSchemeBytes>("readonly", st => st.get(sha256), SCHEMES)) ?? null;
    },
    async list(userId) {
      const rows = (await tx<ReviewAnnotation[]>("readonly", s => s.index("user_id").getAll(userId))) ?? [];
      return rows.filter(r => r.user_id === userId).sort((a, b) => b.updated_at.localeCompare(a.updated_at));
    },
    async get(userId, id) { const r = await tx<ReviewAnnotation>("readonly", s => s.get(id)); return r && r.user_id === userId ? r : null; },
    async put(a) {
      if (!a.user_id || !a.description.trim()) throw new Error("Anotação inválida.");
      await tx("readwrite", s => {
        const check = s.get(a.id);
        check.onsuccess = () => { const prev = check.result as ReviewAnnotation | undefined; if (prev && prev.user_id !== a.user_id) { s.transaction.abort(); return; } s.put(a); };
      });
    },
    async remove(userId, id) {
      await tx("readwrite", s => { const check = s.get(id); check.onsuccess = () => { if ((check.result as ReviewAnnotation | undefined)?.user_id === userId) s.delete(id); }; });
    },
  };
}
let shared: ReviewStore | null = null;
export const reviewStore = () => (shared ??= createReviewStore());

