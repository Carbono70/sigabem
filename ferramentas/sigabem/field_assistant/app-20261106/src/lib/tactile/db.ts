import { creationBuild, type CreationBuild } from "@/lib/build-info";
import { readJson } from "./contract";
import { stableStringify } from "../contract";
import { withoutExcludedClips } from "./flow";
import type { EvidenceChoices } from "./evidence-gates";
import { completionProblem } from "./evidence-gates";
import {
  type Parsed,
  type Mission,
  type Manifest,
  type Execution,
  type Media,
  hashBlob,
  pendingEvidence,
} from "./contract";
export const DB_NAME = "gragoata-tactile";
export type Snapshot = {
  key: string;
  mission: Mission;
  manifest: Manifest;
  canonical: string;
  imported_at: string;
  source: "local" | "repository";
};
export type Work = {
  id: string;
  snapshot_key: string;
  execution: Execution;
  stage: number;
  presentation_version?: 2;
  complete_flow?: { version: 1; completed: number[] };
  evidence_choices?: EvidenceChoices;
  block_choices?: Partial<Record<"A" | "B", "alert" | "directional">>;
  /** Local-only: build that created this draft; absent on history means not recorded. */
  created_build?: CreationBuild;
  state: "draft" | "finalized" | "prepared";
  sensors: unknown;
  updated_at: string;
};
export type MediaItem = {
  id: string;
  execution_id: string;
  record: Media;
  state: "recording" | "interrupted" | "saved";
  chunks: number;
  bytes: number;
  hash?: string;
  excluded_reason?: string;
};
export type Prepared = {
  id: string;
  blob: Blob;
  hash: string;
  filename: string;
  created_at: string;
};
let opening: Promise<IDBDatabase> | null = null;
export function openDb() {
  if (opening) return opening;
  opening = new Promise<IDBDatabase>((resolve, reject) => {
    const r = indexedDB.open(DB_NAME, 4);
    r.onupgradeneeded = () => {
      for (const name of [
        "snapshots",
        "packages",
        "executions",
        "media",
        "chunks",
        "exports",
        "transport",
        "locks",
        "preferences",
        "traversal_drafts",
      ])
        if (!r.result.objectStoreNames.contains(name))
          r.result.createObjectStore(name, { keyPath: "id" });
      const chunks = r.transaction?.objectStore("chunks");
      if (chunks && !chunks.indexNames.contains("media_id"))
        chunks.createIndex("media_id", "media_id");
    };
    r.onsuccess = () => {
      r.result.onversionchange = () => {
        r.result.close();
        opening = null;
      };
      resolve(r.result);
    };
    r.onerror = () => reject(r.error);
    r.onblocked = () => reject(Error("Feche outra aba para abrir o acervo tátil"));
  });
  opening.catch(() => (opening = null));
  return opening;
}
export async function closeDb() {
  if (opening) (await opening).close();
  opening = null;
}
const complete = (tx: IDBTransaction) =>
  new Promise<void>((resolve, reject) => {
    tx.oncomplete = () => resolve();
    tx.onabort = () => reject(tx.error ?? Error("Transação cancelada; acervo preservado"));
    tx.onerror = () => reject(tx.error ?? Error("Falha no armazenamento local"));
  });
const request = <T>(r: IDBRequest<T>) =>
  new Promise<T>((resolve, reject) => {
    r.onsuccess = () => resolve(r.result);
    r.onerror = () => reject(r.error);
  });
export async function all<T>(name: string): Promise<T[]> {
  const db = await openDb();
  return request(db.transaction(name).objectStore(name).getAll());
}
export async function get<T>(name: string, id: string): Promise<T | undefined> {
  const db = await openDb();
  return request(db.transaction(name).objectStore(name).get(id));
}
/** Includes extra/missing sequence positions without loading other executions' blobs. */
export async function mediaChunks(id: string) {
  const db = await openDb();
  return request(db.transaction("chunks").objectStore("chunks").index("media_id").getAll(id)) as Promise<{ media_id: string; seq: number; blob: Blob }[]>;
}
export async function write(name: string, row: unknown, add = false) {
  const db = await openDb();
  const owned = ["executions", "media", "chunks", "exports", "transport", "traversal_drafts"].includes(name);
  const { tx, done } = await mutation(db, owned ? [name, "executions", "media"] : [name]);
  try {
    if (owned) {
      const data = row as { id: string; execution_id?: string; media_id?: string };
      const media = name === "chunks" && data.media_id ? await request(tx.objectStore("media").get(data.media_id)) as MediaItem | undefined : undefined;
      const owner = name === "executions" || name === "exports" ? data.id : name === "chunks" ? media?.execution_id : data.execution_id;
      if (!(name === "executions" && add)) {
        if (!owner || !(await request(tx.objectStore("executions").get(owner)))) throw Error("Vistoria excluída ou ausente; escrita cancelada");
      }
    }
    if (add) tx.objectStore(name).add(row);
    else tx.objectStore(name).put(row);
    await done;
  } catch (error) { try { tx.abort(); } catch {} await done.catch(() => {}); throw error; }
}
/** Explicit operator deletion only; no snapshots/packages or cross-execution references change. */
export async function deleteExecution(id: string) {
  return locked(async () => {
    const database = await openDb();
    const { tx, done } = await mutation(database, ["executions", "media", "chunks", "exports", "transport", "traversal_drafts"]);
    const removeMatching = (store: IDBObjectStore, matches: (row: { execution_id?: string }) => boolean) => new Promise<void>((resolve, reject) => {
      const cursor = store.openCursor();
      cursor.onerror = () => reject(cursor.error);
      cursor.onsuccess = () => { const c = cursor.result; if (!c) { resolve(); return; } if (matches(c.value)) c.delete(); c.continue(); };
    });
    try {
      const work = await request(tx.objectStore("executions").get(id)) as Work | undefined;
      const media = await request(tx.objectStore("media").getAll()) as MediaItem[];
      const ids = new Set([...media.filter(m => m.execution_id === id).map(m => m.id), ...(work?.execution.media.filter(m => !media.some(row => row.id === m.id && row.execution_id !== id)).map(m => m.id) ?? [])]);
      for (const mediaId of ids) {
        // Key cursor avoids materializing every video Blob while deleting parts, including extras.
        await new Promise<void>((resolve, reject) => {
          const r = tx.objectStore("chunks").index("media_id").openKeyCursor(IDBKeyRange.only(mediaId));
          r.onerror = () => reject(r.error);
          r.onsuccess = () => { const c = r.result; if (!c) { resolve(); return; } tx.objectStore("chunks").delete(c.primaryKey); c.continue(); };
        });
      }
      await removeMatching(tx.objectStore("media"), row => row.execution_id === id);
      await removeMatching(tx.objectStore("transport"), row => row.execution_id === id);
      await removeMatching(tx.objectStore("traversal_drafts"), row => row.execution_id === id);
      tx.objectStore("exports").delete(id);
      tx.objectStore("executions").delete(id);
      await done;
      return !!work;
    } catch (error) { try { tx.abort(); } catch {} await done.catch(() => {}); throw error; }
  });
}
const LEASE_MS = 600000;
let localLease: { owner: string; lost: boolean } | null = null;
/** All fallback writes check ownership in the same transaction as the mutation. */
export async function mutation(db: IDBDatabase, names: string[]) {
  const lease = localLease;
  const tx = db.transaction([...new Set([...names, ...(lease ? ["locks"] : [])])], "readwrite");
  const done = complete(tx);
  if (lease) {
    const row = await request(tx.objectStore("locks").get("write"));
    if (lease.lost || row?.owner !== lease.owner || row.expires <= Date.now()) {
      lease.lost = true;
      tx.abort();
      await done.catch(() => {});
      throw Error("Proteção local expirada; operação cancelada sem retomar outra aba");
    }
  }
  return { tx, done };
}
export async function maintainLease(owner: string, release = false) {
  const db = await openDb(),
    tx = db.transaction("locks", "readwrite"),
    done = complete(tx);
  const store = tx.objectStore("locks"),
    row = await request(store.get("write"));
  const valid = row?.owner === owner && row.expires > Date.now();
  if (valid) {
    if (release) store.delete("write");
    else store.put({ ...row, expires: Date.now() + LEASE_MS });
  }
  await done;
  return valid;
}
/** Web Locks serialize tabs; fallback never renews or deletes another owner's lease. */
export async function locked<T>(fn: () => Promise<T>): Promise<T> {
  if (typeof navigator !== "undefined" && navigator.locks)
    return navigator.locks.request("gragoata-tactile-write", fn);
  if (localLease) throw Error("Outra operação está em andamento; tente novamente");
  const db = await openDb(),
    tx = db.transaction("locks", "readwrite"),
    done = complete(tx),
    store = tx.objectStore("locks"),
    old = await request(store.get("write"));
  const owner = crypto.randomUUID();
  if (old && old.expires > Date.now()) {
    tx.abort();
    await done.catch(() => {});
    throw Error("Outra operação está em andamento; tente novamente");
  }
  store.put({ id: "write", owner, expires: Date.now() + LEASE_MS });
  await done;
  const lease = { owner, lost: false };
  localLease = lease;
  const timer = setInterval(() => {
    void maintainLease(owner)
      .then((valid) => {
        if (!valid) lease.lost = true;
      })
      .catch(() => {
        lease.lost = true;
      });
  }, 30000);
  try {
    const result = await fn();
    if (lease.lost || !(await maintainLease(owner))) throw Error("Proteção local expirada");
    return result;
  } finally {
    clearInterval(timer);
    await maintainLease(owner, true).finally(() => {
      localLease = null;
    });
  }
}
export function snapshotKey(m: Mission) {
  return stableStringify([m.project_id, m.id, m.revision]);
}
export async function importParsed(
  p: Parsed,
  source: Snapshot["source"] = "local",
  signal?: AbortSignal,
) {
  return locked(async () => {
    signal?.throwIfAborted();
    const db = await openDb();
    const { tx, done } = await mutation(db, ["snapshots", "packages"]);
    const stop = () => tx.abort();
    signal?.addEventListener("abort", stop, { once: true });
    let added = 0;
    try {
      const store = tx.objectStore("snapshots");
      if (p.manifest.module_version >= 2 && p.files["base.json"]) {
        const incoming = readJson(p.files["base.json"]) as Record<string, unknown>;
        const normalize = (base: Record<string, unknown>) => {
          const { imported_at: _date, ...rest } = base;
          return stableStringify(rest);
        };
        const prior = (await request(tx.objectStore("packages").getAll())) as Parsed[];
        for (const pack of prior) {
          const bytes = pack.files["base.json"];
          if (!bytes) continue;
          const base = readJson(bytes) as Record<string, unknown>;
          if (base["id"] === incoming["id"] && normalize(base) !== normalize(incoming))
            throw Error("Conflito de identidade da base");
        }
      }
      for (const m of p.missions) {
        const key = snapshotKey(m);
        const assetHashes = Object.fromEntries(
          (m.locator
            ? ((m as { locators?: { overview_file: string; detail_file: string }[] }).locators ?? [m.locator]).flatMap(l => [l.overview_file, l.detail_file])
            : Object.values(m.segment_guides ?? {}).flatMap((g) => [g.overview.file, g.detail.file])
          ).map((f) => [f, p.manifest.checksums[f] ?? null]),
        );
        const canonical = stableStringify({
          mission: m,
          module_version: p.manifest.module_version,
          map_hash: p.manifest.checksums["map.geojson"] ?? null,
          assetHashes,
        });
        const old = await request(store.get(key));
        if (old && old.canonical !== canonical)
          throw Error("Conflito: mesmo ID/revisão com outro conteúdo");
        if (!old) {
          store.add({
            id: key,
            key,
            mission: m,
            manifest: p.manifest,
            canonical,
            imported_at: new Date().toISOString(),
            source,
          });
          added++;
        }
      }
      const old = await request(tx.objectStore("packages").get(p.manifest.package_id));
      if (old && old.digest !== p.digest) throw Error("Conflito de package_id");
      if (!old) tx.objectStore("packages").add({ id: p.manifest.package_id, ...p });
      signal?.throwIfAborted();
      await done;
      return added;
    } catch (e) {
      try {
        tx.abort();
      } catch {}
      await done.catch(() => {});
      throw e;
    } finally {
      signal?.removeEventListener("abort", stop);
    }
  });
}
export async function start(s: Snapshot, segmentId: string, supersedes_id?: string) {
  return locked(async () => {
    const seg = s.mission.segments.find((v) => v.id === segmentId);
    if (!seg) throw Error("Segmento não encontrado");
    if (s.manifest.module_version === 3 && seg.id !== s.mission.segments[0]?.id) throw Error("A execução deve começar na primeira etapa da missão");
    const id = crypto.randomUUID(),
      now = new Date().toISOString();
    const execution: Execution = {
      id,
      mission_id: s.mission.id,
      mission_revision: s.mission.revision,
      segment_id: seg.id,
      segment_rev: seg.rev,
      operator_id: s.mission.operator.id,
      project_id: s.mission.project_id,
      source_package_id: s.mission.package_id ?? s.manifest.package_id,
      captured_at: now,
      coverage: "unknown",
      direction: s.mission.contexts[seg.id]?.direction ?? "A-B",
      answers: {},
      measurements: {},
      counts: null,
      note: "",
      media: [],
      occurrences: [],
      sensors_file: null,
      missing_evidence: [],
      ...(supersedes_id ? { supersedes_id } : {}),
    };
    const w: Work = {
      id,
      snapshot_key: s.key,
      execution,
      stage: 0,
      presentation_version: 2,
      evidence_choices: { version: 1, selected: {} },
      complete_flow: { version: 1, completed: [] },
      created_build: creationBuild(),
      state: "draft",
      sensors: null,
      updated_at: now,
    };
    await write("executions", w, true);
    return w;
  });
}
export async function saveWork(w: Work) {
  return locked(async () => {
    const old = await get<Work>("executions", w.id);
    if (!old || old.state !== "draft")
      throw Error("Execução congelada: crie nova coleta para corrigir");
    await write("executions", {
      ...w,
      complete_flow: old.complete_flow ? { version: 1, completed: w.complete_flow?.completed ?? old.complete_flow.completed } : undefined,
      execution: { ...w.execution, coverage: old.complete_flow ? "unknown" : w.execution.coverage, media: old.execution.media },
      state: "draft",
      updated_at: new Date().toISOString(),
    });
  });
}
export async function createMedia(execution_id: string, record: Media) {
  return locked(async () => {
    const w = await get<Work>("executions", execution_id);
    if (w?.state !== "draft") throw Error("Execução congelada");
    await write(
      "media",
      {
        id: record.id,
        execution_id,
        record,
        state: "recording",
        chunks: 0,
        bytes: 0,
      } satisfies MediaItem,
      true,
    );
  });
}
export async function appendChunk(mediaId: string, seq: number, blob: Blob) {
  return locked(async () => {
    const db = await openDb();
    const { tx, done } = await mutation(db, ["media", "chunks", "executions"]);
    try {
      const store = tx.objectStore("media"),
        m = (await request(store.get(mediaId))) as MediaItem | undefined;
      if (!m || m.state !== "recording" || m.chunks !== seq)
        throw Error("Sequência de vídeo inválida");
      const work = (await request(tx.objectStore("executions").get(m.execution_id))) as Work | undefined;
      if (work?.state !== "draft") throw Error("Execução congelada; partes preservadas");
      tx.objectStore("chunks").add({
        id: stableStringify([mediaId, seq]),
        media_id: mediaId,
        seq,
        blob,
      });
      store.put({ ...m, chunks: seq + 1, bytes: m.bytes + blob.size });
      await done;
    } catch (e) {
      try {
        tx.abort();
      } catch {}
      await done.catch(() => {});
      throw e;
    }
  });
}
export async function mediaBlob(id: string) {
  const m = await get<MediaItem>("media", id);
  if (!m) throw Error("Mídia ausente");
  const parts: Blob[] = [];
  for (let seq = 0; seq < m.chunks; seq++) {
    const c = await get<{ blob: Blob }>("chunks", stableStringify([id, seq]));
    if (!c) throw Error("Chunk ausente");
    parts.push(c.blob);
  }
  return new Blob(parts, { type: parts[0]?.type || "application/octet-stream" });
}
/** expectedHash comes from the captured bytes, so a divergent IndexedDB read-back never becomes the reference. */
export async function finishMedia(id: string, metadata: Partial<Media> = {}, expectedHash?: string) {
  return locked(async () => {
    const m = await get<MediaItem>("media", id);
    if (!m || m.state === "saved" || m.excluded_reason)
      throw Error("Mídia ausente ou já finalizada");
    const b = await mediaBlob(id);
    if (!b.size) throw Error("Mídia vazia");
    const digest = await hashBlob(b);
    if (expectedHash && digest !== expectedHash)
      throw Error("Bytes relidos do armazenamento diferem dos capturados; mídia não confirmada, partes preservadas");
    const db = await openDb();
    const { tx, done } = await mutation(db, ["media", "executions"]);
    try {
      const w = (await request(tx.objectStore("executions").get(m.execution_id))) as Work;
      if (!w || w.state !== "draft") throw Error("Execução congelada ou excluída");
      const current = (await request(tx.objectStore("media").get(id))) as MediaItem | undefined;
      if (!current || current.state !== m.state || current.chunks !== m.chunks || current.bytes !== m.bytes || current.excluded_reason)
        throw Error("Mídia mudou durante verificação; encerre a captura antes de recuperar");
      if (b.size !== m.bytes) throw Error("Tamanho das partes divergente; originais preservados");
      const rec = { ...m.record, ...metadata };
      tx.objectStore("media").put({ ...m, record: rec, hash: digest, state: "saved" });
      tx.objectStore("executions").put({
        ...w,
        execution: { ...w.execution, media: [...w.execution.media, rec] },
      });
      await done;
    } catch (e) {
      try {
        tx.abort();
      } catch {}
      await done.catch(() => {});
      throw e;
    }
  });
}
/** Acceptance changes only fresh metadata, never hash/chunk counters from a UI snapshot. */
export async function confirmMedia(id: string) {
  await locked(async () => {
    const database = await openDb();
    const { tx, done } = await mutation(database, ["media", "executions"]);
    try {
      const item = (await request(tx.objectStore("media").get(id))) as MediaItem | undefined;
      if (!item || item.state !== "saved" || item.excluded_reason) throw Error("Mídia não encerrada ou excluída");
      const w = (await request(tx.objectStore("executions").get(item.execution_id))) as Work | undefined;
      if (!w || w.state !== "draft") throw Error("Execução congelada");
      const rec = { ...item.record, legibility: "confirmed" as const };
      tx.objectStore("media").put({ ...item, record: rec });
      tx.objectStore("executions").put({ ...w, execution: { ...w.execution, media: w.execution.media.map(v => v.id===id ? rec : v) } });
      await done;
    } catch(error) { try { tx.abort(); } catch {} await done.catch(()=>{}); throw error; }
  });
}
export async function interruptMedia(id: string) {
  await locked(async () => {
    const m = await get<MediaItem>("media", id);
    if (m && m.state === "recording") await write("media", { ...m, state: "interrupted" });
  });
}
export async function excludeInterrupted(id: string, reason: string) {
  if (!reason.trim()) throw Error("Informe o motivo da exclusão");
  await locked(async () => {
    const m = await get<MediaItem>("media", id);
    const w = m && (await get<Work>("executions", m.execution_id));
    if (!m || m.state !== "interrupted" || !w || w.state !== "draft")
      throw Error("Só mídia interrompida em execução aberta pode ser excluída");
    await write("media", { ...m, excluded_reason: reason.trim() });
  });
}
export async function finalize(id: string) {
  return locked(async () => {
    const w = await get<Work>("executions", id);
    if (!w || w.state !== "draft") return;
    const s = await get<Snapshot>("snapshots", w.snapshot_key);
    if (!s) throw Error("Snapshot ausente");
    const media = (await all<MediaItem>("media")).filter((v) => v.execution_id === id);
    if (s.manifest.module_version === 3) {
      const { execution3 } = await import("./serialization3");
      const draft = await get<import("./traversal-model").TraversalDraft>("traversal_drafts", id);
      if (!draft || draft.state !== "ready") throw Error("Conclua o percurso antes de finalizar");
      const execution = execution3(w, s.mission, draft, media);
      const database = await openDb();
      const { tx, done } = await mutation(database, ["executions", "traversal_drafts", "media"]);
      try {
        const current = await request(tx.objectStore("executions").get(id)) as Work | undefined;
        const ledger = await request(tx.objectStore("traversal_drafts").get(id)) as import("./traversal-model").TraversalDraft | undefined;
        const fresh = await request(tx.objectStore("media").getAll()) as MediaItem[];
        if (!current || current.state !== "draft" || !ledger || ledger.revision !== draft.revision) throw Error("Vistoria mudou durante conclusão");
        const checked = execution3(current, s.mission, ledger, fresh.filter(row => row.execution_id === id));
        tx.objectStore("executions").put({ ...current, execution: checked, state: "finalized", sensors: ledger.sensors ?? null });
        await done;
      } catch (error) { try { tx.abort(); } catch {} await done.catch(() => {}); throw error; }
      return;
    }
    if (media.some((v) => v.state === "recording"))
      throw Error("Vídeo ainda gravando; pare antes de finalizar");
    if (media.some((v) => v.state === "interrupted" && !v.excluded_reason))
      throw Error("Mídia interrompida; recupere ou exclua explicitamente com motivo");
    const problem = completionProblem(w, s.mission, media);
    if (problem) throw Error(problem);
    const excluded = media.filter((v) => v.excluded_reason);
    const execution = withoutExcludedClips(w.execution, excluded);
    const missing = pendingEvidence(s.mission, execution);
    for (const item of excluded)
      missing.push({
        request: `excluded_media:${item.id}`,
        endpoint: item.record.endpoint,
        reason: item.excluded_reason ?? "",
      });
    await write("executions", {
      ...w,
      execution: { ...execution, coverage: w.complete_flow ? "full" : execution.coverage, missing_evidence: missing },
      state: "finalized",
    });
  });
}
export async function savePrepared(p: Prepared) {
  return locked(async () => {
    const db = await openDb();
    const { tx, done } = await mutation(db, ["executions", "exports"]);
    try {
      const w = (await request(tx.objectStore("executions").get(p.id))) as Work;
      if (!w || w.state !== "finalized") throw Error("Finalize antes de exportar");
      tx.objectStore("exports").add(p);
      tx.objectStore("executions").put({ ...w, state: "prepared" });
      await done;
    } catch (e) {
      try {
        tx.abort();
      } catch {}
      await done.catch(() => {});
      throw e;
    }
  });
}
export async function transport(execution_id: string, type: string, detail?: string) {
  await locked(() => write(
    "transport",
    { id: crypto.randomUUID(), execution_id, type, detail, at: new Date().toISOString() },
    true,
  ));
}

