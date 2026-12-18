import * as db from "./db";
import { validatePlan, reviewIssues, screens, screenKey, type TraversalDraft, type TraversalPlan } from "./traversal-model";
const request = <T>(r: IDBRequest<T>) => new Promise<T>((resolve, reject) => { r.onsuccess = () => resolve(r.result); r.onerror = () => reject(r.error); });
/** Additive local store. Nothing here changes Work, snapshots or exchange payloads. */
export async function createTraversal(execution_id: string, plan: TraversalPlan) {
  validatePlan(plan);
  const row: TraversalDraft = { id: execution_id, execution_id, version: 1, revision: 0, plan: structuredClone(plan), located: false, screen: { kind: "locate" }, takes: [], evidence: {}, state: "draft" };
  return db.locked(async () => {
    const database = await db.openDb();
    const { tx, done } = await db.mutation(database, ["executions", "traversal_drafts"]);
    try {
      const owner = await request(tx.objectStore("executions").get(execution_id)) as db.Work | undefined;
      if (owner?.state !== "draft") throw Error("Vistoria excluída ou congelada");
      tx.objectStore("traversal_drafts").add(row);
      await done; return row;
    } catch (error) { try { tx.abort(); } catch {} await done.catch(() => {}); throw error; }
  });
}
export async function readTraversal(id: string) { return db.get<TraversalDraft>("traversal_drafts", id); }
export async function updateTraversal(id: string, revision: number, edit: (row: TraversalDraft) => TraversalDraft) {
  return db.locked(async () => {
    const database = await db.openDb();
    const { tx, done } = await db.mutation(database, ["executions", "media", "traversal_drafts"]);
    try {
      const store = tx.objectStore("traversal_drafts");
      const row = await request(store.get(id)) as TraversalDraft | undefined;
      const owner = await request(tx.objectStore("executions").get(id)) as db.Work | undefined;
      if (!row || owner?.state !== "draft" || row.state !== "draft") throw Error("Vistoria excluída ou congelada");
      if (row.revision !== revision) throw Error("Outra aba alterou o percurso; reabra antes de continuar");
      const next = edit(structuredClone(row));
      if (next.id !== row.id || next.execution_id !== row.execution_id || JSON.stringify(next.plan) !== JSON.stringify(row.plan)) throw Error("Identidade/plano local imutável");
      for (const take of next.takes) {
        const old = row.takes.find(t => t.id === take.id);
        if (old && (old.media_id !== take.media_id || JSON.stringify(take.events.slice(0, old.events.length)) !== JSON.stringify(old.events) || (old.state !== "recording" && JSON.stringify(take) !== JSON.stringify({ ...old, accepted: take.accepted })))) throw Error("Transições anteriores são imutáveis");
        const media = await request(tx.objectStore("media").get(take.media_id)) as db.MediaItem | undefined;
        if (!media || media.execution_id !== id) throw Error("Mídia não pertence a esta vistoria");
        if (take.accepted && (media.state !== "saved" || media.excluded_reason || media.record.legibility !== "confirmed")) throw Error("Aceite o vídeo salvo antes de selecioná-lo");
      }
      if (row.takes.some(old => !next.takes.some(t => t.id === old.id))) throw Error("Tomadas anteriores devem ser preservadas");
      for (const evidence of Object.values(next.evidence)) {
        for (const mediaId of [evidence.startContext, evidence.startAlert, evidence.endContext, evidence.endAlert].filter(Boolean)) {
          if (!mediaId) continue;
          const media = await request(tx.objectStore("media").get(mediaId)) as db.MediaItem | undefined;
          if (!media || media.execution_id !== id || media.state !== "saved" || media.record.kind === "video" || media.excluded_reason) throw Error("Foto salva desta vistoria é obrigatória");
        }
      }
      if (next.state === "ready") {
        const issues = reviewIssues(next);
        if (issues.length) throw Error(issues.join(" "));
        for (const evidence of Object.values(next.evidence)) for (const id of [evidence.startContext, evidence.startAlert, evidence.endContext, evidence.endAlert].filter(Boolean)) {
          if (!id) continue;
          const photo = await request(tx.objectStore("media").get(id)) as db.MediaItem | undefined;
          if (photo?.record.legibility !== "confirmed") throw Error("Aceite as fotos antes de concluir");
        }
      }
      if (screenKey(next.screen) !== screenKey(row.screen)) {
        const flow = screens(next.plan), target = flow.findIndex(s => screenKey(s) === screenKey(next.screen)), current = flow.findIndex(s => screenKey(s) === screenKey(row.screen));
        if (target > current) for (const screen of flow.slice(0, target)) if ("segment" in screen && screen.kind !== "conditions") {
          const segment = next.plan.segments[screen.segment], evidence = segment ? next.evidence[segment.id] : undefined;
          for (const id of screen.kind === "start" ? [evidence?.startContext, evidence?.startBlock === "alert" ? evidence.startAlert : undefined] : [evidence?.endContext, evidence?.endBlock === "alert" ? evidence.endAlert : undefined]) {
            if (!id) continue;
            const photo = await request(tx.objectStore("media").get(id)) as db.MediaItem | undefined;
            if (photo?.record.legibility !== "confirmed") throw Error("Aceite as fotos antes de continuar");
          }
        }
      }
      const result = { ...next, version: 1 as const, revision: revision + 1 };
      store.put(result); await done; return result;
    } catch (error) { try { tx.abort(); } catch {} await done.catch(() => {}); throw error; }
  });
}
