import { StrictMode, type ReactNode } from "react";
import { act, cleanup, renderHook, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { useNavigationAudio } from "../hooks/use-navigation-audio";

let audios: AudioMock[];
let rejectNext = false;
class AudioMock {
  onplaying?: () => void;
  onended?: () => void;
  onerror?: () => void;
  pause = vi.fn(); removeAttribute = vi.fn(); load = vi.fn();
  play = vi.fn(() => rejectNext ? Promise.reject(new Error("blocked")) : Promise.resolve());
  constructor() { audios.push(this); }
}
const recordings: [{ id:string; blob:Blob }, { id:string; blob:Blob }] = [{ id:"one", blob:new Blob(["one"]) },{ id:"two",blob:new Blob(["two"]) }];
const props = {contentKey:"section1",enabled:true,automatic:true,recordings:[recordings[0]]};
beforeEach(() => {
  audios = []; rejectNext = false;
  vi.stubGlobal("Audio",AudioMock);
  vi.stubGlobal("URL",{createObjectURL:vi.fn(() => "blob:test"),revokeObjectURL:vi.fn()});
});
afterEach(() => { cleanup(); vi.unstubAllGlobals(); });
describe("navigation recordings", () => {
  it("starts first instruction once under StrictMode and updates ended without repeating", async () => {
    const {result,rerender} = renderHook(useNavigationAudio,{initialProps:props,wrapper:({children}:{children:ReactNode}) => <StrictMode>{children}</StrictMode>});
    await waitFor(() => expect(result.current.heard.has("one")).toBe(true));
    expect(audios).toHaveLength(1);
    expect(result.current.playing).toBe(true);
    act(() => audios[0]?.onended?.());
    expect(result.current.playing).toBe(false);
    rerender({...props,recordings:[...props.recordings]});
    await act(async () => {});
    expect(audios).toHaveLength(1);
  });
  it("keeps failed autoplay unheard and permits manual retry", async () => {
    rejectNext = true;
    const {result} = renderHook(useNavigationAudio,{initialProps:props});
    await waitFor(() => expect(result.current.message).toContain("não iniciou automaticamente"));
    expect(result.current.heard.size).toBe(0);
    expect(result.current.playing).toBe(false);
    rejectNext = false;
    act(() => result.current.play("one",recordings[0].blob));
    await waitFor(() => expect(result.current.heard.has("one")).toBe(true));
  });
  it("stops synchronously on transitions, resets heard and plays again on review and resume", async () => {
    const {result,rerender,unmount} = renderHook(useNavigationAudio,{initialProps:props});
    await waitFor(() => expect(result.current.playing).toBe(true));
    rerender({...props,contentKey:"section2",recordings:[recordings[1]]});
    expect(audios[0]?.pause).toHaveBeenCalledOnce();
    expect(result.current.heard.size).toBe(0);
    await waitFor(() => expect(result.current.heard.has("two")).toBe(true));
    rerender(props);
    await waitFor(() => expect(audios).toHaveLength(3));
    rerender({...props,contentKey:"paused",automatic:false});
    expect(audios[2]?.pause).toHaveBeenCalledOnce();
    rerender(props);
    await waitFor(() => expect(audios).toHaveLength(4));
    unmount();
    expect(audios[3]?.pause).toHaveBeenCalledOnce();
  });
  it("never plays in screen reader mode and cancels when preference changes", async () => {
    const {result,rerender} = renderHook(useNavigationAudio,{initialProps:{...props,enabled:false}});
    await act(async () => {});
    act(() => result.current.play("one",recordings[0].blob));
    expect(audios).toHaveLength(0);
    rerender(props);
    await waitFor(() => expect(result.current.playing).toBe(true));
    rerender({...props,enabled:false});
    expect(audios[0]?.pause).toHaveBeenCalledOnce();
    expect(result.current.playing).toBe(false);
  });
  it("sequences section fallback only on ended and stop cancels the rest", async () => {
    const {result} = renderHook(useNavigationAudio,{initialProps:{...props,recordings}});
    await waitFor(() => expect(result.current.heard.has("one")).toBe(true));
    expect(audios).toHaveLength(1);
    act(() => audios[0]?.onended?.());
    await waitFor(() => expect(result.current.heard.has("two")).toBe(true));
    act(() => result.current.stop());
    act(() => audios[1]?.onended?.());
    expect(audios).toHaveLength(2);
    expect(result.current.playing).toBe(false);
  });
  it("legacy complete and farewell never autoplay, manual farewell marks only actual success", async () => {
    const {result,rerender} = renderHook(useNavigationAudio,{initialProps:{...props,automatic:false}});
    await act(async () => {});
    expect(audios).toHaveLength(0);
    rerender({...props,contentKey:"arrived",automatic:false});
    act(() => result.current.play("farewell",recordings[0].blob));
    await waitFor(() => expect(result.current.heard.has("farewell")).toBe(true));
    rerender({...props,contentKey:"arrived",automatic:false});
    expect(audios).toHaveLength(1);
    expect(audios[0]?.pause).not.toHaveBeenCalled();
  });
  it("ignores a pending play promise after synchronous stop", async () => {
    let resolve: (() => void) | undefined;
    const pending = new Promise<void>(r => {resolve=r;});
    class PendingAudio extends AudioMock { override play = vi.fn(() => pending); }
    vi.stubGlobal("Audio",PendingAudio);
    const {result} = renderHook(useNavigationAudio,{initialProps:props});
    await waitFor(() => expect(audios).toHaveLength(1));
    act(() => result.current.stop());
    await act(async () => {resolve?.(); await pending;});
    expect(result.current.heard.size).toBe(0);
    expect(result.current.playing).toBe(false);
  });
});
