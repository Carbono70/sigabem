import type { Work } from "./db";
import type { Mission } from "./contract";
import { walkingAlert } from "./presentation";

export type BlockChoice = "alert" | "directional";
export function blockAnswerKey(mission: Mission, work: Work, point: "A" | "B") {
  const start = work.execution.direction === "B-A" ? "B" : "A";
  return mission.collection ? `${point === start ? "start" : "end"}_alert` : `alert_${point}`;
}
export function explicitBlockChoice(work: Work, mission: Mission, point: "A" | "B") {
  const choice = work.block_choices?.[point];
  const answer = walkingAlert(mission, work.execution, point);
  return (choice === "alert" && answer === "present") || (choice === "directional" && answer === "absent") ? choice : undefined;
}
export function chooseBlock(work: Work, mission: Mission, point: "A" | "B", choice: BlockChoice): Work {
  if (work.state !== "draft") return work;
  return { ...work, block_choices: { ...work.block_choices, [point]: choice }, execution: { ...work.execution,
    answers: { ...work.execution.answers, [blockAnswerKey(mission, work, point)]: choice === "alert" ? "present" : "absent" } } };
}
