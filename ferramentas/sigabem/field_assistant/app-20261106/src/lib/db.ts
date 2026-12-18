/**
 * IndexedDB local. Todas as gravações resolvem só após `transaction.oncomplete`.
 */
import type { Mission, Observation, PhotoRecord, Answers, Background, ParsedMissionPackage } from "./contract";
import { compareMission } from "./contract";

const DB_NAME = "gragoata-campo";
const DB_VERSION = 1;

export type StoredPackage = {
  package_id: string;
  project_id: string;
  created_at: string;
  imported_at: string;
  operator: { id: string; name: string };
  mission_ids: string[];
};
export type StoredMission = Mission & { project_id: string; package_id: string; imported_at: string };
export type Draft = {
  key: string; // mission_id|segment_id
  mission_id: string;
  segment_id: string;
  answers: Answers;
  note: string;
  supersedes_id?: string;
  updated_at: string;
};
/** Campos locais (mime, size, sensor_local) não entram no ZIP de resultados. */
export type StoredPhoto = PhotoRecord & {
  mime: string;
  size: number;
  sensor_local?: { direction_deg: number; north_reference: "magnetic" | "true" | "unknown" } | null;
  capture_kind?: "camera" | "file";
};
export type PhotoReview = { photo_id: string; status: "accepted" | "rejected"; at: string };
export type ExportLog = { package_id: string; created_at: string; scope: string; observations: number; photos: number; bytes: number };
export type MapAssets = {
  project_id: string;
  geojson: unknown;
  background: Background | null;
  backgroundBlob: Blob | null;
  package_id: string;
};

let dbp: Promise<IDBDatabase> | null = null;

export function openDb(): Promise<IDBDatabase> {
  if (dbp) return dbp;
  dbp = new Promise((resolve, reject) => {
    const req = indexedDB.open(DB_NAME, DB_VERSION);
    req.onupgradeneeded = () => {
      const db = req.result;
      db.createObjectStore("meta");
      db.createObjectStore("packages", { keyPath: "package_id" });
      db.createObjectStore("missions", { keyPath: "id" });
      db.createObjectStore("map", { keyPath: "project_id" });
      db.createObjectStore("drafts", { keyPath: "key" });
      const obs = db.createObjectStore("observations", { keyPath: "id" });
      obs.createIndex("mission_id", "mission_id");
      const ph = db.createObjectStore("photos", { keyPath: "id" });
      ph.createIndex("mission_id", "mission_id");
      db.createObjectStore("photoBlobs");
      db.createObjectStore("reviews", { keyPath: "photo_id" });
      db.createObjectStore("exports", { keyPath: "package_id" });
    };
    req.onsuccess = () => resolve(req.result);
    req.onerror = () => reject(req.error);
    req.onblocked = () => reject(new Error("Banco local bloqueado por outra aba aberta."));
  });
  dbp.catch(() => (dbp = null));
  return dbp;
}

function done(tx: IDBTransaction): Promise<void> {
  return new Promise((res, rej) => {
    tx.oncomplete = () => res();
    tx.onerror = () => rej(tx.error ?? new Error("Erro de transação"));
    tx.onabort = () => rej(tx.error ?? new Error("Transação abortada (espaço insuficiente?)"));
  });
}
function reqP<T>(r: IDBRequest<T>): Promise<T> {
  return new Promise((res, rej) => {
    r.onsuccess = () => res(r.result);
    r.onerror = () => rej(r.error);
  });
}

async function getAll<T>(store: string): Promise<T[]> {
  const db = await openDb();
  return reqP(db.transaction(store).objectStore(store).getAll()) as Promise<T[]>;
}
async function get<T>(store: string, key: IDBValidKey): Promise<T | undefined> {
  const db = await openDb();
  return reqP(db.transaction(store).objectStore(store).get(key)) as Promise<T | undefined>;
}

export const getMeta = <T>(k: string) => get<T>("meta", k);
export async function setMeta(k: string, v: unknown) {
  const db = await openDb();
  const tx = db.transaction("meta", "readwrite");
  tx.objectStore("meta").put(v, k);
  await done(tx);
}

export const listMissions = () => getAll<StoredMission>("missions");
export const getMission = (id: string) => get<StoredMission>("missions", id);
export const listPackages = () => getAll<StoredPackage>("packages");
export const getMap = (project_id: string) => get<MapAssets>("map", project_id);
export const listObservations = () => getAll<Observation>("observations");
export const listPhotos = () => getAll<StoredPhoto>("photos");
export const listReviews = () => getAll<PhotoReview>("reviews");
export const listExports = () => getAll<ExportLog>("exports");
export const getDraft = (mission_id: string, segment_id: string) => get<Draft>("drafts", `${mission_id}|${segment_id}`);
export const listDrafts = () => getAll<Draft>("drafts");
export const getPhotoBlob = (id: string) => get<Blob>("photoBlobs", id);

export type ImportOutcome = { added: number; updated: number; unchanged: number; operator: { id: string; name: string } };

/** Importação atômica: tudo numa única transação. Não toca em coleta existente. */
export async function importPackage(p: ParsedMissionPackage): Promise<ImportOutcome> {
  const db = await openDb();
  const currentProject = await getMeta<string>("project_id");
  if (currentProject && currentProject !== p.manifest.project_id) {
    throw new Error(
      `Este pacote é do projeto "${p.manifest.project_id}", mas o aparelho já tem dados do projeto "${currentProject}". ` +
        "Projetos diferentes não são misturados. Exporte os resultados e apague os dados locais antes.",
    );
  }
  const currentOp = await getMeta<{ id: string; name: string }>("operator");
  if (currentOp && currentOp.id !== p.operator.id) {
    throw new Error(
      `Este pacote é do operador "${p.operator.name}" (${p.operator.id}), mas o aparelho está com "${currentOp.name}". ` +
        "Exporte os resultados e apague os dados locais antes de trocar de operador.",
    );
  }
  const existing = new Map((await listMissions()).map((m) => [m.id, m]));
  const now = new Date().toISOString();
  const bgBlob = p.backgroundBytes ? new Blob([p.backgroundBytes as BlobPart], { type: p.backgroundMime ?? "image/png" }) : null;
  const conflicts = p.missions.filter((m) => compareMission(existing.get(m.id), m) === "conflict");
  if (conflicts.length) {
    throw new Error(
      `Pacote recusado: ${conflicts.length} missão(ões) já existem com o mesmo ID e revisão, mas conteúdo diferente (${conflicts.slice(0, 3).map((m) => m.id).join(", ")}). ` +
        "Nada foi alterado; as missões e coletas originais foram preservadas. Peça à coordenação um pacote com nova revisão ou novo ID.",
    );
  }
  const tx = db.transaction(["meta", "packages", "missions", "map"], "readwrite");
  let added = 0, updated = 0, unchanged = 0;
  for (const m of p.missions) {
    if (existing.has(m.id)) {
      unchanged++;
      continue; // idêntico: mantém o registro original
    }
    added++;
    const sm: StoredMission = { ...m, project_id: p.manifest.project_id, package_id: p.manifest.package_id, imported_at: now };
    tx.objectStore("missions").put(sm);
  }
  const pkg: StoredPackage = {
    package_id: p.manifest.package_id,
    project_id: p.manifest.project_id,
    created_at: p.manifest.created_at,
    imported_at: now,
    operator: p.operator,
    mission_ids: p.missions.map((m) => m.id),
  };
  tx.objectStore("packages").put(pkg);
  const map: MapAssets = {
    project_id: p.manifest.project_id,
    geojson: p.mapGeojson,
    background: p.background,
    backgroundBlob: bgBlob,
    package_id: p.manifest.package_id,
  };
  tx.objectStore("map").put(map);
  tx.objectStore("meta").put(p.manifest.project_id, "project_id");
  tx.objectStore("meta").put(p.operator, "operator");
  await done(tx);
  return { added, updated, unchanged, operator: p.operator };
}

export async function saveDraft(d: Omit<Draft, "key" | "updated_at">): Promise<Draft> {
  const db = await openDb();
  const full: Draft = { ...d, key: `${d.mission_id}|${d.segment_id}`, updated_at: new Date().toISOString() };
  const tx = db.transaction("drafts", "readwrite");
  tx.objectStore("drafts").put(full);
  await done(tx);
  return full;
}

/** Grava observação imutável (add falha se ID existir) e remove o rascunho na mesma transação. */
export async function finalizeObservation(o: Observation): Promise<void> {
  const db = await openDb();
  const tx = db.transaction(["observations", "drafts"], "readwrite");
  tx.objectStore("observations").add(o);
  tx.objectStore("drafts").delete(`${o.mission_id}|${o.segment_id}`);
  await done(tx);
}

export async function savePhoto(rec: StoredPhoto, blob: Blob): Promise<void> {
  const db = await openDb();
  const tx = db.transaction(["photos", "photoBlobs"], "readwrite");
  tx.objectStore("photos").add(rec);
  tx.objectStore("photoBlobs").add(blob, rec.id);
  await done(tx);
}

export async function setReview(r: PhotoReview): Promise<void> {
  const db = await openDb();
  const tx = db.transaction("reviews", "readwrite");
  tx.objectStore("reviews").put(r);
  await done(tx);
}

export async function logExport(e: ExportLog): Promise<void> {
  const db = await openDb();
  const tx = db.transaction("exports", "readwrite");
  tx.objectStore("exports").put(e);
  await done(tx);
}

export async function wipeAll(): Promise<void> {
  const db = await openDb();
  const names = Array.from(db.objectStoreNames);
  const tx = db.transaction(names, "readwrite");
  for (const n of names) tx.objectStore(n).clear();
  await done(tx);
}
