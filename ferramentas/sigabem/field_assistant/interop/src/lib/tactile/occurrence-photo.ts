/** Presentation ownership only: canceled captures retain bytes but cannot select them. */
export type PhotoResult = "selected" | "discarded";
export class OccurrencePhotoSelection {
  private revision = 0;
  private active = true;
  private capturing = false;
  invalidate() { this.revision++; }
  dispose() { this.active = false; this.invalidate(); }
  activate() { this.active = true; }
  current() {
    const revision = this.revision;
    return () => this.active && revision === this.revision;
  }
  begin() {
    if (this.capturing || !this.active) return null;
    this.capturing = true;
    this.invalidate();
    return this.current();
  }
  finish() { this.capturing = false; }
}
