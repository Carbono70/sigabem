import type { ReactNode } from "react";
import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { Route } from "../routes/percurso";
import { syntheticManifest } from "./navigation-fixture";
import { DEFAULT_PREFS } from "../lib/prefs";
import { startSession, type Session } from "../lib/navigation";

const mocks = vi.hoisted(() => ({ app:vi.fn(), setSession:vi.fn(), navigate:vi.fn() }));
vi.mock("@/lib/app-state",() => ({useApp:mocks.app}));
vi.mock("@tanstack/react-router",async importOriginal => ({
  ...await importOriginal<typeof import("@tanstack/react-router")>(),useNavigate:() => mocks.navigate,
  Link:({children,...props}:{children:ReactNode}) => <a {...props}>{children}</a>,
}));
let playCount = 0;
let blocked = false;
const m = syntheticManifest();
m.audio = [{id:"a1",path:"audio/test.wav",sha256:"0".repeat(64),text_hash:"0".repeat(64)}];
m.sections.forEach(s => {s.audio_id="a1";});
m.routes.forEach(r => {r.farewell_audio_id="a1";});
function open(mode: "trecho" | "detalhado" = "trecho") {
  const route = m.routes[0]; if (!route) throw new Error("Missing route");
  let session: Session | null = startSession(m,route.id,null,"guidance",mode);
  const state = {ready:true,pkg:{manifest:m,audio:{a1:new Blob(["test"])}},prefs:{...DEFAULT_PREFS},session:session as Session | null,setSession:mocks.setSession};
  mocks.app.mockImplementation(() => state);
  const Component = Route.options.component; if(!Component) throw new Error("Missing component");
  const view = render(<Component />);
  mocks.setSession.mockImplementation((next:Session | null) => {session=next; state.session=next; view.rerender(<Component />);});
  return {state,...view,Component};
}
beforeEach(() => {
  playCount=0; blocked=false; mocks.setSession.mockReset();
  class AudioMock { play = () => {playCount++;return blocked ? Promise.reject(new Error("blocked")) : Promise.resolve();}; pause(){} removeAttribute(){} load(){} }
  vi.stubGlobal("Audio",AudioMock);
  vi.stubGlobal("URL",{createObjectURL:() => "blob:test",revokeObjectURL:vi.fn()});
});
afterEach(() => {cleanup();vi.unstubAllGlobals();});
describe("percurso audio integration",() => {
  it("autoplays section once, ignores a confirmed-index-only update and plays the next section",async () => {
    const {state,rerender,Component} = open();
    await screen.findByRole("button",{name:"Ouvir novamente"});
    expect(playCount).toBe(1);
    if(!state.session) throw new Error("Missing session");
    state.session={...state.session,confirmedIndex:0};
    rerender(<Component />);
    await act(async () => {});
    expect(playCount).toBe(1);
    fireEvent.click(screen.getByRole("button",{name:"Cheguei. Próximo trecho"}));
    await waitFor(() => expect(playCount).toBe(2));
    expect(state.session?.consultIndex).toBe(3);
  });
  it("failed autoplay keeps the first-play label and allows manual recovery",async () => {
    blocked=true;open();
    await screen.findByRole("alert");
    expect(screen.getByRole("button",{name:"Ouvir instrução"})).toBeInTheDocument();
    blocked=false;
    fireEvent.click(screen.getByRole("button",{name:"Ouvir instrução"}));
    await screen.findByRole("button",{name:"Ouvir novamente"});
    expect(playCount).toBe(2);
  });
  it("starts detailed content on entry and never mutates checkpoints from playback",async () => {
    const {state} = open("detalhado");
    await screen.findByRole("button",{name:"Ouvir novamente"});
    expect(state.session?.confirmedIndex).toBe(-1);
    expect(mocks.setSession).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button",{name:"Cheguei. Próximo segmento"}));
    await waitFor(() => expect(playCount).toBe(2));
    expect(state.session?.confirmedIndex).toBe(0);
  });
  it("keeps farewell explicit and preserves playback across finalization, but reload remains silent",async () => {
    const {state,rerender,Component,unmount}=open();
    await screen.findByRole("button",{name:"Ouvir novamente"});
    if(!state.session) throw new Error("Missing session");
    state.session={...state.session,arrived:true};rerender(<Component />);
    await act(async () => {});
    expect(playCount).toBe(1);
    fireEvent.click(screen.getByRole("button",{name:"Finalizar trajeto"}));
    await screen.findByRole("button",{name:"Ouvir novamente"});
    expect(playCount).toBe(2);
    unmount();render(<Component />);
    await act(async () => {});
    expect(playCount).toBe(2);
    expect(screen.getByRole("button",{name:"Ouvir despedida"})).toBeInTheDocument();
  });
});
