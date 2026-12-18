import type { ReactNode } from "react";
import { act, cleanup, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { Route } from "../routes/percurso";
import { playlistFixture } from "./playlist-fixture";
import { startSession, type Session } from "../lib/navigation";
import { DEFAULT_PREFS } from "../lib/prefs";

const mocks = vi.hoisted(() => ({ app: vi.fn(), setSession: vi.fn(), navigate: vi.fn() }));
vi.mock("@/lib/app-state", () => ({ useApp: mocks.app }));
vi.mock("@tanstack/react-router", async original => ({
  ...await original<typeof import("@tanstack/react-router")>(), useNavigate: () => mocks.navigate,
  Link: ({ children }: { children: ReactNode }) => <a>{children}</a>,
}));
class AudioMock {
  static all: AudioMock[] = [];
  output: boolean;
  duration = NaN;
  src = "";
  preload = "";
  onloadedmetadata?: () => void;
  ondurationchange?: () => void;
  onended?: () => void;
  onerror?: () => void;
  pause = vi.fn(); removeAttribute = vi.fn(); load = vi.fn();
  play = vi.fn(() => Promise.resolve());
  constructor(url?: string) { this.output = url !== undefined; AudioMock.all.push(this); }
}
const outputs = () => AudioMock.all.filter(audio => audio.output);
const probes = () => AudioMock.all.filter(audio => !audio.output);

afterEach(() => { cleanup(); vi.unstubAllGlobals(); vi.clearAllMocks(); });

it("uses total real playlist duration and never mutates checkpoints from logical playback", async () => {
  AudioMock.all = [];
  vi.stubGlobal("Audio", AudioMock);
  vi.stubGlobal("URL", { createObjectURL: () => "blob:synthetic", revokeObjectURL: vi.fn() });
  const m = await playlistFixture();
  const session = startSession(m, m.routes[0]!.id, null, "guidance", "trecho");
  const state = { ready: true, pkg: { manifest: m, audio: {
    "clip-a": new Blob(["a"]), "clip-b": new Blob(["b"]),
  } }, prefs: DEFAULT_PREFS, session, setSession: mocks.setSession };
  mocks.app.mockReturnValue(state);
  const Component = Route.options.component!;
  render(<Component />);
  await screen.findByRole("button", { name: "Ouvir novamente" });
  await waitFor(() => expect(probes()).toHaveLength(2));
  expect(probes().every(probe => !probe.play.mock.calls.length)).toBe(true);
  await act(async () => {
    probes()[0]!.duration = 30; probes()[0]!.onloadedmetadata?.();
    probes()[1]!.duration = 29.9; probes()[1]!.ondurationchange?.();
  });
  expect(await screen.findByRole("button", { name: "Pausar áudio" })).toBeInTheDocument();
  expect(session.confirmedIndex).toBe(-1);
  expect(session.consultIndex).toBe(0);
  expect(mocks.setSession).not.toHaveBeenCalled();

  act(() => outputs()[0]?.onended?.());
  await waitFor(() => expect(outputs()).toHaveLength(2));
  act(() => outputs()[1]?.onended?.());
  await waitFor(() => expect(outputs()).toHaveLength(3));
  expect(session.confirmedIndex).toBe(-1);
  act(() => outputs()[2]?.onended?.());
  await waitFor(() => expect(screen.queryByRole("button", { name: "Pausar áudio" })).not.toBeInTheDocument());
  expect(mocks.setSession).not.toHaveBeenCalled();
  expect(session).toMatchObject({ confirmedIndex: -1, consultIndex: 0, arrived: false });
});

