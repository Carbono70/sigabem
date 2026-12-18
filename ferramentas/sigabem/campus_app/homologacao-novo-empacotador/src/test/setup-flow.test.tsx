import type { ReactNode } from "react";
import { afterEach, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { Route as Home } from "../routes/index";
import { Route as MapChoice } from "../routes/orientacao";
import { Route as AudioChoice } from "../routes/audio";
import { Route as RoutePreferencesRoute } from "../routes/preferencias-trajeto";
import { syntheticManifest } from "./navigation-fixture";
import { DEFAULT_PREFS } from "../lib/prefs";
import { routePreferencesSearch } from "../lib/route-preferences";

const mocks = vi.hoisted(() => ({ app: vi.fn(), navigate: vi.fn() }));
vi.mock("@/lib/app-state", () => ({ useApp: mocks.app }));
vi.mock("@/components/map-information", () => ({ MapInformation: () => <p>Mapa escolhido sintético</p> }));
vi.mock("@tanstack/react-router", async original => ({ ...await original<typeof import("@tanstack/react-router")>(), useNavigate: () => mocks.navigate, Link: ({ children, to, search }: { children: ReactNode; to: string; search?: unknown }) => <a href={to} onClick={event => { event.preventDefault(); mocks.navigate({ to, ...(search ? { search } : {}) }); }}>{children}</a> }));
afterEach(() => { cleanup(); vi.restoreAllMocks(); mocks.navigate.mockReset(); });

it("requires saved route preferences before map and points, then preserves the audio choice", async () => {
  const beginSession = vi.fn(), endJourney = vi.fn().mockResolvedValue(true);
  const state = { ready: true, pkg: { manifest: syntheticManifest() }, prefs: DEFAULT_PREFS, session: null, setPrefs: vi.fn(), beginSession, endJourney };
  state.setPrefs.mockImplementation(next => { state.prefs = next; });
  mocks.app.mockReturnValue(state);
  const H = Home.options.component!, M = MapChoice.options.component!, A = AudioChoice.options.component!, P = RoutePreferencesRoute.options.component!;

  render(<H />);
  fireEvent.click(screen.getByRole("button", { name: "Orientação auxiliar ao piso tátil" }));
  await waitFor(() => expect(mocks.navigate).toHaveBeenCalledWith({ to: "/orientacao" }));

  cleanup(); render(<M />);
  expect(screen.getByRole("heading", { name: "Preferências do trajeto" })).toBeInTheDocument();
  expect(screen.queryByText("Mapa escolhido sintético")).not.toBeInTheDocument();
  expect(screen.queryByLabelText("Origem")).not.toBeInTheDocument();
  fireEvent.click(screen.getByRole("link", { name: "Responder preferências e continuar" }));
  expect(mocks.navigate).toHaveBeenLastCalledWith({ to: "/preferencias-trajeto", search: routePreferencesSearch("orientacao") });

  cleanup();
  vi.spyOn(RoutePreferencesRoute, "useSearch").mockReturnValue(routePreferencesSearch("orientacao"));
  render(<P />);
  expect(screen.getAllByLabelText("Sem preferência")).toHaveLength(4);
  expect(screen.getByLabelText("Priorizar as demais preferências")).toBeChecked();
  expect(state.setPrefs).not.toHaveBeenCalled();
  fireEvent.click(screen.getByRole("button", { name: "Salvar e continuar" }));
  expect(state.prefs).toMatchObject({ routePreferencesCompleted: true, outputMode: "app_audio", fontScale: 100, detailMode: "trecho" });
  expect(mocks.navigate).toHaveBeenLastCalledWith({ to: "/orientacao" });

  cleanup(); render(<M />);
  expect(screen.getByText("Mapa escolhido sintético")).toBeInTheDocument();
  fireEvent.click(screen.getByRole("link", { name: "Orientação auxiliar ao piso tátil" }));
  expect(mocks.navigate).toHaveBeenLastCalledWith({ to: "/audio", search: { origin: "", destination: "" } });

  cleanup(); render(<A />);
  fireEvent.click(screen.getByLabelText("Meu leitor de tela"));
  fireEvent.click(screen.getByRole("button", { name: "Continuar" }));
  expect(state.prefs).toMatchObject({ outputMode: "screen_reader", audioChoiceMade: true, routePreferencesCompleted: true });
  expect(mocks.navigate).toHaveBeenLastCalledWith({ to: "/pontos", search: { origin: "", destination: "" } });
  expect(beginSession).not.toHaveBeenCalled();
});

it("does not mark onboarding when the form is only opened or canceled, even without a map", () => {
  const setPrefs = vi.fn();
  mocks.app.mockReturnValue({ ready: true, pkg: null, prefs: DEFAULT_PREFS, setPrefs });
  vi.spyOn(RoutePreferencesRoute, "useSearch").mockReturnValue(routePreferencesSearch("pontos"));
  const P = RoutePreferencesRoute.options.component!;
  const view = render(<P />);
  expect(setPrefs).not.toHaveBeenCalled();
  fireEvent.click(screen.getByRole("button", { name: "Cancelar" }));
  expect(setPrefs).not.toHaveBeenCalled();
  expect(mocks.navigate).toHaveBeenCalledWith({ to: "/" });
  view.unmount();
});

