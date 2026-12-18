import { strToU8 } from "fflate";
import { type Execution, type Manifest, payloadForVersion, hashBlob, LIMITS } from "./contract";
import * as db from "./db";
import { initialSensors, type Sensors } from "./sensors";
import { telemetryPayload } from "./telemetry";
import type { Mission } from "./contract";
import { exportableBytes } from "./integrity";
export function sensorPayload(s: Sensors | null, e: Execution, version: 1 | 2 | 3, mission?: Mission) {
  const base = s ?? {
    schema_version: 2,
    execution_id: e.id,
    time_origin: e.captured_at,
    availability: {},
    streams: [],
    events: [],
    steps: {
      total: null,
      source: "unavailable",
      method: null,
      method_version: null,
      quality: "unavailable",
      start_at: null,
      end_at: null,
      gaps: [],
    },
  };
  if (version >= 2 && mission?.collection)
    return telemetryPayload(s ?? initialSensors(e.id), mission);
  if (version >= 2) return base;
  return {
    ...base,
    schema_version: 1,
    media_id: base.streams[0]?.media_id ?? null,
    samples: base.streams[0]?.samples ?? [],
    unavailable: Object.entries(base.availability)
      .filter(([, v]) => v.status !== "collected")
      .map(([k]) => k),
    sync: base.streams[0]?.sync ?? "unknown",
  };
}
export async function prepare(id: string, signal?: AbortSignal): Promise<db.Prepared> {
  const old = await db.get<db.Prepared>("exports", id);
  if (old) return old;
  return db.locked(async () => {
    const existing = await db.get<db.Prepared>("exports", id);
    if (existing) return existing;
    const w = await db.get<db.Work>("executions", id);
    if (!w || w.state !== "finalized") throw Error("Finalize a execução primeiro");
    const s = await db.get<db.Snapshot>("snapshots", w.snapshot_key);
    if (!s) throw Error("Snapshot ausente");
    const e = { ...w.execution, sensors_file: `sensors/${id}.json` };
    let sensorData: unknown = sensorPayload(w.sensors as Sensors | null, e, s.manifest.module_version, s.mission);
    if (s.manifest.module_version === 3) {
      const { execution3, sensors3 } = await import("./serialization3");
      const { validateMission3 } = await import("./contract3");
      const draft = await db.get<import("./traversal-model").TraversalDraft>("traversal_drafts", id);
      if (!draft) throw Error("Ledger absent");
      const checked = execution3(w, s.mission, draft, (await db.all<db.MediaItem>("media")).filter(row => row.execution_id === id));
      if (JSON.stringify(checked) !== JSON.stringify(w.execution)) throw Error("Évidence finalisée divergente");
      sensorData = sensors3(draft, validateMission3(s.mission), e);
    }
    const files: { name: string; blob: Blob }[] = [];
    let photo = 0, video = 0;
    for (const m of e.media) {
      signal?.throwIfAborted();
      const { diagnosis, blob } = await exportableBytes(m.id, m.kind === "video" ? `Vídeo ${++video}` : `Foto ${++photo}`, signal);
      if (!blob) throw Error(`${diagnosis.label} · ${m.id}: ${diagnosis.detail}${diagnosis.recovery ? ` ${diagnosis.recovery.detail}` : ""} Abra o diagnóstico e preserve os originais locais.`);
      if (blob.size !== diagnosis.expectedBytes || (await hashBlob(blob, signal)) !== diagnosis.expectedHash)
        throw Error(`${diagnosis.label} · ${m.id}: Hash da mídia local divergente durante leitura; originais preservados.`);
      files.push({ name: m.file, blob });
    }
    files.push(
      {
        name: "results.json",
        blob: new Blob([
          strToU8(
            JSON.stringify({ executions: [payloadForVersion(e, s.manifest.module_version)] }),
          ),
        ]),
      },
      {
        name: e.sensors_file,
        blob: new Blob([
          strToU8(
            JSON.stringify(
              sensorData,
            ),
          ),
        ]),
      },
    );
    if (files.reduce((n, f) => n + f.blob.size, 0) > LIMITS.zip)
      throw Error(
        "Retorno excede 200 MiB. Originais preservados; protocolo multipartes ainda não habilitado",
      );
    const manifest: Omit<Manifest, "checksums"> = {
      format: "gragoata-field",
      schema_version: 2,
      module_id: "tactile",
      module_version: s.manifest.module_version,
      project_id: e.project_id,
      package_id: crypto.randomUUID(),
      kind: "results",
      created_at: new Date().toISOString(),
    };
    const worker = new Worker(new URL("./archive.worker.ts", import.meta.url), { type: "module" });
    const result = await new Promise<{ blob: Blob; hash: string }>((resolve, reject) => {
      const abort = () => {
        worker.terminate();
        reject(Error("Exportação cancelada; execução preservada"));
      };
      signal?.addEventListener("abort", abort, { once: true });
      worker.onmessage = (event) => {
        signal?.removeEventListener("abort", abort);
        worker.terminate();
        if (event.data.error) reject(Error(event.data.error));
        else resolve(event.data);
      };
      worker.onerror = () => {
        worker.terminate();
        reject(Error("Falha ao gerar ZIP local; tente novamente"));
      };
      worker.postMessage({ files, manifest });
    });
    signal?.throwIfAborted();
    const p = { id, ...result, filename: `tactile-${id}.zip`, created_at: manifest.created_at };
    // Lock held through construction and commit: no other tab may alter the same execution.
    const database = await db.openDb();
    const { tx, done } = await db.mutation(database, ["exports", "executions"]);
    tx.objectStore("exports").add(p);
    tx.objectStore("executions").put({ ...w, execution: e, state: "prepared" });
    await done;
    return p;
  });
}
export function readyFile(p: db.Prepared) {
  return new File([p.blob], p.filename, { type: "application/zip" });
}
export function returnEmail(
  m: { project_id: string; return_contact?: { email: string } },
  configured?: string,
) {
  return m.return_contact?.email || configured || "";
}
export function safeLink(value: string) {
  if (!value) return "";
  const u = new URL(value);
  const h = u.hostname.toLowerCase();
  if (
    u.protocol !== "https:" ||
    u.username ||
    u.password ||
    !h.includes(".") ||
    h === "localhost" ||
    h.endsWith(".localhost") ||
    h.endsWith(".local") ||
    h.endsWith(".internal") ||
    h.endsWith(".test") ||
    /^\[.*\]$/.test(h) ||
    /^\d+\.\d+\.\d+\.\d+$/.test(h)
  )
    throw Error("Use um link HTTPS público sem credenciais; não use endereços locais");
  return u.href;
}
export function mailto(email: string, number: string, id: string, summary: string, link = "") {
  if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)) throw Error("E-mail inválido");
  const url = safeLink(link);
  return `mailto:${encodeURIComponent(email)}?subject=${encodeURIComponent(`Vistoria segmento ${number} — execução ${id}`)}&body=${encodeURIComponent(`${summary}\nExecução: ${id}\n${url ? `Link: ${url}\nConfira o acesso para o destinatário.` : "Anexarei o ZIP salvo manualmente."}`)}`;
}

