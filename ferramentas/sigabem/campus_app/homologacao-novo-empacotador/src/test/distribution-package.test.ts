// @vitest-environment node
import { readFile } from "node:fs/promises";
import { expect, it } from "vitest";
import { parsePackageFile, sha256Hex } from "../lib/package/importer";
import { startability, interfaceTestability } from "../lib/navigation";

// Explicit local opt-in. The real ZIP is never committed or served as a fixture.
const path = process.env['SIGABEM_DISTRIBUTION_ZIP'];
it.skipIf(!path)("supplied 0.4.2237-1 ZIP preserves test status, hash and all 20 audio blobs", async () => {
  if (!path) throw new Error("local ZIP path missing");
  const bytes = new Uint8Array(await readFile(path));
  expect(bytes.length).toBe(5233133);
  expect(await sha256Hex(bytes)).toBe("0562e23815fdf6e98fa47856ebff8b5ddf44dee7967e273e738862ae8b74ab3c");
  const p = await parsePackageFile("SigaBem-prototipo-fluxo-A-B.zip", bytes);
  expect(p.manifest).toMatchObject({ package_id: "gragoata-interface-test-ab", package_version: "0.4.2237-1", map_name: "Gragoatá — UFF", publication_status: "interface_test" });
  expect(p.audioVerifiedCount).toBe(20);
  expect(p.manifest.routes.every(r => r.status === "draft" && r.eligible === false)).toBe(true);
  expect(p.manifest.routes.filter(r => interfaceTestability(p.manifest, r).ok)).toHaveLength(1);
  expect(p.manifest.routes.every(r => !startability(p.manifest, r).ok)).toBe(true);
});

