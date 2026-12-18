// @vitest-environment node
import { readFileSync } from "node:fs";
import { expect, it } from "vitest";
import { parsePackage } from "../lib/tactile/contract";
import { readResults } from "../lib/tactile/results";
import { validateMission3, validateResult3 } from "../lib/tactile/contract3";
const source = "tests/integration-results-modes/source/";
it("accepts intact EMPACOTADOR and PISO mission packages", async () => {
  for (const file of ["empacotador-synthetic-modes-v3.zip", "missions-four-modes-v3.zip"]) {
    const parsed = await parsePackage(new Uint8Array(readFileSync(source + file)));
    expect(parsed.missions).toHaveLength(4);
  }
});
it.each(["full-single", "full-sequence", "express-single", "express-sequence"])("accepts PISO %s return without imposing app-only completion gates", mode => {
  const parsed = readResults(new Uint8Array(readFileSync(source + `results-${mode}-v3.zip`)));
  expect(parsed.manifest.module_version).toBe(3);
  expect(validateResult3(parsed.results.executions[0]).recordings[0]?.duration_ms).toBe(6000);
});
it.each(["full-single", "full-sequence", "express-single", "express-sequence"])("validates app-generated %s against its intact EMPACOTADOR mission and original oracle", async mode => {
  const missions = await parsePackage(new Uint8Array(readFileSync(source + "empacotador-synthetic-modes-v3.zip")));
  const bytes = readFileSync(`tests/integration-results-modes/result-${mode}.zip`);
  expect(Buffer.from(readFileSync(`tests/integration-results-modes/result-${mode}.zip.base64.txt`, "utf8").trim(), "base64")).toEqual(bytes);
  const parsed = readResults(new Uint8Array(bytes));
  const e = parsed.results.executions[0];
  const mission = missions.missions.find(m => m.id === e?.mission_id);
  if (!e || !mission) throw Error("Missing original mission");
  const fields3 = validateResult3(e, validateMission3(mission));
  const video = e.media?.find(m => m.kind === "video");
  if (!video) throw Error("video");
  expect(Buffer.from(parsed.files[video.file] ?? [])).toEqual(readFileSync(source + "synthetic-sequence.mp4"));
  expect(fields3.recordings[0]?.events.map(event => event.elapsed_ms)).toEqual(mode.endsWith("single") ? [0, 6000] : [0, 2000, 4000, 6000]);
  expect(e.answers).toEqual({});
  const fields = fields3.segment_results;
  if (!Array.isArray(fields)) throw Error("segments");
  if (mode.startsWith("express")) for (const segment of fields) { expect(segment.answers).toEqual({}); expect(segment.photo_ids).toEqual([]); }
  else for (const segment of fields) {
    expect(segment.answers["condition"]).toBe("unknown");
    expect(segment.answers["wetness"]).toBe("unknown");
    expect(segment.photo_ids).toHaveLength(4);
  }
});
