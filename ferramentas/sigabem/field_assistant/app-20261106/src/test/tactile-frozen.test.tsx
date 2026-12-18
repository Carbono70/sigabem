import { afterEach, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { ExecutionPanel } from "../components/tactile/ExecutionPanel";
import type { Snapshot, Work } from "../lib/tactile/db";
import { FLOW } from "../lib/tactile/flow";

const spies = vi.hoisted(() => ({ save: vi.fn(), camera: vi.fn(), start: vi.fn(), event: vi.fn(), gps: vi.fn(), orientation: vi.fn() }));
vi.mock("@tanstack/react-router", () => ({ useBlocker: vi.fn() }));
vi.mock("../lib/tactile/db", () => ({ saveWork: spies.save, get: vi.fn(), all: vi.fn(async () => []) }));
vi.mock("../lib/tactile/capture", () => ({ Capture: class {
  preview = spies.camera; start = spies.start; closePreview() {} dispose() {}
}, attach: spies.camera }));
vi.mock("../lib/tactile/sensors", () => ({ SensorSession: class {
  data = {}; event = spies.event; requestGPS = spies.gps; requestOrientation = spies.orientation;
  setPolicy() {} stopGPS() {} stopOrientation() {} dispose() {} gap() {}
}, proximity: () => "incerto", distanceToSegment: () => null }));
vi.mock("../lib/tactile/device", () => ({ DEFAULT_DEVICE: { configured: true }, readDevice: async () => ({ configured: true, gps: true, compass: true }), sensorPolicy: () => ({}) }));
vi.mock("../components/tactile/LocationMap", () => ({ LocationMap: () => null }));
vi.mock("../components/tactile/CameraStep", () => ({ CameraStep: () => null }));
vi.mock("../components/tactile/EvidenceList", () => ({ EvidenceList: () => null }));
afterEach(() => { cleanup(); vi.clearAllMocks(); });
it("navigates all six frozen stages through footer and tabs without writes, sensors or camera", async () => {
  const s = { mission: { segments: [{ id: "seg", number: 1, geometry: { coordinates: [[0, 0], [1, 1]] } }], contexts: { seg: { direction: "A-B", start_description: "A", end_description: "B" } }, tile_cm: null, profile: { required_media: [] }, collection_requests: {} } } as unknown as Snapshot;
  const w = { id: "frozen", state: "finalized", stage: 0, presentation_version: 2, execution: { id: "frozen", segment_id: "seg", direction: "A-B", media: [], occurrences: [], answers: {}, missing_evidence: [], coverage: "unknown" } } as unknown as Work;
  render(<ExecutionPanel snapshot={s} initial={w} onChange={async () => {}} />);
  await waitFor(() => expect(screen.getByRole("button", { name: "Continuar revisão" })).toBeEnabled());
  for (let stage = 0; stage < 5; stage++) fireEvent.click(screen.getByRole("button", { name: "Continuar revisão" }));
  expect(screen.getByRole("heading", { name: "Revisar vistoria" })).toBeInTheDocument();
  for (let stage = 0; stage < 6; stage++) fireEvent.click(screen.getByRole("button", { name: `${FLOW[stage]} · ${stage + 1}/6` }));
  for (const spy of Object.values(spies)) expect(spy).not.toHaveBeenCalled();
});
