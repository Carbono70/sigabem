import {fixture as accessFixture} from './access-choice-fixture';
import {RoutePreferencesSummary} from '../components/route-preferences-ui';
import type { ReactNode } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { Route as PointsRoute } from "../routes/pontos";
import { Route as RoutesRoute } from "../routes/rotas";
import { Route as PreparationRoute } from "../routes/rota.$routeId";
import { Route as AudioRoute } from "../routes/audio";
import { Route as PreferencesFormRoute } from "../routes/preferencias-trajeto";
import { Route as PreferencesRoute } from "../routes/preferencias";
import { DEFAULT_PREFS, type Prefs } from "../lib/prefs";
import { routePreferencesSearch, type RoutePreferences } from "../lib/route-preferences";
import { syntheticManifest } from "./navigation-fixture";
import { startSession } from "../lib/navigation";

const mocks = vi.hoisted(() => ({ app: vi.fn(), navigate: vi.fn(), setPrefs: vi.fn(), setSession: vi.fn(), beginSession: vi.fn(), endJourney: vi.fn() }));
vi.mock("@/lib/app-state", () => ({ useApp: mocks.app }));
vi.mock("@/components/map-information", () => ({ MapInformation: () => <p>Mapa sintético</p> }));
vi.mock("@tanstack/react-router", async original => ({
  ...await original<typeof import("@tanstack/react-router")>(),
  useNavigate: () => mocks.navigate,
  Link: ({ children, to, params, search, ...props }: { children: ReactNode; to: string; params?: unknown; search?: unknown }) => <a {...props} href={to} onClick={event => { event.preventDefault(); mocks.navigate({ to, ...(params ? { params } : {}), ...(search ? { search } : {}) }); }}>{children}</a>,
}));

const routePreferences: RoutePreferences = {
  conditions: { tactile_discontinuity: "no_preference", stairs_or_steps: "must_avoid", ramps: "no_preference", vehicles: "no_preference" },
  distance: "other_preferences",
};
const completedAvoidStairs: Prefs = { ...DEFAULT_PREFS, routePreferences, routePreferencesCompleted: true };
const completedDefault: Prefs = { ...DEFAULT_PREFS, routePreferencesCompleted: true };

function manifestWithStairs() {
  const m = syntheticManifest();
  m.segments = [{ id: "stairs", escada: true }];
  m.routes[0]!.segment_ids = ["stairs"];
  return m;
}
function baseState(m = syntheticManifest(), prefs = completedDefault) {
  return { ready: true, pkg: { manifest: m }, prefs, session: null, setPrefs: mocks.setPrefs, setSession: mocks.setSession,
    beginSession: mocks.beginSession, endJourney: mocks.endJourney, navigationActive: false };
}

beforeEach(() => {
  mocks.navigate.mockReset(); mocks.setPrefs.mockReset(); mocks.setSession.mockReset(); mocks.beginSession.mockReset(); mocks.endJourney.mockReset();
  mocks.endJourney.mockResolvedValue(true);
});
afterEach(() => { cleanup(); vi.restoreAllMocks(); });

const PointsComponent = PointsRoute.options.component!;
const RoutesComponent = RoutesRoute.options.component!;
const PreparationComponent = PreparationRoute.options.component!;
const AudioComponent = AudioRoute.options.component!;
const PreferencesFormComponent = PreferencesFormRoute.options.component!;
const PreferencesComponent = PreferencesRoute.options.component!;

describe("first-use gates and saved summaries", () => {
  it("gates direct points without exposing origin or destination and preserves return search", () => {
    mocks.app.mockReturnValue(baseState(syntheticManifest(), DEFAULT_PREFS));
    vi.spyOn(PointsRoute, "useSearch").mockReturnValue({ origin: "A", destination: "B", originLocality: "campus" });
    render(<PointsComponent />);
    expect(screen.queryByLabelText("Origem")).not.toBeInTheDocument();
    expect(screen.queryByLabelText("Destino")).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("link", { name: "Responder preferências e continuar" }));
    expect(mocks.navigate).toHaveBeenCalledWith({ to: "/preferencias-trajeto", search: routePreferencesSearch("pontos", { origin: "A", destination: "B", originLocality: "campus" }) });
  });

  it("skips the gate on later use and keeps the editable summary before point fields", () => {
    mocks.app.mockReturnValue(baseState());
    vi.spyOn(PointsRoute, "useSearch").mockReturnValue({ origin: "", destination: "" });
    render(<PointsComponent />);
    expect(screen.getByLabelText("Origem")).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Suas preferências do trajeto" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Editar preferências do trajeto" })).toBeInTheDocument();
  });

  it("gates direct alternatives before exposing route details", () => {
    mocks.app.mockReturnValue(baseState(syntheticManifest(), DEFAULT_PREFS));
    vi.spyOn(RoutesRoute, "useSearch").mockReturnValue({ origin: "A", destination: "B" });
    render(<RoutesComponent />);
    expect(screen.getByRole("heading", { name: "Preferências do trajeto" })).toBeInTheDocument();
    expect(screen.queryByText("Roteiro sintético de validação.")).not.toBeInTheDocument();
  });

  it("sends audio continue to route preferences only when they are incomplete", () => {
    mocks.app.mockReturnValue(baseState(syntheticManifest(), DEFAULT_PREFS));
    render(<AudioComponent />);
    fireEvent.click(screen.getByLabelText("Áudios do SigaBem"));
    fireEvent.click(screen.getByRole("button", { name: "Continuar" }));
    expect(mocks.navigate).toHaveBeenCalledWith({ to: "/preferencias-trajeto", search: routePreferencesSearch("pontos") });
  });
});

describe("incompatible route consultation and direct preparation", () => {
  it("explains zero compatible routes and exposes reasons without a selection action", () => {
    const m = manifestWithStairs();
    mocks.app.mockReturnValue(baseState(m, completedAvoidStairs));
    vi.spyOn(RoutesRoute, "useSearch").mockReturnValue({ origin: "A", destination: "B" });
    render(<RoutesComponent />);
    expect(screen.getByText("Nenhum trajeto disponível neste mapa atende a todas as suas exigências.")).toBeInTheDocument();
    expect(screen.getByText(/Isso não significa que não exista um caminho físico/)).toBeInTheDocument();
    expect(screen.getAllByRole("article")[0]).toHaveTextContent("Escadas e degraus: condição presente.");
    expect(screen.queryByRole("link", { name: /Confirmar este trajeto|Escolher trajeto recomendado|Escolher este trajeto/ })).not.toBeInTheDocument();
    expect(mocks.beginSession).not.toHaveBeenCalled();
  });

  it("blocks a contradictory direct setup URL but preserves a pinned session resume", () => {
    const m = manifestWithStairs();
    vi.spyOn(PreparationRoute, "useParams").mockReturnValue({ routeId: "grouped" });
    vi.spyOn(PreparationRoute, "useSearch").mockReturnValue({});
    mocks.app.mockReturnValue(baseState(m, completedAvoidStairs));
    render(<PreparationComponent />);
    expect(screen.getByText("Este trajeto não atende às suas exigências.")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Iniciar" })).not.toBeInTheDocument();
    expect(mocks.beginSession).not.toHaveBeenCalled();

    cleanup();
    const session = startSession(m, "grouped");
    mocks.app.mockReturnValue({ ...baseState(m, completedAvoidStairs), session, navigationActive: true });
    render(<PreparationComponent />);
    expect(screen.getByRole("link", { name: "Retomar trajeto" })).toBeInTheDocument();
    expect(screen.getByText(/A sessão foi preservada; as novas escolhas serão aplicadas somente a futuros trajetos/)).toBeInTheDocument();
  });
});

describe("editing and resetting without changing journey state", () => {
  it("persists route edits with output, font, contrast and detail while preserving active map and session", () => {
    const m = syntheticManifest();
    const session = startSession(m, "grouped");
    const custom: Prefs = { ...completedDefault, fontScale: 200, highContrast: true, outputMode: "screen_reader", detailMode: "detalhado" };
    const pkg = { manifest: m };
    mocks.app.mockReturnValue({ ...baseState(m, custom), pkg, session, navigationActive: true });
    vi.spyOn(PreferencesFormRoute, "useSearch").mockReturnValue(routePreferencesSearch("rota", { routeId: "grouped", origin: "A", destination: "B", originLocality: "campus" }));
    render(<PreferencesFormComponent />);
    fireEvent.click(screen.getAllByLabelText("Preciso evitar")[1]!);
    fireEvent.click(screen.getByRole("button", { name: "Salvar e continuar" }));
    expect(mocks.setPrefs).toHaveBeenCalledWith(expect.objectContaining({ fontScale: 200, highContrast: true, outputMode: "screen_reader", detailMode: "detalhado", routePreferencesCompleted: true }));
    expect(mocks.setPrefs.mock.calls[0]![0].routePreferences.conditions.stairs_or_steps).toBe("must_avoid");
    expect(mocks.setSession).not.toHaveBeenCalled(); expect(mocks.beginSession).not.toHaveBeenCalled(); expect(mocks.endJourney).not.toHaveBeenCalled();
    expect(mocks.navigate).toHaveBeenCalledWith({ to: "/rota/$routeId", params: { routeId: "grouped" }, search: { originLocality: "campus" } });
  });

  it("restore preferences intentionally resets the onboarding marker without touching map or session", async () => {
    const session = startSession(syntheticManifest(), "grouped");
    mocks.app.mockReturnValue({ ...baseState(syntheticManifest(), completedAvoidStairs), session, confirm: vi.fn().mockResolvedValue(true), reviewAccess: "none", reviewEnabled: false, repositoryUserId: null });
    render(<PreferencesComponent />);
    fireEvent.click(screen.getByRole("button", { name: "Restaurar preferências" }));
    await waitFor(() => expect(mocks.setPrefs).toHaveBeenCalledWith(DEFAULT_PREFS));
    expect(mocks.setPrefs.mock.calls[0]![0].routePreferencesCompleted).toBe(false);
    expect(mocks.setSession).not.toHaveBeenCalled(); expect(mocks.beginSession).not.toHaveBeenCalled();
  });
});


it('keeps technical ranking explanations out of the preference summary',()=>{
 const {rerender}=render(<RoutePreferencesSummary manifest={accessFixture()} preferences={routePreferences} search={routePreferencesSearch('pontos')}/>);
 expect(screen.queryByText(/O mapa inclui a classificação dos trajetos calculada/)).toBeNull();
 expect(screen.queryByText(/O mapa não fornece pontuações avançadas/)).toBeNull();
 rerender(<RoutePreferencesSummary manifest={syntheticManifest()} preferences={routePreferences} search={routePreferencesSearch('pontos')}/>);
 expect(screen.queryByText(/O mapa não fornece pontuações avançadas/)).toBeNull();
});
