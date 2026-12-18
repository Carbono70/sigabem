import { expect, it } from "vitest";
import { conditionIssues, CONDITION_FIELDS } from "../lib/tactile/condition-validation";
import { navigationProblem, completionProblem } from "../lib/tactile/evidence-gates";
import type { Work } from "../lib/tactile/db";
import type { Mission } from "../lib/tactile/contract";
const unknown = Object.fromEntries(Object.keys(CONDITION_FIELDS).map(k => [k, "unknown"]));
it.each(Object.keys(CONDITION_FIELDS))("%s absent/empty/whitespace fails; explicit unknown answers", key => {
  expect(conditionIssues(unknown)).toEqual([]);
  for (const value of [undefined, "", "   "]) {
    const a = { ...unknown }; if (value === undefined) delete a[key]; else a[key] = value;
    expect(conditionIssues(a).map(i => i.key)).toContain(key);
  }
});
it.each(["mission", "measured", "reported"])("%s requires numeric dimension 5..100", source => {
  for (const value of ["", " ", "2", "101", "25,", "abc"]) expect(conditionIssues({ ...unknown, tile_size_source: source, tile_size_cm: value }).map(i => i.key)).toContain("tile_size_cm");
  for (const value of ["5", "100", "25.5", "25,5"]) expect(conditionIssues({ ...unknown, tile_size_source: source, tile_size_cm: value })).toEqual([]);
  expect(conditionIssues({ ...unknown, tile_size_cm: "" })).toEqual([]);
});
it("new review tab and finalize share conditions gate; frozen and unmarked history stay literal", () => {
  const w = { state: "draft", complete_flow: { version: 1, completed: [0,1,2,3,4] }, execution: { direction: "A-B", answers: {} } } as unknown as Work;
  const m = {} as Mission;
  expect(navigationProblem(w, m, [], 5)?.stage).toBe(4);
  expect(completionProblem(w, m, [])).toContain("Umidade");
  expect(navigationProblem(w, m, [], 4)).toBeNull();
  w.state = "prepared"; expect(navigationProblem(w, m, [], 5)).toBeNull(); expect(completionProblem(w, m, [])).toBeNull();
  w.state = "draft"; delete w.complete_flow; expect(navigationProblem(w, m, [], 5)).toBeNull();
});
