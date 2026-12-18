// @vitest-environment node
import "fake-indexeddb/auto";
import { readFileSync } from "node:fs";
import { createHash } from "node:crypto";
import { beforeEach, afterEach, it, expect, vi } from "vitest";
import { unzipSync } from "fflate";
import * as db from "../lib/tactile/db";
import { parsePackage, type Media } from "../lib/tactile/contract";
import { stableStringify } from "../lib/contract";
import { diagnoseExecution, recoverPhoto, RECOVERY_LIMIT } from "../lib/tactile/integrity";
import { prepare } from "../lib/tactile/export";
import { buildArchive } from "../lib/tactile/archive";

const MiB = 1024 * 1024;
const oracle = (b: Uint8Array) => createHash("sha256").update(b).digest("hex");
beforeEach(async () => {
  await db.closeDb();
  await new Promise<void>((res) => { const r = indexedDB.deleteDatabase(db.DB_NAME); r.onsuccess = () => res(); });
  vi.stubGlobal("Worker", class { onmessage?: (e: { data: unknown }) => void; onerror: unknown; terminate() {}
    postMessage(d: { files: Parameters<typeof buildArchive>[0]; manifest: Parameters<typeof buildArchive>[1] }) { void buildArchive(d.files, d.manifest).then((r) => this.onmessage?.({ data: r })); } });
});
afterEach(async () => { await db.closeDb(); vi.unstubAllGlobals(); });

function bytes(n: number, seed: number) { const b = new Uint8Array(n); for (let i = 0; i < n; i++) b[i] = (i * 31 + seed * 7 + (i >> 9)) & 255; return b; }

/** Old storage path: slices + in-session hash, then WebKit-style whole-source rows after reload. */
async function oldPhoto(original: Uint8Array, persisted: (i: number) => Uint8Array) {
  await db.importParsed(await parsePackage(new Uint8Array(readFileSync("tests/fixtures/tactile/missions-profile-2.zip"))));
  const s = (await db.all<db.Snapshot>("snapshots"))[0]!;
  const w = await db.start(s, s.mission.segments[0]!.id); delete w.complete_flow; await db.write("executions", w);
  const rec: Media = { id: "p1", kind: "detail_photo", file: "media/p1.jpg", endpoint: null, purpose: "occurrence", origin: "file", legibility: "unconfirmed", media_sync: "unknown" };
  await db.createMedia(w.id, rec);
  const src = new Blob([original as BlobPart], { type: "image/jpeg" });
  for (let o = 0, i = 0; o < src.size; o += MiB, i++) await db.appendChunk("p1", i, src.slice(o, o + MiB, src.type));
  await db.finishMedia("p1");
  await db.finalize(w.id);
  const frozen = { work: await db.get("executions", w.id), media: await db.get("media", "p1") };
  const rows = await db.mediaChunks("p1");
  const conn = await db.openDb(); const tx = conn.transaction("chunks", "readwrite");
  for (const c of rows) tx.objectStore("chunks").put({ ...c, id: stableStringify(["p1", c.seq]), blob: new Blob([persisted(c.seq) as BlobPart], { type: "image/jpeg" }) });
  await new Promise((r) => (tx.oncomplete = r));
  return { w, frozen };
}

it("recovers a photo whose parts read back as the whole original and exports exact original bytes", async () => {
  const original = bytes(3 * MiB + 13615, 1);
  const { w, frozen } = await oldPhoto(original, () => original);
  const d = (await diagnoseExecution(w.id))[0]!;
  expect(d.status).not.toBe("verified");
  expect(d.recovery?.status).toBe("recovered");
  expect(d.recovery?.part_bytes_read).toEqual([original.length, original.length, original.length, original.length]);
  const r = await recoverPhoto("p1");
  expect(oracle(new Uint8Array(await r.blob!.arrayBuffer()))).toBe(oracle(original));
  const p = await prepare(w.id);
  const zip = unzipSync(new Uint8Array(await p.blob.arrayBuffer()));
  expect(oracle(zip["media/p1.jpg"]!)).toBe(oracle(original));
  const manifest = JSON.parse(new TextDecoder().decode(zip["manifest.json"]!));
  expect(manifest.checksums["media/p1.jpg"]).toBe(frozen.media && (frozen.media as db.MediaItem).hash);
  expect((await db.get<db.Work>("executions", w.id))!.execution.media).toEqual((frozen.work as db.Work).execution.media);
  expect(await db.get("media", "p1")).toEqual(frozen.media);
});

it("refuses bytes that differ from the original reference and never rehashes or alters frozen rows", async () => {
  const original = bytes(2 * MiB + 77, 2), other = bytes(2 * MiB + 77, 3);
  const { w, frozen } = await oldPhoto(original, () => other);
  const d = (await diagnoseExecution(w.id))[0]!;
  expect(d.recovery?.status).toBe("not_recovered");
  await expect(prepare(w.id)).rejects.toThrow("bloqueio mantido");
  expect(await db.get("media", "p1")).toEqual(frozen.media);
  expect(await db.get("executions", w.id)).toEqual(frozen.work);
});

it("does not attempt alternative reads beyond the explicit photo limit or for videos", async () => {
  expect(RECOVERY_LIMIT).toBe(32 * MiB);
  const original = bytes(MiB + 5, 4);
  await oldPhoto(original, () => original);
  const m = (await db.get<db.MediaItem>("media", "p1"))!;
  const conn = await db.openDb(); const tx = conn.transaction("media", "readwrite");
  tx.objectStore("media").put({ ...m, record: { ...m.record, kind: "video" } }); await new Promise((r) => (tx.oncomplete = r));
  expect((await recoverPhoto("p1")).recovery.status).toBe("not_attempted");
});

