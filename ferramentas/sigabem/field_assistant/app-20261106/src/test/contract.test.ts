import { describe, it, expect } from "vitest";
import { zipSync, strToU8, unzipSync, strFromU8 } from "fflate";
import {
  buildMissionZipForTest,
  parseMissionPackage,
  buildResultsZip,
  parseResultsZip,
  sha256Hex,
  isSafeZipName,
  type Observation,
  type PhotoRecord,
} from "@/lib/contract";
import { visibleQuestions, normalizeAnswers, isComplete } from "@/lib/answers";
import { cameraAzimuth, bearing } from "@/lib/geo";
import { directionStatus, validationProgress, isFullyVerified } from "@/lib/progress";
import { compareMission, LIMITS } from "@/lib/contract";

const mission = (over: Record<string, unknown> = {}) => ({
  id: "m1",
  revision: 1,
  campaign_id: "c1",
  campaign_name: "Campanha teste",
  operator: { id: "op1", name: "Operador" },
  title: "Missão",
  mode: "both",
  instructions: "",
  segments: [
    { id: "s1", rev: 3, number: "1", geometry: { type: "LineString", coordinates: [[-43.13, -22.9], [-43.129, -22.901]] }, attributes: {} },
  ],
  photo_targets: [{ id: "t1", segment_ids: ["s1"], coordinate: [-43.13, -22.9], directions: [0, 90, 180, 270], label: "A" }],
  ...over,
});

describe("pacote de missões", () => {
  it("importa pacote válido", async () => {
    const zip = await buildMissionZipForTest({ project_id: "p1", missions: [mission()] });
    const p = await parseMissionPackage(zip);
    expect(p.manifest.project_id).toBe("p1");
    expect(p.missions[0]!.segments[0]!.rev).toBe(3);
    expect(p.operator.id).toBe("op1");
  });

  it("rejeita checksum alterado", async () => {
    const zip = await buildMissionZipForTest({
      project_id: "p1",
      missions: [mission()],
      tamper: (m) => (m.checksums["missions.json"] = "0".repeat(64)),
    });
    await expect(parseMissionPackage(zip)).rejects.toThrow(/Checksum/);
  });

  it("rejeita arquivo sem checksum", async () => {
    const zip = await buildMissionZipForTest({
      project_id: "p1",
      missions: [mission()],
      tamper: (_m, f) => (f["extra.txt"] = strToU8("x")),
    });
    await expect(parseMissionPackage(zip)).rejects.toThrow(/sem checksum/);
  });

  it("rejeita referência a segmento inexistente", async () => {
    const zip = await buildMissionZipForTest({
      project_id: "p1",
      missions: [mission({ photo_targets: [{ id: "t1", segment_ids: ["zz"], coordinate: [0, 0], directions: [0], label: "" }] })],
    });
    await expect(parseMissionPackage(zip)).rejects.toThrow(/inexistente/);
  });

  it("rejeita múltiplos operadores e revisão ≠ 1", async () => {
    const z1 = await buildMissionZipForTest({ project_id: "p", missions: [mission(), mission({ id: "m2", operator: { id: "op2", name: "" } })] });
    await expect(parseMissionPackage(z1)).rejects.toThrow(/operador/);
    const z2 = await buildMissionZipForTest({ project_id: "p", missions: [mission({ revision: 2 })] });
    await expect(parseMissionPackage(z2)).rejects.toThrow();
  });

  it("rejeita nomes perigosos", async () => {
    expect(isSafeZipName("../x")).toBe(false);
    expect(isSafeZipName("/etc/passwd")).toBe(false);
    expect(isSafeZipName("a\\b")).toBe(false);
    expect(isSafeZipName("C:x")).toBe(false);
    expect(isSafeZipName("photos/ok.jpg")).toBe(true);
    const zip = zipSync({ "../evil.txt": strToU8("x"), "manifest.json": strToU8("{}") });
    await expect(parseMissionPackage(zip)).rejects.toThrow(/perigosos/);
  });

  it("valida background e imagem", async () => {
    const img = new Uint8Array([1, 2, 3]);
    const ok = await buildMissionZipForTest({
      project_id: "p",
      missions: [mission()],
      background: { file: "background/image.jpg", extent: [-43.2, -23, -43.1, -22.8], projection: "EPSG:4326" },
      extra: { "background/image.jpg": img },
    });
    const p = await parseMissionPackage(ok);
    expect(p.backgroundMime).toBe("image/jpeg");
    const bad = await buildMissionZipForTest({
      project_id: "p",
      missions: [mission()],
      background: { file: "background/image.png", extent: [-43.2, -23, -43.1, -22.8], projection: "EPSG:4326" },
    });
    await expect(parseMissionPackage(bad)).rejects.toThrow(/não encontrada/);
  });
});

describe("resultados roundtrip", () => {
  it("gera ZIP com manifesto, hashes, fotos e IDs preservados", async () => {
    const obs: Observation = {
      id: crypto.randomUUID(),
      mission_id: "m1",
      operator_id: "op1",
      segment_id: "s1",
      segment_rev: 3,
      captured_at: new Date().toISOString(),
      answers: { exists: "no", coverage: "full" },
      note: "",
    };
    const pid = crypto.randomUUID();
    const photo: PhotoRecord = {
      id: pid,
      mission_id: "m1",
      operator_id: "op1",
      segment_ids: ["s1"],
      target_id: "t1",
      file: `photos/${pid}.jpg`,
      longitude: -43.13,
      latitude: -22.9,
      accuracy_m: 5,
      direction_deg: 92,
      direction_source: "sensor",
      position_source: "gps",
      north_reference: "magnetic",
      captured_at: new Date().toISOString(),
      caption: "",
      requested_direction: 90,
    };
    const bytes = new Uint8Array([0xff, 0xd8, 9, 9]);
    const a = await buildResultsZip({ project_id: "p1", observations: [obs], photos: [{ record: photo, bytes }] });
    const b = await buildResultsZip({ project_id: "p1", observations: [obs], photos: [{ record: photo, bytes }] });
    expect(a.manifest.package_id).not.toBe(b.manifest.package_id);
    const parsed = await parseResultsZip(a.zip);
    expect(parsed.manifest.kind).toBe("results");
    expect(parsed.manifest.project_id).toBe("p1");
    expect(parsed.results.observations[0]!.id).toBe(obs.id);
    expect(parsed.results.photos[0]!.id).toBe(pid);
    expect(Array.from(parsed.files[photo.file]!)).toEqual(Array.from(bytes));
    expect(parsed.manifest.checksums[photo.file]).toBe(await sha256Hex(bytes));
    expect("manifest.json" in parsed.manifest.checksums).toBe(false);
    expect(Object.keys(unzipSync(a.zip)).some((n) => n.startsWith("background"))).toBe(false);
    const rj = JSON.parse(strFromU8(unzipSync(a.zip)["results.json"]!));
    expect(Object.keys(rj).sort()).toEqual(["observations", "photos"]);
  });

  it("recusa IDs duplicados", async () => {
    const o = { id: "x", mission_id: "m", operator_id: "o", segment_id: "s", segment_rev: 1, captured_at: "", answers: {}, note: "" };
    await expect(buildResultsZip({ project_id: "p", observations: [o, o], photos: [] })).rejects.toThrow(/duplicada/);
  });
});

describe("perguntas condicionais", () => {
  it("exists no/unknown suprime tudo exceto coverage", () => {
    expect(visibleQuestions({ exists: "no" })).toEqual(["exists", "coverage"]);
    expect(visibleQuestions({ exists: "unknown" })).toEqual(["exists", "coverage"]);
    expect(normalizeAnswers({ exists: "no", tactile: "full", coverage: "partial" })).toEqual({ exists: "no", coverage: "partial" });
  });
  it("tactile no/unknown suprime condition", () => {
    expect(visibleQuestions({ exists: "yes", tactile: "no" })).not.toContain("tactile_condition");
    expect(visibleQuestions({ exists: "yes", tactile: "partial" })).toContain("tactile_condition");
    expect(normalizeAnswers({ exists: "yes", tactile: "unknown", tactile_condition: "good" }).tactile_condition).toBeUndefined();
  });
  it("nunca preenche sim implicitamente e unknown ≠ no", () => {
    expect(normalizeAnswers({})).toEqual({});
    expect(isComplete({ exists: "yes" })).toBe(false);
    expect(normalizeAnswers({ exists: "unknown", coverage: "unknown" })).toEqual({ exists: "unknown", coverage: "unknown" });
  });
  it("barriers só com accessibility=barriers", () => {
    expect(normalizeAnswers({ exists: "yes", accessibility: "clear", barriers: ["steps"] }).barriers).toBeUndefined();
    expect(normalizeAnswers({ exists: "yes", accessibility: "barriers", barriers: ["steps"] }).barriers).toEqual(["steps"]);
  });
});

describe("orientação e progresso", () => {
  it("azimute da câmera usa inclinação, não só alpha", () => {
    expect(Math.round(cameraAzimuth(0, 90, 0).heading)).toBe(0);
    expect(Math.round(cameraAzimuth(90, 90, 0).heading)).toBe(270);
    expect(Math.round(cameraAzimuth(0, 0, 0).elevation)).toBe(-90);
    expect(Math.round(bearing([0, 0], [1, 0]))).toBe(90);
  });
  it("uma foto não cobre as 4 direções", () => {
    const t = { id: "t1", segment_ids: ["s1"], coordinate: [0, 0] as [number, number], directions: [0, 90, 180, 270], label: "" };
    const p = { target_id: "t1", requested_direction: 0, direction_deg: 10, north_reference: "true", id: "a" } as PhotoRecord;
    const rv = new Map();
    expect(directionStatus(t, 0, [p], rv)).toBe("covered");
    expect(directionStatus(t, 90, [p], rv)).toBe("missing");
    const off = { ...p, id: "b", requested_direction: 90, direction_deg: null };
    expect(directionStatus(t, 90, [off], rv)).toBe("review");
    expect(directionStatus(t, 90, [off], new Map([["b", "accepted"]]))).toBe("covered");
  });
});

describe("rodada 2", () => {
  const base = () => missionSchemaParse(mission());
  function missionSchemaParse(m: unknown) {
    return JSON.parse(JSON.stringify(m));
  }
  it("reimportação: idêntica = same, conteúdo diferente = conflict, ordem de chaves irrelevante", () => {
    const a = base();
    const reordered = Object.fromEntries(Object.entries(a).reverse());
    expect(compareMission(undefined, a)).toBe("new");
    expect(compareMission(a, reordered as never)).toBe("same");
    expect(compareMission(a, { ...a, title: "outro" })).toBe("conflict");
  });

  it("rumo magnético não cumpre direção verdadeira automaticamente", () => {
    const t = { id: "t1", segment_ids: ["s1"], coordinate: [0, 0] as [number, number], directions: [0, 90, 180, 270], label: "" };
    const mag = { id: "m", target_id: "t1", requested_direction: 0, direction_deg: 2, north_reference: "magnetic" } as PhotoRecord;
    const unk = { ...mag, id: "u", north_reference: "unknown" } as PhotoRecord;
    expect(directionStatus(t, 0, [mag], new Map())).toBe("review");
    expect(directionStatus(t, 0, [unk], new Map())).toBe("review");
    expect(directionStatus(t, 0, [{ ...mag, north_reference: "true" }], new Map())).toBe("covered");
  });

  it("parcial/unknown é registrado mas não totalmente verificado", () => {
    const o = (answers: Record<string, string>, seg = "s1") =>
      ({ id: crypto.randomUUID(), mission_id: "m1", operator_id: "op1", segment_id: seg, segment_rev: 1, captured_at: "", answers, note: "" }) as Observation;
    expect(isFullyVerified(o({ exists: "yes", alignment: "yes", tactile: "no", accessibility: "clear", coverage: "full" }))).toBe(true);
    expect(isFullyVerified(o({ exists: "yes", alignment: "yes", tactile: "no", accessibility: "clear", coverage: "partial" }))).toBe(false);
    expect(isFullyVerified(o({ exists: "unknown", coverage: "full" }))).toBe(false);
    expect(isFullyVerified(o({ exists: "no", coverage: "full" }))).toBe(false);
    expect(isFullyVerified(o({ exists: "partial", alignment: "yes", tactile: "no", accessibility: "clear", coverage: "full" }))).toBe(false);
    expect(isFullyVerified(o({ exists: "yes", alignment: "adjust", tactile: "no", accessibility: "clear", coverage: "full" }))).toBe(false);
    expect(isFullyVerified(o({ exists: "yes", alignment: "yes", tactile: "partial", tactile_condition: "good", accessibility: "clear", coverage: "full" }))).toBe(false);
    expect(isFullyVerified(o({ exists: "yes", alignment: "yes", tactile: "full", accessibility: "clear", coverage: "full" }))).toBe(false);
    expect(isFullyVerified(o({ exists: "yes", alignment: "yes", tactile: "full", tactile_condition: "damaged", accessibility: "barriers", coverage: "full" }))).toBe(true);
    expect(isFullyVerified(o({ exists: "yes", alignment: "unknown", tactile: "no", accessibility: "clear", coverage: "full" }))).toBe(false);
    const m = { ...mission(), segments: [mission().segments[0]] } as never;
    const p = validationProgress(m, [o({ exists: "yes", coverage: "partial" })]);
    expect(p).toEqual({ recorded: 1, verified: 0, total: 1 });
  });

  it("recusa foto acima de 32 MB no ZIP de resultados", async () => {
    expect(LIMITS.maxPhotoBytes).toBe(32 * 1024 * 1024);
    const id = crypto.randomUUID();
    const rec = { id, file: `photos/${id}.jpg` } as PhotoRecord;
    await expect(
      buildResultsZip({ project_id: "p", observations: [], photos: [{ record: rec, bytes: new Uint8Array(LIMITS.maxPhotoBytes + 1) }] }),
    ).rejects.toThrow(/32 MB/);
  });
});

describe("original_heading", () => {
  it("rumo original do sensor sobrevive ao ZIP quando ajustado manualmente", async () => {
    const id = crypto.randomUUID();
    const rec: PhotoRecord = {
      id, mission_id: "m1", operator_id: "op1", segment_ids: ["s1"], target_id: "t1", file: `photos/${id}.jpg`,
      longitude: -43.13, latitude: -22.9, accuracy_m: 5, direction_deg: 87.5, direction_source: "manual",
      position_source: "gps", north_reference: "true", captured_at: new Date().toISOString(), caption: "",
      requested_direction: 90, original_heading: { direction_deg: 110.2, north_reference: "magnetic" },
    };
    const { zip, manifest } = await buildResultsZip({ project_id: "p1", observations: [], photos: [{ record: rec, bytes: new Uint8Array([1]) }] });
    expect(manifest.schema_version).toBe(1);
    const back = await parseResultsZip(zip);
    expect(back.results.photos[0]!.original_heading).toEqual({ direction_deg: 110.2, north_reference: "magnetic" });
    expect(back.results.photos[0]!.direction_deg).toBe(87.5);
  });
});
