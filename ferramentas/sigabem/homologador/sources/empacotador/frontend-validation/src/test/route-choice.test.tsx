import type { ReactNode } from "react";
import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { syntheticManifest } from "./navigation-fixture";
import type { Manifest } from "../lib/package/schema";
import { sortedAlternatives } from "../lib/navigation";
import { Route } from "../routes/rotas";
import { Route as PreparationRoute } from "../routes/rota.$routeId";

const mocks = vi.hoisted(() => ({ app: vi.fn(), navigate: vi.fn(), beginSession: vi.fn() }));
vi.mock("@/lib/app-state", () => ({ useApp: mocks.app }));
vi.mock("@tanstack/react-router", async importOriginal => ({
  ...await importOriginal<typeof import("@tanstack/react-router")>(),
  useNavigate: () => mocks.navigate,
  Link: ({ children, to, params, search, ...props }: { children: ReactNode; to: string; params?: unknown; search?: unknown }) =>
    <a {...props} href={to} onClick={e => { e.preventDefault(); mocks.navigate({ to, ...(params ? { params } : {}), ...(search ? { search } : {}) }); }}>{children}</a>,
}));

function choiceMap(count = 5, criterion = true): Manifest {
  const m = syntheticManifest();
  const base = m.routes[0];
  if (!base) throw new Error("Missing fixture route");
  m.publication_status = "interface_test";
  m.routes = Array.from({ length: count }, (_, i) => ({
    ...base, id: `choice-${i}`, title: `Opção sintética ${i}`, overview: `Visão geral sintética ${i}`,
    distance_m: 100 + i, status: "draft", interface_test: true,
    recommendation_reason: i === 0 && criterion ? "Critério sintético importado, não confirmação de acessibilidade." : null,
    conditions: [{ code: "ramp", status: "unknown" }],
  }));
  return m;
}

function openChoices(m = choiceMap(), origin = "A", destination = "B") {
  mocks.app.mockReturnValue({ ready: true, pkg: { manifest: m }, beginSession: mocks.beginSession });
  vi.spyOn(Route, "useSearch").mockReturnValue({ origin, destination });
  const Component = Route.options.component;
  if (!Component) throw new Error("Missing route component");
  return { ...render(<Component />), Component, m };
}

beforeEach(() => { mocks.navigate.mockReset(); mocks.beginSession.mockReset(); });
afterEach(() => { cleanup(); vi.restoreAllMocks(); });

describe("route choice decisions", () => {
  it("focuses the decision title, discloses every alternative only on response, and returns focus when collapsed", () => {
    const { m } = openChoices();
    expect(screen.getByRole("heading", { level: 1 })).toHaveFocus();
    expect(sortedAlternatives(m, "A", "B")).toHaveLength(5);
    expect(screen.queryByRole("article")).not.toBeInTheDocument();
    const disclosure = screen.getByRole("button", { expanded: false });
    fireEvent.click(disclosure);
    expect(disclosure).toHaveAttribute("aria-expanded", "true");
    const region = screen.getByRole("region", { name: "Outras opções de rota" });
    expect(region.id).toBe(disclosure.getAttribute("aria-controls"));
    expect(within(region).getAllByRole("article")).toHaveLength(4);
    expect(within(region).getByRole("heading", { level: 2 })).toHaveFocus();
    fireEvent.click(disclosure);
    expect(screen.queryByRole("article")).not.toBeInTheDocument();
    expect(disclosure).toHaveFocus();
  });

  it("sends recommended and alternative choices to preparation without starting any session", () => {
    openChoices();
    fireEvent.click(screen.getByRole("link", { name: "Seguir com a rota recomendada" }));
    expect(mocks.navigate).toHaveBeenLastCalledWith({ to: "/rota/$routeId", params: { routeId: "choice-0" } });
    fireEvent.click(screen.getByRole("button", { expanded: false }));
    const finalOption = screen.getByRole("heading", { name: "Opção sintética 4" }).closest("article");
    if (!finalOption) throw new Error("Missing alternative article");
    fireEvent.click(within(finalOption).getByRole("link"));
    expect(mocks.navigate).toHaveBeenLastCalledWith({ to: "/rota/$routeId", params: { routeId: "choice-4" } });
    expect(mocks.beginSession).not.toHaveBeenCalled();
  });

  it("resets disclosure after a different pair and after replacement of the map", () => {
    const { m, Component, rerender } = openChoices();
    fireEvent.click(screen.getByRole("button", { expanded: false }));
    const next = { ...m, package_version: "8" };
    mocks.app.mockReturnValue({ ready: true, pkg: { manifest: next } });
    rerender(<Component />);
    expect(screen.getByRole("button", { expanded: false })).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { expanded: false }));
    const reversed = { ...next, routes: next.routes.map(r => ({ ...r, origin: "B" as const, destination: "A" as const })) };
    mocks.app.mockReturnValue({ ready: true, pkg: { manifest: reversed } });
    vi.mocked(Route.useSearch).mockReturnValue({ origin: "B", destination: "A" });
    rerender(<Component />);
    expect(screen.getByRole("button", { expanded: false })).toBeInTheDocument();
    expect(screen.queryByRole("article")).not.toBeInTheDocument();
  });

  it("does not manufacture a recommendation when all lengths are unknown", () => {
    const m = choiceMap(4, false);
    m.routes.forEach(r => { r.distance_m = null; });
    openChoices(m);
    expect(screen.queryByRole("link", { name: "Seguir com a rota recomendada" })).not.toBeInTheDocument();
    expect(screen.queryByRole("article")).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { expanded: false }));
    expect(screen.getAllByRole("article")).toHaveLength(4);
  });

  it("offers a single route only for preparation, without comparison or recommendation", () => {
    openChoices(choiceMap(1));
    expect(screen.queryByRole("button", { expanded: false })).not.toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Seguir com a rota recomendada" })).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("link", { name: "Seguir com esta rota" }));
    expect(mocks.navigate).toHaveBeenCalledExactlyOnceWith({ to: "/rota/$routeId", params: { routeId: "choice-0" } });
    expect(mocks.beginSession).not.toHaveBeenCalled();
  });

  it("offers no route choice for zero routes or invalid points", () => {
    const { Component, rerender } = openChoices(choiceMap(0));
    expect(screen.getAllByRole("link")).toHaveLength(1);
    vi.mocked(Route.useSearch).mockReturnValue({ origin: "C", destination: "B" });
    rerender(<Component />);
    expect(screen.getAllByRole("link")).toHaveLength(1);
    expect(mocks.beginSession).not.toHaveBeenCalled();
  });

  it("preserves the selected pair in the change-points action without starting navigation", () => {
    openChoices();
    fireEvent.click(screen.getByRole("link", { name: "Voltar / alterar pontos" }));
    expect(mocks.navigate).toHaveBeenCalledExactlyOnceWith({ to: "/pontos", search: { origin: "A", destination: "B" } });
    expect(mocks.beginSession).not.toHaveBeenCalled();
  });

  it("chooses by length without a legacy reason and preparation still waits for an explicit start", () => {
    const m = choiceMap(3, false);
    openChoices(m);
    fireEvent.click(screen.getByRole("link", { name: "Seguir com a rota recomendada" }));
    expect(mocks.navigate).toHaveBeenCalledExactlyOnceWith({ to: "/rota/$routeId", params: { routeId: "choice-0" } });
    expect(mocks.beginSession).not.toHaveBeenCalled();
    cleanup();
    mocks.app.mockReturnValue({ ready: true, pkg: { manifest: m }, session: null, beginSession: mocks.beginSession, prefs: { detailMode: "trecho" }, navigationActive: false });
    vi.spyOn(PreparationRoute, "useParams").mockReturnValue({ routeId: "choice-0" });
    const Preparation = PreparationRoute.options.component;
    if (!Preparation) throw new Error("Missing preparation component");
    render(<Preparation />);
    expect(mocks.beginSession).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button", { name: "Iniciar teste da interface" }));
    expect(mocks.beginSession).toHaveBeenCalledExactlyOnceWith("choice-0", "interface_test", "trecho");
    expect(mocks.navigate).toHaveBeenLastCalledWith({ to: "/percurso" });
  });
});
