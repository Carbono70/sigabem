import { describe, expect, it } from "vitest";
import type { Work, MediaItem } from "../lib/tactile/db";
import type { Mission } from "../lib/tactile/contract";
import { chosenPhoto, endpointProblem, navigationProblem, videoProblem } from "../lib/tactile/evidence-gates";
import { featureName, packageHasNames } from "../lib/tactile/map-presentation";
const mission = { collection: {} } as Mission;
function work(direction: "A-B" | "B-A" = "A-B"): Work {
  return { state: "draft", evidence_choices: { version: 1, selected: { video: "clip" } }, execution: { direction, answers: { start_alert: "absent", end_alert: "absent" } } } as unknown as Work;
}
function media(id: string, endpoint: "A" | "B" | null, purpose: "alert" | "context" | "video", accepted = true): MediaItem {
  return { id, state: "saved", record: { endpoint, purpose, kind: purpose === "video" ? "video" : "start_photo", legibility: accepted ? "confirmed" : "unconfirmed" } } as MediaItem;
}
describe("new draft evidence gates, never legacy reinterpretation", () => {
  it("unknown needs explicit response", () => { const w = work(); w.execution.answers["start_alert"] = "unknown"; expect(endpointProblem(w, mission, [], "A")).toContain("Responda"); });
  it("absent dispenses blocks but needs accepted path", () => { expect(endpointProblem(work(), mission, [media("path", "A", "context")], "A")).toBeNull(); expect(endpointProblem(work(), mission, [media("path", "A", "context", false)], "A")).toContain("caminho"); });
  it("present requires accepted blocks", () => { const w = work(); w.execution.answers["start_alert"] = "present"; expect(endpointProblem(w, mission, [media("path", "A", "context")], "A")).toContain("blocos"); expect(endpointProblem(w, mission, [media("path", "A", "context"), media("blocks", "A", "alert")], "A")).toBeNull(); });
  it("B-A checks B using walking start answer", () => { expect(endpointProblem(work("B-A"), mission, [media("path", "B", "context")], "B")).toBeNull(); });
  it("retake invalidates chosen acceptance without deleting original", () => { const w = work(); w.evidence_choices = { version: 1, selected: { "A:context": null } }; const original = media("old", "A", "context"); expect(chosenPhoto(w, [original], "A", "context")).toBeUndefined(); expect(endpointProblem(w, mission, [original], "A")).toContain("caminho"); expect(original.record.legibility).toBe("confirmed"); });
  it("new unaccepted photo cannot reuse old accepted photo", () => { expect(endpointProblem(work(), mission, [media("old", "A", "context"), media("new", "A", "context", false)], "A")).toContain("caminho"); });
  it("tabs and finalization gate each required preceding stage", () => { const w = work(); expect(navigationProblem(w, mission, [], 5)?.stage).toBe(1); const items = [media("path", "A", "context")]; expect(navigationProblem(w, mission, items, 5)?.stage).toBe(2); items.push(media("clip", null, "video")); expect(navigationProblem(w, mission, items, 5)?.stage).toBe(3); items.push(media("end", "B", "context")); expect(navigationProblem(w, mission, items, 5)).toBeNull(); });
  it("video must be chosen and accepted", () => { expect(videoProblem(work(), [media("clip", null, "video", false)])).toContain("aceite"); expect(videoProblem(work(), [media("clip", null, "video")])).toBeNull(); });
  it("interrupted retry cannot bypass with old accepted clip", () => { const broken = media("new", null, "video"); broken.state = "interrupted"; expect(videoProblem(work(), [media("clip", null, "video"), broken])).toContain("recupere"); broken.excluded_reason = "Decisão explícita"; expect(videoProblem(work(), [media("clip", null, "video"), broken])).toBeNull(); });
  it("legacy and frozen do not gain gates", () => { const legacy = work(); delete legacy.evidence_choices; expect(navigationProblem(legacy, mission, [], 5)).toBeNull(); const frozen = work(); frozen.state = "finalized"; expect(navigationProblem(frozen, mission, [], 5)).toBeNull(); });
});
describe("actual package names only", () => {
  it("keeps supplied name and Portuguese names without inventing from IDs", () => { expect(featureName({ nome: "  Edificação fornecida  " })).toBe("Edificação fornecida"); expect(featureName({ id: "UFF-99", number: 1 })).toBe(""); });
  it("detects unnamed package and named geometries", () => { expect(packageHasNames({ features: [{ properties: { number: 1 } }] })).toBe(false); expect(packageHasNames({ features: [{ properties: { name: "Nome fornecido" } }] })).toBe(true); });
});
