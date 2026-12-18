import { describe, expect, it } from "vitest";
import { collapseEquivalentRouteChoices, selectedRouteTitle } from "../lib/route-choice-presentation";
import { startability } from "../lib/navigation";
import { sharedPathManifest } from "./route-choice-presentation-fixture";

const ids = (m: ReturnType<typeof sharedPathManifest>) => collapseEquivalentRouteChoices(m, m.routes).map(route => route.id);

describe("conservative route presentation equivalence", () => {
  it("collapses only generated-id aliases of the same complete path, preserving all source routes", () => {
    const m = sharedPathManifest();
    const before = JSON.stringify(m);
    expect(m.routes).toHaveLength(8);
    expect(ids(m)).toEqual(["path-0-alias-0", "path-1-alias-0", "path-2-alias-0", "path-3-alias-0"]);
    expect(JSON.stringify(m)).toBe(before);
    expect(m.routes.map(route => route.title).some(title => title.includes("SPA"))).toBe(true);
    expect(m.routes.every(route => selectedRouteTitle(m, route) === "Bloco N fictício → Praça fictícia")).toBe(true);
  });

  it("keeps six choices when two of four aliased pairs have different instruction texts", () => {
    const m = sharedPathManifest();
    for (const path of [1, 2]) {
      m.instructions.find(item => item.id === `instruction-path-${path}-alias-1`)!.text = `Instrução específica fictícia da variante ${path}.`;
    }
    const before = JSON.stringify(m);
    expect(ids(m)).toHaveLength(6);
    expect(ids(m)).toContain("path-1-alias-1");
    expect(ids(m)).toContain("path-2-alias-1");
    expect(JSON.stringify(m)).toBe(before);
    expect(m.routes.every(route => selectedRouteTitle(m, route) === "Bloco N fictício → Praça fictícia")).toBe(true);
  });

  it("keeps distinct instructions, conditions, approvals and oriented paths separately visible", () => {
    const instruction = sharedPathManifest();
    instruction.instructions.find(item => item.id === "instruction-path-0-alias-1")!.text = "Texto diferente fictício.";
    expect(ids(instruction)).toHaveLength(5);

    const risk = sharedPathManifest();
    risk.routes.find(route => route.id === "path-0-alias-1")!.conditions = [{ code: "vehicles", status: "present" }];
    expect(ids(risk)).toHaveLength(5);

    const approval = sharedPathManifest();
    const draft = approval.routes.find(route => route.id === "path-0-alias-1")!;
    draft.status = "draft";
    expect(ids(approval)).toHaveLength(5);
    expect(startability(approval, approval.routes.find(route => route.id === "path-0-alias-0")!).ok).toBe(true);
    expect(startability(approval, draft).ok).toBe(false);

    const path = sharedPathManifest();
    path.routes.find(route => route.id === "path-0-alias-1")!["oriented_path"] = [{ segment_id: "segment-0", direction: "reverse" }];
    expect(ids(path)).toHaveLength(5);
  });

  it("does not ignore a narrative phase or its review state when comparing aliases", () => {
    const m = sharedPathManifest();
    m.navigation_texts = {
      contract_version: "navigation-texts-v1", schema_version: 1,
      entries: [{
        id: "generated-text", revision: 1, target_type: "route", target_id: "path-0-alias-1",
        purpose: "arrival_guidance", support_profile: "visual", language: "pt-BR",
        text: "Chegada fictícia em revisão.", text_hash: "a".repeat(64), orientation_basis: "fixture",
        review_status: "draft", fact_check_status: "unverified", conditions: [], evidence_refs: [], source_refs: [], review_notes: [],
      }], bindings: [],
    };
    expect(ids(m)).toHaveLength(5);
  });

  it("preserves a specific imported title when locality context exists", () => {
    const m = sharedPathManifest();
    m.locality_navigation = { schema_version: 1, localities: [], accesses: [], services: [] };
    expect(selectedRouteTitle(m, m.routes[0]!)).toBe(m.routes[0]!.title);
    expect(collapseEquivalentRouteChoices(m, m.routes)).toHaveLength(8);
  });
});
