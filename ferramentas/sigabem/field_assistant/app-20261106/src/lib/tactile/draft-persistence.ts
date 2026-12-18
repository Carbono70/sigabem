/** Keep failed edits in memory, fail closed until explicit retry, and never freeze stale data. */
export class DraftPersistence<T> {
  private tail: Promise<boolean> = Promise.resolve(true);
  private latest: T | undefined;
  error: string | null = null;
  constructor(private write: (value: T) => Promise<void>, private changed: (error: string | null) => void, private saving: (pending: boolean) => void = () => {}) {}
  save(value: T): Promise<boolean> {
    this.latest = value;
    this.saving(true);
    this.tail = this.tail.then(async () => {
      if (this.error) return false;
      try { await this.write(value); return true; }
      catch (error) {
        this.error = error instanceof Error ? error.message : String(error);
        this.changed(this.error); return false;
      }
    });
    const current = this.tail;
    void current.then(() => { if (this.tail === current) this.saving(false); });
    return current;
  }
  async requireSaved() {
    if (!(await this.tail) || this.error) throw Error("Alterações não salvas. Tente salvar novamente antes de continuar.");
  }
  async retry(value: T) {
    await this.tail;
    this.latest = value;
    this.error = null;
    const saved = await this.save(this.latest);
    if (saved) this.changed(null);
    return saved;
  }
}
