import type { ReactNode } from "react";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { syntheticManifest } from "./navigation-fixture";
import { Route } from "../routes/pontos";
import { DEFAULT_PREFS } from "../lib/prefs";
import { validPair } from "../lib/prototype";
import { startability } from "../lib/navigation";

const mocks = vi.hoisted(() => ({ navigate: vi.fn(), app: vi.fn() }));
vi.mock("@/lib/app-state", () => ({ useApp: mocks.app }));
vi.mock("@tanstack/react-router", async importOriginal => ({
  ...await importOriginal<typeof import("@tanstack/react-router")>(),
  useNavigate: () => mocks.navigate,
  Link: ({ children }: { children: ReactNode }) => <a>{children}</a>,
}));

function openPoints(origin = "", destination = "") {
  vi.spyOn(Route, "useSearch").mockReturnValue({ origin, destination });
  const Component = Route.options.component;
  if (!Component) throw new Error("Points component missing");
  render(<Component />);
}

beforeEach(() => {
  mocks.navigate.mockReset();
  mocks.app.mockReturnValue({ ready: true, pkg: { manifest: syntheticManifest() }, prefs: { ...DEFAULT_PREFS, routePreferencesCompleted: true } });
});
afterEach(() => { cleanup(); vi.restoreAllMocks(); });

describe("point selection transition", () => {
  it("opens route options when destination completes a valid pair, not after only origin", () => {
    openPoints();
    fireEvent.change(screen.getByLabelText("Origem"), { target: { value: "A" } });
    expect(mocks.navigate).not.toHaveBeenCalled();
    fireEvent.change(screen.getByLabelText("Destino"), { target: { value: "B" } });
    expect(mocks.navigate).toHaveBeenCalledExactlyOnceWith({ to: "/rotas", search: { origin: "A", destination: "B" } });
  });
  it("opens route options when origin completes a destination-first pair", () => {
    openPoints();
    fireEvent.change(screen.getByLabelText("Destino"), { target: { value: "B" } });
    expect(mocks.navigate).not.toHaveBeenCalled();
    fireEvent.change(screen.getByLabelText("Origem"), { target: { value: "A" } });
    expect(mocks.navigate).toHaveBeenCalledExactlyOnceWith({ to: "/rotas", search: { origin: "A", destination: "B" } });
  });
  it("does not navigate on prefilled mount/back, but the fallback submits the pair", () => {
    openPoints("A", "B");
    expect(mocks.navigate).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button", { name: "Escolher trajeto" }));
    expect(mocks.navigate).toHaveBeenCalledExactlyOnceWith({ to: "/rotas", search: { origin: "A", destination: "B" } });
  });
  it("resets destination without navigating when origin changes to the same point", () => {
    openPoints("A", "B");
    fireEvent.change(screen.getByLabelText("Origem"), { target: { value: "B" } });
    expect(screen.getByLabelText("Destino")).toHaveValue("");
    expect(mocks.navigate).not.toHaveBeenCalled();
  });
  it.each([ ["", "B"], ["missing", "B"], ["C", "B"], ["A", "C"], ["A", "A"] ])("rejects invalid pair %s → %s on selection", (origin, destination) => {
    openPoints(origin);
    fireEvent.change(screen.getByLabelText("Destino"), { target: { value: destination } });
    expect(mocks.navigate).not.toHaveBeenCalled();
  });
  it("hides closed or unavailable points, resets invalid selections and blocks direct starts", () => {
    const manifest = syntheticManifest();
    manifest.pois[0]!["access_availability"] = "unavailable";
    manifest.pois.push({ id: "closed", name: "Ponto fechado fictício", active: false, destination: true });
    mocks.app.mockReturnValue({ ready: true, pkg: { manifest }, prefs: { ...DEFAULT_PREFS, routePreferencesCompleted: true } });
    openPoints("A", "closed");
    expect(screen.getByLabelText("Origem")).toHaveValue("");
    expect(screen.getByLabelText("Destino")).toHaveValue("");
    expect(screen.queryByRole("option", { name: "Sintético A" })).not.toBeInTheDocument();
    expect(screen.queryByRole("option", { name: "Ponto fechado fictício" })).not.toBeInTheDocument();
    expect(screen.queryByRole("option", { name: "Sintético C" })).not.toBeInTheDocument();
    expect(validPair(manifest, "A", "B")).toBe(false);
    expect(startability(manifest, manifest.routes[0]!).ok).toBe(false);
  });

  it("rejects a destination explicitly disallowed by the imported map", () => {
    const manifest = syntheticManifest();
    const destination = manifest.pois.find(p => p.id === "B");
    if (!destination) throw new Error("Fixture destination missing");
    destination.destination = false;
    mocks.app.mockReturnValue({ ready: true, pkg: { manifest }, prefs: { ...DEFAULT_PREFS, routePreferencesCompleted: true } });
    openPoints("A");
    fireEvent.change(screen.getByLabelText("Destino"), { target: { value: "B" } });
    expect(mocks.navigate).not.toHaveBeenCalled();
  });
});

