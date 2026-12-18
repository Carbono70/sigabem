import { describe, expect, it } from "vitest";
import { zipSync, strToU8 } from "fflate";
import { syntheticManifest } from "./navigation-fixture";
import { validateManifest } from "../lib/package/schema";
import { parsePackageFile } from "../lib/package/importer";
import { mapByteSize, mapCounts, mapLocation, mapStage } from "../lib/map-info";

function manifest() {
  const m = syntheticManifest();
  m.instructions.forEach(i => { delete i.audio_id; });
  return m;
}
describe("optional map metadata", () => {
  it("preserves legacy packages, nullable POI descriptions and unknown creation/location", async () => {
    const m = manifest(); const poi = m.pois[0]; if (!poi) throw new Error("Missing fixture POI"); poi.description = null; m.package_version = "0.3";
    const pkg = await parsePackageFile("old.json",strToU8(JSON.stringify(m)));
    expect(pkg.manifest.map_info).toBeUndefined();
    expect(pkg.manifest.pois[0]?.description).toBeNull();
    expect(mapLocation(pkg.manifest)).toBe("Não informado");
    expect(pkg.manifest.package_version).toBe("0.3");
  });
  it("retains metadata in JSON and ZIP and ignores MAPA.txt and supplied counts", async () => {
    const m = manifest();
    m.map_info = {location:"Local sintético",created_at:"2026-11-04T03:22:00Z",description:"Descrição sintética",institution:"Instituição sintética",counts:{pois:999}};
    const json = strToU8(JSON.stringify(m));
    const zip = zipSync({"manifest.json":json,"MAPA.txt":strToU8("Local: diferente; contagens 999")});
    for (const [name,data] of [["new.json",json],["new.zip",zip]] as const) {
      const pkg = await parsePackageFile(name,data);
      expect(pkg.manifest.map_info).toEqual(m.map_info);
      expect(mapCounts(pkg.manifest)).toEqual({pois:3,routes:5,sections:2,instructions:5,audio:0});
      expect(mapByteSize(pkg)).toBe(data.length);
    }
  });
  it.each([null,[],"text",4])("rejects invalid map_info container %s", value => {
    expect(validateManifest({...manifest(),map_info:value}).ok).toBe(false);
  });
  it.each(["location","created_at","description","institution"])("rejects non-string %s", key => {
    expect(validateManifest({...manifest(),map_info:{[key]:null}}).ok).toBe(false);
    expect(validateManifest({...manifest(),map_info:{[key]:123}}).ok).toBe(false);
  });
  it.each(["2026-11-04","2024-02-29T23:59:59.123+03:00","2026-11-04T03:22:00Z"])("accepts ISO creation %s", created_at => {
    expect(validateManifest({...manifest(),map_info:{created_at}}).ok).toBe(true);
  });
  it.each(["2026-02-29","2026-11-31","04/11/2026","2026-11-04T03:22:00","2026-11-04T24:00:00Z",""])("rejects invalid creation %s", created_at => {
    expect(validateManifest({...manifest(),map_info:{created_at}}).ok).toBe(false);
  });
  it("does not promote stages and uses distribution size only when available", async () => {
    const m = manifest(); m.publication_status = "interface_test";
    expect(mapStage(m)).toBe("Teste da interface — roteiro em revisão");
    const pkg = await parsePackageFile("m.json",strToU8(JSON.stringify(m)));
    delete pkg.byteSize;
    expect(mapByteSize(pkg)).toBeUndefined();
    pkg.distribution = {catalogUrl:"private",release_sequence:1,sha256:"a".repeat(64),bytes:5233133};
    expect(mapByteSize(pkg)).toBe(5233133);
  });
});

