import { buildArchive } from "./archive";
self.onmessage = async (
  event: MessageEvent<{ files: { name: string; blob: Blob }[]; manifest: Record<string, unknown> }>,
) => {
  try {
    self.postMessage(await buildArchive(event.data.files, event.data.manifest));
  } catch (e) {
    self.postMessage({ error: e instanceof Error ? e.message : String(e) });
  }
};

