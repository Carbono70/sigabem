import { Capture } from "./capture";
import { SensorSession, type Sensors } from "./sensors";
import * as db from "./db";
import { createTraversal, readTraversal } from "./traversal-store";
import { TraversalController } from "./traversal-controller";
import type { TraversalPlan } from "./traversal-model";
import type { Mission } from "./contract";

/** Explicit internal adapter: caller supplies the owner and plan; no contract3 guessing. */
export async function openTraversalRuntime(options: {
  executionId: string; plan?: TraversalPlan; sensors?: Sensors;
  sensorPolicy?: Mission["collection"]; report: (message: string) => void;
}) {
  const existing = await readTraversal(options.executionId);
  const draft = existing ?? (options.plan ? await createTraversal(options.executionId, options.plan) : undefined);
  if (!draft) throw Error("Plano local ausente");
  const sensors = new SensorSession(options.executionId, options.sensors, undefined, options.sensorPolicy);
  let controller: TraversalController | undefined;
  let starting = false;
  const capture = new Capture(options.executionId, sensors, message => {
    options.report(message);
    if (controller?.draft.takes.at(-1)?.state === "recording" && !controller.busy && capture.recorder?.state !== "recording") {
      void controller.interrupted().catch(error => options.report(String(error)));
    }
  });
  controller = new TraversalController(draft, capture);
  if (existing?.state === "draft") await controller.resume();
  const flow = controller;
  return {
    controller: flow, capture, sensors,
    preview: (video: HTMLVideoElement) => capture.preview(video),
    async startTake() {
      if (starting || flow.busy) throw Error("Operação em andamento");
      starting = true;
      try { await capture.start(); } finally { starting = false; }
      // PreparedTraversal then invokes begin synchronously against Capture.observe.
    },
    confirmVideo: (id: string) => db.confirmMedia(id),
    dispose() { capture.dispose(); sensors.dispose(); },
  };
}
