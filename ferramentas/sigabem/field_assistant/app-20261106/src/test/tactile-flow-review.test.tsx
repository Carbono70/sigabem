import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { chooseBlock, explicitBlockChoice } from "../lib/tactile/block-choice";
import type { Mission } from "../lib/tactile/contract";
import type { Work, MediaItem, Snapshot } from "../lib/tactile/db";
import { ExecutionPanel } from "../components/tactile/ExecutionPanel";

const mocks = vi.hoisted(() => ({ save: vi.fn(), stop: vi.fn(), all: vi.fn(), confirm: vi.fn(), preview: vi.fn(), close: vi.fn() }));
vi.mock("@tanstack/react-router", () => ({ useBlocker: vi.fn() }));
vi.mock("../lib/tactile/db", () => ({ saveWork: mocks.save, get: vi.fn(), all: mocks.all, confirmMedia: mocks.confirm }));
vi.mock("../lib/tactile/capture", () => ({ Capture: class {
  stream = { active: true }; recorder = { state: "inactive" }; started = 0;
  async preview() { await mocks.preview(); this.stream.active = true; } async start() { this.recorder.state = "recording"; } async stop() { this.recorder.state = "inactive"; await mocks.stop(); }
  closePreview() { this.stream.active = false; mocks.close(); } dispose() {}
}, attach: vi.fn() }));
vi.mock("../lib/tactile/sensors", () => ({ SensorSession: class {
  data = { availability: { gps: {}, compass: {} }, steps: {} }; event() {} setPolicy() {} stopGPS() {} stopOrientation() {} dispose() {} gap() {}
}, proximity: () => "incerto", distanceToSegment: () => null }));
vi.mock("../lib/tactile/device", () => ({ DEFAULT_DEVICE: { configured: true }, readDevice: async () => ({ configured: true }), sensorPolicy: () => ({}) }));
vi.mock("../components/tactile/LocationMap", () => ({ LocationMap: () => null }));
afterEach(() => { cleanup(); vi.resetAllMocks(); });
const mission = { collection: { media: {}, answers: {}, sensors: {} }, segments: [{ id: "seg", number: 1, geometry: { coordinates: [[0, 0], [1, 1]] } }], contexts: { seg: { direction: "A-B", start_description: "A", end_description: "B" } }, profile: { required_media: [] }, collection_requests: {} } as unknown as Mission;
function work(direction: "A-B" | "B-A" = "A-B"): Work {
  return { id: "draft", state: "draft", stage: 2, presentation_version: 2, evidence_choices: { version: 1, selected: {} }, execution: { id: "draft", segment_id: "seg", direction, media: [], occurrences: [], answers: { start_alert: "absent" }, missing_evidence: [], coverage: "unknown" } } as unknown as Work;
}
describe("explicit block type only, no legacy reinterpretation", () => {
  it.each(["A-B", "B-A"] as const)("maps new choices to walking start/end %s", direction => {
    const w = work(direction), start = direction === "B-A" ? "B" : "A", end = start === "A" ? "B" : "A";
    const a = chooseBlock(w, mission, start, "alert");
    expect(a.execution.answers["start_alert"]).toBe("present");
    expect(explicitBlockChoice(a, mission, start)).toBe("alert");
    const d = chooseBlock(a, mission, end, "directional");
    expect(d.execution.answers["end_alert"]).toBe("absent");
    expect(explicitBlockChoice(d, mission, end)).toBe("directional");
    expect(d.execution.answers["start_alert"]).toBe("present");
    expect(w.block_choices).toBeUndefined();
  });
  it("does not infer directional from legacy absent or select for unknown", () => {
    const w = work(); expect(explicitBlockChoice(w, mission, "A")).toBeUndefined();
    w.execution.answers["start_alert"] = "unknown"; expect(explicitBlockChoice(w, mission, "A")).toBeUndefined();
    w.block_choices = { A: "directional" }; expect(explicitBlockChoice(w, mission, "A")).toBeUndefined();
  });
  it("cannot change frozen historical answers", () => {
    const w = work(); w.state = "finalized";
    expect(chooseBlock(w, mission, "A", "directional")).toBe(w);
    expect(w.block_choices).toBeUndefined();
  });
});
it("refreshes interrupted media after STOP failure so recovery is reachable without remount", async () => {
  mocks.save.mockResolvedValue(undefined); mocks.all.mockResolvedValue([]);
  const broken = { id: "clip", execution_id: "draft", state: "interrupted", chunks: 1, bytes: 12, record: { kind: "video", endpoint: null, legibility: "unconfirmed" } } as MediaItem;
  mocks.stop.mockImplementation(async () => { mocks.all.mockResolvedValue([broken]); throw Error("Échec simulé de sauvegarde du clip"); });
  render(<ExecutionPanel snapshot={{ mission } as Snapshot} initial={work()} onChange={async () => {}} />);
  await waitFor(() => expect(screen.getByRole("button", { name: "Gravar vídeo" })).toBeEnabled());
  fireEvent.click(screen.getByRole("button", { name: "Gravar vídeo" }));
  await waitFor(() => expect(screen.getByRole("button", { name: "Parar filmagem" })).toBeEnabled());
  fireEvent.click(screen.getByRole("button", { name: "Parar filmagem" }));
  await waitFor(() => expect(screen.getByRole("button", { name: "Recuperar chunks guardados" })).toBeVisible());
  expect(screen.getByRole("button", { name: /^Continuar$/ })).toBeDisabled();
  expect(mocks.stop).toHaveBeenCalledOnce();
});
it("retries a failed autosave without a requireSaved precondition", async () => {
  mocks.save.mockRejectedValueOnce(Error("Falha local simulada")).mockResolvedValue(undefined); mocks.all.mockResolvedValue([]);
  const w = work(); w.stage = 1;
  render(<ExecutionPanel snapshot={{ mission } as Snapshot} initial={w} onChange={async () => {}} />);
  await waitFor(() => expect(screen.getByRole("button", { name: "Alerta" })).toBeEnabled());
  fireEvent.click(screen.getByRole("button", { name: "Alerta" }));
  await waitFor(() => expect(screen.getByRole("button", { name: "Tentar salvar novamente" })).toBeEnabled());
  fireEvent.click(screen.getByRole("button", { name: "Tentar salvar novamente" }));
  await waitFor(() => expect(screen.queryByRole("button", { name: "Tentar salvar novamente" })).toBeNull());
  expect(mocks.save).toHaveBeenLastCalledWith(expect.objectContaining({ execution: expect.objectContaining({ answers: expect.objectContaining({ start_alert: "present" }) }), sensors: { availability: { gps: {}, compass: {} }, steps: {} } }));
});
it.each([1, 3])("auto-opens editable photo stage %s once, close survives autosave/rerender, explicit reopen works", async stage => {
  mocks.save.mockResolvedValue(undefined); mocks.all.mockResolvedValue([]);
  const w = work(); w.stage = stage;
  const props = { snapshot: { mission } as Snapshot, initial: w, onChange: async () => {} };
  const ui = render(<ExecutionPanel {...props} />);
  await waitFor(() => expect(screen.getByRole("button", { name: "Fechar câmera" })).toBeEnabled());
  expect(mocks.preview).toHaveBeenCalledOnce();
  fireEvent.click(screen.getByRole("button", { name: "Fechar câmera" }));
  fireEvent.click(screen.getByRole("button", { name: "Direcional" }));
  ui.rerender(<ExecutionPanel {...props} />);
  await waitFor(() => expect(mocks.save).toHaveBeenCalled());
  expect(mocks.preview).toHaveBeenCalledOnce();
  expect(screen.getByRole("button", { name: "Reabrir câmera" })).toHaveAttribute("aria-pressed", "false");
  fireEvent.click(screen.getByRole("button", { name: "Reabrir câmera" }));
  await waitFor(() => expect(mocks.preview).toHaveBeenCalledTimes(2));
});
it("denied auto preview offers actionable reopen without a retry loop", async () => {
  mocks.save.mockResolvedValue(undefined); mocks.all.mockResolvedValue([]); mocks.preview.mockRejectedValueOnce(Error("Permission denied"));
  const w = work(); w.stage = 1;
  render(<ExecutionPanel snapshot={{ mission } as Snapshot} initial={w} onChange={async () => {}} />);
  await waitFor(() => expect(screen.getByRole("alert")).toHaveTextContent("Permission denied"));
  expect(mocks.preview).toHaveBeenCalledOnce();
  fireEvent.click(screen.getByRole("button", { name: "Reabrir câmera" }));
  await waitFor(() => expect(screen.getByRole("button", { name: "Fechar câmera" })).toBeEnabled());
  expect(mocks.preview).toHaveBeenCalledTimes(2);
});
it.each([1, 3])("frozen photo stage %s never requests camera", async stage => {
  mocks.all.mockResolvedValue([]); const w = work(); w.stage = stage; w.state = "prepared";
  render(<ExecutionPanel snapshot={{ mission } as Snapshot} initial={w} onChange={async () => {}} />);
  await waitFor(() => expect(screen.getByText("Somente leitura — câmera desligada.")).toBeVisible());
  expect(mocks.preview).not.toHaveBeenCalled(); expect(screen.queryByRole("button", { name: "Reabrir câmera" })).toBeNull();
});
