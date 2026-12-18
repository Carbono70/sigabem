import { navigationIssues, reviewIssues, type LocalScreen, type Passage, type SegmentEvidence, type TraversalDraft } from "./traversal-model";
import { readTraversal, updateTraversal } from "./traversal-store";
export type TakeObservation = { media_id: string; media_t_ms: number; observed_at: string };
export type TraversalCapture = { observe: () => TakeObservation | null; origin?: () => TakeObservation | null; stop: (observed?: number) => Promise<void> };
export type TraversalPersistence = { update: typeof updateTraversal; read: typeof readTraversal };
const storage: TraversalPersistence = { update: updateTraversal, read: readTraversal };
/** Commands capture time synchronously; their transactional work is serialized separately. */
export class TraversalController {
  draft: TraversalDraft;
  error: string | null = null;
  busy = false;
  private tail: Promise<unknown> = Promise.resolve();
  private pending: Passage | undefined;
  private activeTake: string | undefined;
  private stopped = false;
  private persistenceFailed = false;
  private retainedEdit: ((row: TraversalDraft) => TraversalDraft) | undefined;
  private stopCompletion: Promise<void> | undefined;
  private listeners = new Set<() => void>();
  private evidenceQueue: { segmentId:string; patch:(value:SegmentEvidence)=>SegmentEvidence }[] = [];
  private evidenceFailed = false;
  private optimisticEvidence = new Map<string,SegmentEvidence>();
  evidence(segmentId:string) { return this.optimisticEvidence.get(segmentId) ?? this.draft.evidence[segmentId] ?? { answers:{} }; }
  patchEvidence(segmentId:string, patch:(value:SegmentEvidence)=>SegmentEvidence) {
    if (this.draft.state !== 'draft') return Promise.reject(Error('Vistoria congelada'));
    this.optimisticEvidence.set(segmentId,patch(structuredClone(this.evidence(segmentId))));
    this.evidenceQueue.push({segmentId,patch});this.notify();
    return this.command(() => this.drainEvidence());
  }
  private async drainEvidence(retry=false) {
    if((this.evidenceFailed || this.persistenceFailed) && !retry) throw Error('Edições retidas; tente salvar novamente');
    while(this.evidenceQueue.length) {
      const entry=this.evidenceQueue[0];if(!entry)break;
      try { await this.edit(row=>({ ...row,evidence:{...row.evidence,[entry.segmentId]:entry.patch(structuredClone(row.evidence[entry.segmentId] ?? {answers:{}}))} })); }
      catch(error) { this.evidenceFailed=true;throw error; }
      this.evidenceQueue.shift();
    }
    this.evidenceFailed=false;this.optimisticEvidence.clear();this.notify();
  }
  markOccurrence() {
    if(this.busy || this.pending || this.saveFailed || this.stopped) return Promise.reject(Error('Ocorrência indisponível durante salvamento/passagem'));
    const observation=this.capture.observe(),take=this.draft.takes.find(t=>t.id===this.activeTake);
    const segment=take ? this.draft.plan.segments[take.position] : undefined;
    if(!observation || !take || !segment || observation.media_id!==take.media_id) return Promise.reject(Error('Inicie a gravação para marcar ocorrência'));
    const occurrence={description:'Ocorrência marcada durante a filmagem',media_id:observation.media_id,seconds:observation.media_t_ms/1000};
    return this.patchEvidence(segment.id,value=>({...value,occurrences:[...(value.occurrences ?? []),occurrence]}));
  }
  subscribe(listener: () => void) { this.listeners.add(listener); return () => { this.listeners.delete(listener); }; }
  private notify() { this.changed(); this.listeners.forEach(listener => listener()); }
  get saveFailed() { return this.persistenceFailed || this.evidenceFailed; }
  get pendingPassage() { return this.pending !== undefined; }
  async flush() { await this.tail; if (this.saveFailed) throw Error("Resolva o salvamento antes de continuar"); }
  constructor(draft: TraversalDraft, private capture: TraversalCapture, private changed: () => void = () => {}, private persistence = storage) {
    this.draft = draft;
    // A new controller never resurrects a recording clock from a previous page.
  }
  private async edit(edit: (row: TraversalDraft) => TraversalDraft) {
    try { this.draft = await this.persistence.update(this.draft.id, this.draft.revision, edit); }
    catch (error) { this.retainedEdit = edit; this.persistenceFailed = true; throw error; }
    this.retainedEdit = undefined;
    if (!this.pending) { this.persistenceFailed = false; this.error = null; }
    this.notify();
  }
  private command(action: () => Promise<void>) {
    this.busy = true; this.notify();
    const result = this.tail.then(action).catch(error => {
      this.error = error instanceof Error ? error.message : String(error); this.notify(); throw error;
    });
    this.tail = result.catch(() => {});
    void result.finally(() => { if (this.tail === settled) { this.busy = false; this.notify(); } }).catch(() => {});
    const settled = this.tail;
    return result;
  }
  async resume() {
    return this.command(async () => {
      await this.edit(row => ({ ...row, takes: row.takes.map(t => t.state === "recording" ? { ...t, state: "interrupted", accepted: false } : t) }));
      this.activeTake = undefined;
      this.pending = undefined; this.persistenceFailed = false; this.error = null; this.notify();
    });
  }
  begin() {
    if (this.busy || this.activeTake) return Promise.reject(Error("Tomada em andamento"));
    if (this.saveFailed || !this.draft.located) return Promise.reject(Error("Confirme a localização e resolva o salvamento"));
    const observation = this.capture.origin?.() ?? this.capture.observe();
    if (!observation) return Promise.reject(Error("Inicie a gravação explicitamente"));
    const id = crypto.randomUUID();
    if (this.draft.takes.length >= 20) return Promise.reject(Error("Limite de 20 tomadas; crie nova coleta preservando esta."));
    this.error = null;
    this.activeTake = id; this.stopped = false; this.stopCompletion = undefined;
    const event: Passage = { ...observation, media_t_ms: 0, id: crypto.randomUUID(), position: 0, kind: "begin" };
    return this.command(async () => {
      try {
        await this.edit(row => ({ ...row, selectedTake: undefined, takes: [...row.takes, { id, media_id: observation.media_id, state: "recording", position: 0, events: [event], accepted: false }] }));
      } catch (error) {
        this.stopped = true; this.activeTake = undefined;
        const stoppedDraft = this.retainedEdit;
        this.retainedEdit = stoppedDraft ? row => ({ ...stoppedDraft(row), takes: stoppedDraft(row).takes.map(t => t.id === id ? { ...t, state: "interrupted", accepted: false } : t) }) : undefined;
        await this.capture.stop().catch(() => {}); throw error;
      }
    });
  }
  pass() {
    if (this.busy || this.pending) return this.tail.then(() => {}); // Duplicate gesture is idempotent.
    if (this.saveFailed || this.stopped || !this.activeTake) return Promise.reject(Error("Tomada indisponível; resolva a pendência"));
    const take = this.draft.takes.find(t => t.id === this.activeTake);
    const observation = this.capture.observe();
    if (!take || !observation || observation.media_id !== take.media_id) return Promise.reject(Error("Relógio da tomada indisponível"));
    const last = take.position === this.draft.plan.segments.length - 1;
    const event: Passage = { ...observation, id: crypto.randomUUID(), position: take.position, kind: last ? "finish" : "next" };
    event.media_t_ms = Math.floor(event.media_t_ms);
    const segment=this.draft.plan.segments[take.position];
    const marks=segment ? this.evidence(segment.id).occurrences ?? [] : [];
    if(marks.some(o=>o.media_id===take.media_id && o.seconds!==undefined && o.seconds*1000 >= event.media_t_ms)) return Promise.reject(Error('Aguarde o relógio avançar após a ocorrência antes da passagem.'));
    if (event.media_t_ms <= (take.events.at(-1)?.media_t_ms ?? 0)) return Promise.reject(Error("Aguarde o relógio avançar antes de marcar a passagem."));
    this.pending = event;
    // Last-segment STOP freezes the media endpoint now, not after the ledger transaction.
    const stop = last ? this.capture.stop(event.media_t_ms) : Promise.resolve();
    if (last) this.stopCompletion = stop;
    void stop.catch(() => {});
    if (last) this.stopped = true;
    return this.command(async () => {
      if (last) {
        try { await stop; } catch (error) {
          this.stopCompletion = undefined;
          const id = this.activeTake;
          await this.edit(row => ({ ...row, takes: row.takes.map(t => t.id === id ? { ...t, pending: event, state: "interrupted", accepted: false } : t) }));
          this.activeTake = undefined;
          this.pending = undefined;
          throw error;
        }
      } // Recorder freezes synchronously; storage then serializes with the ledger.
      await this.persistPassage(event);
      try { await stop; } catch (error) {
        await this.edit(row => ({ ...row, takes: row.takes.map(t => t.media_id === event.media_id ? { ...t, state: "interrupted", accepted: false } : t) }));
        throw error;
      }
    });
  }
  clearCaptureError() {
    if (!this.persistenceFailed && !this.pending) { this.error = null; this.notify(); }
  }
  private async persistPassage(event: Passage) {
    // Capture.stop owns media finalization under the same local lock. Do not race it.
    if (this.stopCompletion) await this.stopCompletion;
    const id = this.activeTake;
    await this.edit(row => ({ ...row, takes: row.takes.map(t => t.id === id ? { ...t, pending: event } : t) }));
    await this.edit(row => ({ ...row, takes: row.takes.map(t => {
      if (t.id !== id) return t;
      if (t.events.some(e => e.id === event.id)) return { ...t, pending: undefined };
      if (t.state !== "recording" || t.position !== event.position || event.media_id !== t.media_id || event.media_t_ms <= (t.events.at(-1)?.media_t_ms ?? 0)) throw Error("Passagem fora da ordem");
      return { ...t, pending: undefined, events: [...t.events, event], position: event.kind === "next" ? t.position + 1 : t.position, state: event.kind === "finish" ? "stopped" : t.state };
    }) }));
    this.pending = undefined;
    if (event.kind === "finish") this.activeTake = undefined;
    this.error = null; this.notify();
    this.persistenceFailed = false;
  }
  retry() {
    if (this.busy) return this.tail.then(() => {});
    if(this.evidenceQueue.length) return this.command(()=>this.drainEvidence(true));
    const event = this.pending;
    if (!event) {
      const edit = this.retainedEdit;
      if (!edit) return Promise.reject(Error("Reabra o percurso para conferir a falha"));
      return this.command(async () => { await this.edit(edit); this.persistenceFailed = false; this.error = null; this.notify(); });
    }
    return this.command(async () => {
      await this.persistPassage(event);
      if (this.stopped && event.kind !== "finish") await this.interruptLedger();
    });
  }
  stop() {
    if (this.stopped) return this.tail.then(() => {});
    this.stopped = true;
    const stop = this.capture.stop(); this.stopCompletion = stop; void stop.catch(() => {});
    return this.command(async () => { try { await stop; } finally { await this.interruptLedger(); } });
  }
  /** Called by the capture owner on unexpected termination; preserves known marks, no invented endpoint. */
  interrupted() {
    this.stopped = true;
    return this.command(() => this.interruptLedger());
  }
  private async interruptLedger() {
    const id = this.activeTake;
    await this.edit(row => ({ ...row, takes: row.takes.map(t => t.id === id ? { ...t, state: "interrupted", accepted: false } : t) }));
    if (!this.pending) this.activeTake = undefined;
  }
  confirmLocation() { return this.command(() => this.edit(row => ({ ...row, located: true }))); }
  accept(id: string) {
    const take = this.draft.takes.find(t => t.id === id);
    if (!take || take.state !== "stopped" || take.events.at(-1)?.kind !== "finish") return Promise.reject(Error("Tomada incompleta"));
    return this.command(async () => {
      if (this.persistenceFailed || this.pending) throw Error("Resolva o salvamento antes de aceitar");
      await this.edit(row => {
        const take = row.takes.find(t => t.id === id);
        if (!take || take.state !== "stopped" || take.events.at(-1)?.kind !== "finish") throw Error("Tomada incompleta");
        return { ...row, selectedTake: id, takes: row.takes.map(t => t.id === id ? { ...t, accepted: true } : t) };
      });
    });
  }
  saveEvidence(segmentId: string, evidence: SegmentEvidence) {
    return this.command(() => this.edit(row => {
      if (!row.plan.segments.some(s => s.id === segmentId)) throw Error("Segmento fora do percurso");
      return { ...row, evidence: { ...row.evidence, [segmentId]: structuredClone(evidence) } };
    }));
  }
  saveSensors(sensors: import("./sensors").Sensors) {
    if (this.pending || this.saveFailed || this.busy) return Promise.resolve();
    return this.command(() => this.edit(row => ({ ...row, sensors: structuredClone(sensors) })));
  }
  navigate(screen: LocalScreen) {
    const issues = navigationIssues(this.draft, screen);
    if (issues.length) return Promise.reject(Error(issues.join(" ")));
    return this.command(async () => {
      if (this.saveFailed || this.pending) throw Error("Resolva o salvamento antes de continuar");
      await this.edit(row => { const issues = navigationIssues(row, screen); if (issues.length) throw Error(issues.join(" ")); return { ...row, screen }; });
    });
  }
  ready() {
    const issues = reviewIssues(this.draft);
    if (issues.length) return Promise.reject(Error(issues.join(" ")));
    return this.command(async () => {
      if (this.saveFailed || this.pending) throw Error("Resolva o salvamento antes de concluir");
      await this.edit(row => { const issues = reviewIssues(row); if (issues.length) throw Error(issues.join(" ")); return { ...row, state: "ready" }; });
    });
  }
}
