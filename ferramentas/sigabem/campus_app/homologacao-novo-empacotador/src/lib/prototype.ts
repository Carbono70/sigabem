import type { Manifest, PoiId } from "./package/schema";
import { accessAllowed } from './package/localities';
import { nextConfirmableIndex, type Session, type ReadingGroup } from "./navigation";
import type { Instruction } from "./package/schema";

export function mapName(m: Manifest): string {
  return m.map_name?.trim() || m.title?.trim() || m.campus_id.replace(/[_-]+/g, " ");
}
export function validPair(m: Manifest, origin: string, destination: string): origin is PoiId {
  const o = m.pois.find(p => p.id === origin);
  const d = m.pois.find(p => p.id === destination);
  return !!o && !!d && origin !== destination && accessAllowed(m,origin,false) && accessAllowed(m,destination,true);
}
export function migrateSession(raw: string | null): Session | null {
  try {
    const s = JSON.parse(raw ?? "null");
    if (!s || typeof s.packageId !== "string" || typeof s.packageVersion !== "string" || typeof s.routeId !== "string" || !Number.isInteger(s.consultIndex) || s.consultIndex < 0 || !Number.isInteger(s.confirmedIndex) || s.confirmedIndex < -1) return null;
    return { ...s, paused: s.paused === true, arrived: s.arrived === true, finalized: s.finalized === true, mode: ["trecho", "detalhado", "completo"].includes(s.mode) ? s.mode : "detalhado", purpose: s.purpose === "interface_test" ? "interface_test" : "guidance" };
  } catch { return null; }
}
/** Current physical reading stage, independent of the consulted/reviewed stage. */
export function currentStage(s: Session, steps: Instruction[], groups: ReadingGroup[]): number {
  if (s.mode === "completo") return 0;
  if (s.mode === "trecho") {
    const i = nextConfirmableIndex(s, steps, groups);
    return groups.find(g => g.indices.includes(i))?.indices[0] ?? groups.at(-1)?.indices[0] ?? 0;
  }
  return Math.min(s.confirmedIndex + 1, Math.max(0, steps.length - 1));
}

/** Lock spans validation and consent; cancellation never clears a session or commits. */
export function createLocalMutationGuard() {
  let busy = false;
  return {
    isBusy: () => busy,
    async run<T>(prepare: () => Promise<T>, active: () => boolean, confirm: () => Promise<boolean>, end: () => void | (() => void), commit: (value: T) => Promise<void>): Promise<T | null> {
      if (busy) throw new Error("Aguarde a operação em andamento.");
      busy = true;
      try {
        const value = await prepare();
        let rollback: void | (() => void) = undefined;
        if (active()) { if (!(await confirm())) return null; rollback = end(); }
        try { await commit(value); } catch (error) { if (typeof rollback === "function") rollback(); throw error; }
        return value;
      } finally { busy = false; }
    },
  };
}

