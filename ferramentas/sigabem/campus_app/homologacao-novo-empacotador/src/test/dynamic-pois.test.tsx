import type { ReactNode } from "react";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { zipSync, strToU8 } from "fflate";
import { afterEach, describe, expect, it, vi } from "vitest";
import { parsePackageFile, verifyStoredPackage } from "@/lib/package/importer";
import { validateManifest, type Manifest } from "@/lib/package/schema";
import { APP_VERSION, checkCompatibility } from "@/lib/package/compatibility";
import { validPair } from "@/lib/prototype";
import { syntheticManifest } from "./navigation-fixture";
import { bundleManifest } from "./bundle-fixture";
import { Route } from "../routes/pontos";
import { DEFAULT_PREFS } from "../lib/prefs";

const mocks = vi.hoisted(() => ({ navigate: vi.fn(), app: vi.fn() }));
vi.mock("@/lib/app-state", () => ({ useApp: mocks.app }));
vi.mock("@tanstack/react-router", async importOriginal => ({
  ...await importOriginal<typeof import("@tanstack/react-router")>(),
  useNavigate: () => mocks.navigate,
  Link: ({ children }: { children: ReactNode }) => <a>{children}</a>,
}));

const UUID = "7f1c2a4e-9b3d-4c5e-8f60-1a2b3c4d5e6f";
/** Fictitious map with arbitrary POI ids; routes connect consecutive ids. */
function mapWith(ids: string[], pkgId = "synthetic-dynamic"): Manifest {
  const base = syntheticManifest();
  const route = base.routes[0]!;
  return {
    ...base, package_id: pkgId,
    instructions: base.instructions.map(({ audio_id: _a, ...i }) => i),
    pois: ids.map(id => ({ id, name: `Ponto fictício ${id}`, active: true, destination: true })),
    routes: ids.slice(1).map((id, i) => ({ ...route, id: `r-${i}`, title: `Rota ${i}`, origin: ids[i]!, destination: id })),
  };
}
const zip = (m: Manifest) => zipSync({ "manifest.json": strToU8(JSON.stringify(m)) });

afterEach(() => { cleanup(); vi.restoreAllMocks(); mocks.navigate.mockReset(); });

describe("dynamic POI ids (app 0.18.0)", () => {
  it.each([
    ["A-D", ["A", "B", "C", "D"]],
    ["D-H", ["D", "E", "F", "G", "H"]],
    ["UUID and beyond H", ["A", "I", "Z9", UUID, "biblioteca-central"]],
  ])("imports and restores a ZIP with POIs %s", async (_l, ids) => {
    const p = await parsePackageFile("m.zip", zip(mapWith(ids)));
    expect(p.manifest.pois.map(x => x.id)).toEqual(ids);
    await expect(verifyStoredPackage(p)).resolves.toBeUndefined();
    expect(validPair(p.manifest, ids.at(-2)!, ids.at(-1)!)).toBe(true);
  });
  it("rejects routes to a missing POI, duplicate ids and empty ids", () => {
    const missing = mapWith(["A", "D"]); missing.routes[0]!.destination = "H";
    expect(JSON.stringify(validateManifest(missing))).toMatch(/destino inexistente/);
    const dup = mapWith(["E", "F"]); dup.pois.push({ id: "E", name: "Outro" });
    expect(JSON.stringify(validateManifest(dup))).toMatch(/duplicado/);
    for (const id of ["", "   "]) {
      const empty = mapWith(["A", "B"]); empty.pois.push({ id, name: "Vazio" });
      expect(validateManifest(empty).ok).toBe(false);
    }
  });
  it("respects active/destination false for ids outside A-C", () => {
    const m = mapWith(["D", "E", "F"]);
    m.pois[1]!.active = false; m.pois[2]!.destination = false;
    expect(validPair(m, "D", "E")).toBe(false);
    expect(validPair(m, "D", "F")).toBe(false);
    expect(validPair(m, "D", "D")).toBe(false);
  });
  it("keeps old A-C maps valid and advertises 0.18.0 for producers", () => {
    expect(validateManifest(bundleManifest()).ok).toBe(true);
    expect(APP_VERSION).toBe("0.24.0");
    const b = bundleManifest();
    expect(checkCompatibility({ ...b, compatibility: { ...b.compatibility, min_app_version: "0.8.0" } }).ok).toBe(true);
  });
});

function renderPoints(m: Manifest, origin = "", destination = "") {
  mocks.app.mockReturnValue({ ready: true, pkg: { manifest: m }, prefs: { ...DEFAULT_PREFS, routePreferencesCompleted: true } });
  vi.spyOn(Route, "useSearch").mockReturnValue({ origin, destination });
  const C = Route.options.component!;
  return render(<C />);
}

describe("point selection uses the current map", () => {
  it("lists names from the current manifest and navigates with dynamic ids", () => {
    renderPoints(mapWith(["D", UUID]));
    expect(screen.getAllByRole("option", { name: `Ponto fictício ${UUID}` })).toHaveLength(2);
    fireEvent.change(screen.getByLabelText("Origem"), { target: { value: "D" } });
    fireEvent.change(screen.getByLabelText("Destino"), { target: { value: UUID } });
    expect(mocks.navigate).toHaveBeenCalledWith({ to: "/rotas", search: { origin: "D", destination: UUID } });
  });
  it("drops selections the new map does not declare when the map changes", () => {
    const view = renderPoints(mapWith(["A", "G", "H"], "map-one"), "G", "H");
    mocks.app.mockReturnValue({ ready: true, pkg: { manifest: mapWith(["A", "H", "X"], "map-two") }, prefs: { ...DEFAULT_PREFS, routePreferencesCompleted: true } });
    const C = Route.options.component!;
    view.rerender(<C />);
    expect(screen.getByLabelText("Origem")).toHaveValue("");
    expect(screen.getByLabelText("Destino")).toHaveValue("H");
    expect(screen.queryByRole("option", { name: "Ponto fictício G" })).toBeNull();
    expect(mocks.navigate).not.toHaveBeenCalled();
  });
});

