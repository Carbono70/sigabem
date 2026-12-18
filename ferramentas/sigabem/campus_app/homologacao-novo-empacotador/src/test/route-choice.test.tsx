import type { ReactNode } from "react";
import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { syntheticManifest } from "./navigation-fixture";
import type { Manifest } from "../lib/package/schema";
import { sortedAlternatives } from "../lib/navigation";
import { Route } from "../routes/rotas";
import { Route as PreparationRoute } from "../routes/rota.$routeId";
import { DEFAULT_PREFS } from "../lib/prefs";
import { sharedPathManifest } from "./route-choice-presentation-fixture";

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

const completedPrefs = { ...DEFAULT_PREFS, routePreferencesCompleted: true };
function openChoices(m = choiceMap(), origin = "A", destination = "B") {
  mocks.app.mockReturnValue({ ready: true, pkg: { manifest: m }, beginSession: mocks.beginSession, prefs: completedPrefs });
  vi.spyOn(Route, "useSearch").mockReturnValue({ origin, destination });
  const Component = Route.options.component;
  if (!Component) throw new Error("Missing route component");
  return { ...render(<Component />), Component, m };
}

beforeEach(() => { mocks.navigate.mockReset(); mocks.beginSession.mockReset(); });
afterEach(() => { cleanup(); vi.restoreAllMocks(); });

describe("route choice decisions", () => {
  it("keeps alternatives collapsed, pages two at a time and preserves title focus", () => {
    const { m } = openChoices();
    expect(screen.getByRole("heading", { level: 1 })).toHaveFocus();
    expect(sortedAlternatives(m, "A", "B")).toHaveLength(5);
    expect(screen.queryByRole("article")).not.toBeInTheDocument();
    const disclosure = screen.getByRole("button", { expanded: false });
    fireEvent.click(disclosure);
    expect(disclosure).toHaveAttribute("aria-expanded", "true");
    const region = screen.getByRole("region", { name: "Outras opções de trajeto" });
    expect(region.id).toBe(disclosure.getAttribute("aria-controls"));
    expect(within(region).getAllByRole("article")).toHaveLength(2);
    expect(within(region).getByRole("heading", { level: 2 })).toHaveFocus();
    fireEvent.click(screen.getByRole("button", { name: "Mostrar mais opções" }));
    expect(within(region).getAllByRole("article")).toHaveLength(4);
    expect(screen.queryByRole("button", { name: "Mostrar mais opções" })).not.toBeInTheDocument();
    fireEvent.click(disclosure);
    expect(screen.queryByRole("article")).not.toBeInTheDocument();
    expect(disclosure).toHaveFocus();
  });

  it("sends recommended and alternative choices to preparation without starting any session", () => {
    openChoices();
    fireEvent.click(screen.getByRole("link", { name: "Escolher trajeto recomendado" }));
    expect(mocks.navigate).toHaveBeenLastCalledWith({ to: "/rota/$routeId", params: { routeId: "choice-0" } });
    fireEvent.click(screen.getByRole("button", { expanded: false }));
    fireEvent.click(screen.getByRole("button", { name: "Mostrar mais opções" }));
    const finalOption = screen.getAllByRole("article").at(-1);
    if (!finalOption) throw new Error("Missing alternative article");
    fireEvent.click(within(finalOption).getByRole("link"));
    expect(mocks.navigate).toHaveBeenLastCalledWith({ to: "/rota/$routeId", params: { routeId: "choice-4" } });
    expect(mocks.beginSession).not.toHaveBeenCalled();
  });

  it("resets disclosure and pagination after a different pair and after replacement of the map", () => {
    const { m, Component, rerender } = openChoices();
    fireEvent.click(screen.getByRole("button", { expanded: false }));
    fireEvent.click(screen.getByRole("button", { name: "Mostrar mais opções" }));
    const next = { ...m, package_version: "8" };
    mocks.app.mockReturnValue({ ready: true, pkg: { manifest: next }, prefs: completedPrefs });
    rerender(<Component />);
    expect(screen.getByRole("button", { expanded: false })).toBeInTheDocument();
    expect(screen.queryByRole("article")).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { expanded: false }));
    expect(screen.getAllByRole("article")).toHaveLength(2);
    const reversed = { ...next, routes: next.routes.map(r => ({ ...r, origin: "B" as const, destination: "A" as const })) };
    mocks.app.mockReturnValue({ ready: true, pkg: { manifest: reversed }, prefs: completedPrefs });
    vi.mocked(Route.useSearch).mockReturnValue({ origin: "B", destination: "A" });
    rerender(<Component />);
    expect(screen.getByRole("button", { expanded: false })).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { expanded: false }));
    expect(screen.getAllByRole("article")).toHaveLength(2);
  });

  it("repairs visible route titles only and omits generic unknown metadata while retaining known facts", () => {
    const m=choiceMap(2,false);
    m.routes.forEach((r,i)=>{r.title=`Origem \u00e2\u2020\u2019 Destino \u00c2\u00b7 ${i}`;r.distance_method="estimated";r.estimated_time_minutes=null;r.conditions=[];});
    m.routes[1]!.estimated_time_minutes=8;m.routes[1]!.conditions=[{code:"ramp",status:"available"}];
    openChoices(m);
    expect(screen.getByRole("heading",{name:"Recomendamos: Sintético A → Sintético B."})).toBeInTheDocument();
    expect(screen.queryByText(/â†’|Â·/)).not.toBeInTheDocument();
    expect(screen.queryByText(/Tempo não informado|Condições não informadas/)).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { expanded: false }));
    expect(screen.getAllByRole("heading",{name:"Sintético A → Sintético B"})).toHaveLength(1);
    const alternative=screen.getAllByRole("heading",{name:"Sintético A → Sintético B"})[0]!.closest("article");
    expect(alternative).toHaveTextContent("8 min (informado pelo mapa)");
    expect(alternative).toHaveTextContent("Rampa: disponível");
  });

  it("does not manufacture a recommendation when all lengths are unknown", () => {
    const m = choiceMap(4, false);
    m.routes.forEach(r => { r.distance_m = null; });
    openChoices(m);
    expect(screen.queryByRole("link", { name: "Escolher trajeto recomendado" })).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { expanded: false }));
    expect(screen.getAllByRole("article")).toHaveLength(2);
    fireEvent.click(screen.getByRole("button", { name: "Mostrar mais opções" }));
    expect(screen.getAllByRole("article")).toHaveLength(4);
  });

  it("offers a single route only for preparation, without comparison or recommendation", () => {
    openChoices(choiceMap(1));
    expect(screen.queryByRole("button", { expanded: false })).not.toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Escolher trajeto recomendado" })).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("link", { name: "Confirmar este trajeto" }));
    expect(mocks.navigate).toHaveBeenCalledExactlyOnceWith({ to: "/rota/$routeId", params: { routeId: "choice-0" } });
    expect(mocks.beginSession).not.toHaveBeenCalled();
  });

  it("offers no route choice for zero routes or invalid points", () => {
    const { Component, rerender } = openChoices(choiceMap(0));
    expect(screen.getAllByRole("link")).toHaveLength(2);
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

  it("presents shared N/SPA/P paths by the chosen POIs, with four unique choices and pagination", () => {
    const m = sharedPathManifest();
    openChoices(m, "N", "P");
    expect(sortedAlternatives(m, "N", "P")).toHaveLength(8);
    expect(screen.getByText("O trajeto de Bloco N fictício até Praça fictícia possui mais de um trajeto possível. Há 4 opções no mapa.")).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Recomendamos: Bloco N fictício → Praça fictícia." })).toBeInTheDocument();
    expect(screen.queryByText(/SPA fictício/)).not.toBeInTheDocument();
    expect(screen.queryByRole("article")).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { expanded: false }));
    expect(screen.getAllByRole("article")).toHaveLength(2);
    fireEvent.click(screen.getByRole("button", { name: "Mostrar mais opções" }));
    expect(screen.getAllByRole("article")).toHaveLength(3);
    expect(screen.queryByText(/SPA fictício/)).not.toBeInTheDocument();
    expect(m.routes).toHaveLength(8);
    expect(m.routes.some(route => route.status === "draft" || route.eligible !== true)).toBe(false);

    cleanup();
    mocks.app.mockReturnValue({ ready: true, pkg: { manifest: m }, session: null, beginSession: mocks.beginSession, prefs: completedPrefs, navigationActive: false });
    vi.spyOn(PreparationRoute, "useSearch").mockReturnValue({});
    vi.spyOn(PreparationRoute, "useParams").mockReturnValue({ routeId: "path-2-alias-1" });
    const Preparation = PreparationRoute.options.component;
    if (!Preparation) throw new Error("Missing preparation component");
    render(<Preparation />);
    expect(screen.getByRole("heading", { name: "Bloco N fictício → Praça fictícia" })).toBeInTheDocument();
    expect(screen.queryByText(/SPA fictício/)).not.toBeInTheDocument();
    expect(mocks.beginSession).not.toHaveBeenCalled();
  });

  it("retains two textually different alias pairs and pages all five remaining variants two at a time", () => {
    const m = sharedPathManifest();
    for (const path of [1, 2]) {
      m.instructions.find(item => item.id === `instruction-path-${path}-alias-1`)!.text = `Instrução específica fictícia da variante ${path}.`;
    }
    const before = JSON.stringify(m);
    openChoices(m, "N", "P");
    expect(screen.getByText(/Há 6 opções no mapa\./)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { expanded: false }));
    expect(screen.getAllByRole("article")).toHaveLength(2);
    fireEvent.click(screen.getByRole("button", { name: "Mostrar mais opções" }));
    expect(screen.getAllByRole("article")).toHaveLength(4);
    fireEvent.click(screen.getByRole("button", { name: "Mostrar mais opções" }));
    expect(screen.getAllByRole("article")).toHaveLength(5);
    expect(screen.queryByRole("button", { name: "Mostrar mais opções" })).not.toBeInTheDocument();
    expect(JSON.stringify(m)).toBe(before);
    expect(m.instructions.filter(instruction => instruction.text.startsWith("Instrução específica"))).toHaveLength(2);
  });

  it("chooses by length without a legacy reason and preparation still waits for an explicit start", () => {
    const m = choiceMap(3, false);
    openChoices(m);
    fireEvent.click(screen.getByRole("link", { name: "Escolher trajeto recomendado" }));
    expect(mocks.navigate).toHaveBeenCalledExactlyOnceWith({ to: "/rota/$routeId", params: { routeId: "choice-0" } });
    expect(mocks.beginSession).not.toHaveBeenCalled();
    cleanup();
    mocks.app.mockReturnValue({ ready: true, pkg: { manifest: m }, session: null, beginSession: mocks.beginSession, prefs: { ...completedPrefs, detailMode: "trecho" as const }, navigationActive: false });
    vi.spyOn(PreparationRoute, "useSearch").mockReturnValue({});
    vi.spyOn(PreparationRoute, "useParams").mockReturnValue({ routeId: "choice-0" });
    const Preparation = PreparationRoute.options.component;
    if (!Preparation) throw new Error("Missing preparation component");
    render(<Preparation />);
    expect(screen.getByText('Este trajeto está dividido em 2 trechos.')).toBeInTheDocument();
    expect(mocks.beginSession).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button", { name: "Iniciar teste da interface" }));
    expect(mocks.beginSession).toHaveBeenCalledExactlyOnceWith("choice-0", "interface_test", "trecho");
    expect(mocks.navigate).toHaveBeenLastCalledWith({ to: "/percurso" });
  });
});

