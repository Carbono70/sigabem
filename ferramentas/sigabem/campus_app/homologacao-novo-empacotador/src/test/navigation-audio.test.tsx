import { StrictMode, type ReactNode } from "react";
import { act, cleanup, renderHook, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { useNavigationAudio, type NavigationRecording } from "../hooks/use-navigation-audio";

let audios: AudioMock[];
let rejectNext = false;
class AudioMock {
  duration = NaN;
  output: boolean;
  src = "";
  preload = "";
  onloadedmetadata?: () => void;
  ondurationchange?: () => void;
  onplaying?: () => void;
  onended?: () => void;
  onerror?: () => void;
  pause = vi.fn(); removeAttribute = vi.fn(); load = vi.fn();
  play = vi.fn(() => rejectNext ? Promise.reject(new Error("blocked")) : Promise.resolve());
  constructor(url?: string) { this.output = url !== undefined; audios.push(this); }
}
const recordings: [{ id: string; blob: Blob }, { id: string; blob: Blob }] = [
  { id: "one", blob: new Blob(["one"]) }, { id: "two", blob: new Blob(["two"]) },
];
const props = { contentKey: "section1", enabled: true, automatic: true, recordings: [recordings[0]] };
const players = () => audios.filter(audio => audio.output);
const probes = () => audios.filter(audio => !audio.output);

beforeEach(() => {
  audios = []; rejectNext = false;
  vi.stubGlobal("Audio", AudioMock);
  vi.stubGlobal("URL", { createObjectURL: vi.fn(() => "blob:test"), revokeObjectURL: vi.fn() });
});
afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

describe("navigation recordings", () => {
  it("starts first instruction once under StrictMode and updates ended without repeating", async () => {
    const { result, rerender } = renderHook(useNavigationAudio, { initialProps: props, wrapper: ({ children }: { children: ReactNode }) => <StrictMode>{children}</StrictMode> });
    await waitFor(() => expect(result.current.heard.has("one")).toBe(true));
    expect(players()).toHaveLength(1);
    expect(result.current.playing).toBe(true);
    act(() => players()[0]?.onended?.());
    expect(result.current.playing).toBe(false);
    rerender({ ...props, recordings: [...props.recordings] });
    await act(async () => {});
    expect(players()).toHaveLength(1);
  });

  it("keeps failed autoplay unheard and permits manual retry", async () => {
    rejectNext = true;
    const { result } = renderHook(useNavigationAudio, { initialProps: props });
    await waitFor(() => expect(result.current.message).toContain("não iniciou automaticamente"));
    expect(result.current.heard.size).toBe(0);
    expect(result.current.playing).toBe(false);
    rejectNext = false;
    act(() => result.current.play("one", recordings[0].blob));
    await waitFor(() => expect(result.current.heard.has("one")).toBe(true));
  });

  it("stops synchronously on transitions, resets heard and plays again on review and resume", async () => {
    const { result, rerender, unmount } = renderHook(useNavigationAudio, { initialProps: props });
    await waitFor(() => expect(result.current.playing).toBe(true));
    rerender({ ...props, contentKey: "section2", recordings: [recordings[1]] });
    expect(players()[0]?.pause).toHaveBeenCalledOnce();
    expect(result.current.heard.size).toBe(0);
    await waitFor(() => expect(result.current.heard.has("two")).toBe(true));
    rerender(props);
    await waitFor(() => expect(players()).toHaveLength(3));
    rerender({ ...props, contentKey: "paused", automatic: false });
    expect(players()[2]?.pause).toHaveBeenCalledOnce();
    rerender(props);
    await waitFor(() => expect(players()).toHaveLength(4));
    unmount();
    expect(players()[3]?.pause).toHaveBeenCalledOnce();
  });

  it("never plays in screen reader mode and cancels when preference changes", async () => {
    const { result, rerender } = renderHook(useNavigationAudio, { initialProps: { ...props, enabled: false } });
    await act(async () => {});
    act(() => result.current.play("one", recordings[0].blob));
    expect(players()).toHaveLength(0);
    rerender(props);
    await waitFor(() => expect(result.current.playing).toBe(true));
    rerender({ ...props, enabled: false });
    expect(players()[0]?.pause).toHaveBeenCalledOnce();
    expect(result.current.playing).toBe(false);
  });

  it("sequences independent section fallback only on ended and stop cancels the rest", async () => {
    const { result } = renderHook(useNavigationAudio, { initialProps: { ...props, recordings } });
    await waitFor(() => expect(result.current.heard.has("one")).toBe(true));
    expect(players()).toHaveLength(1);
    act(() => players()[0]?.onended?.());
    await waitFor(() => expect(result.current.heard.has("two")).toBe(true));
    act(() => result.current.stop());
    act(() => players()[1]?.onended?.());
    expect(players()).toHaveLength(2);
    expect(result.current.playing).toBe(false);
  });

  it("plays every repeated playlist occurrence and ends the logical reference only after the last", async () => {
    const playlist: NavigationRecording = { id: "playlist", clips: [
      { id: "one", blob: recordings[0].blob }, { id: "two", blob: recordings[1].blob }, { id: "one", blob: recordings[0].blob },
    ] };
    const { result } = renderHook(useNavigationAudio, { initialProps: { ...props, recordings: [playlist] } });
    await waitFor(() => expect(result.current.heard.has("playlist")).toBe(true));
    await act(async () => players()[0]?.onended?.());
    await waitFor(() => expect(players()).toHaveLength(2));
    expect(result.current.playing).toBe(true);
    await act(async () => players()[1]?.onended?.());
    await waitFor(() => expect(players()).toHaveLength(3));
    expect(result.current.playing).toBe(true);
    await act(async () => players()[2]?.onended?.());
    expect(result.current.playing).toBe(false);
    expect(players()).toHaveLength(3);
  });

  it("does not skip a failed intermediate playlist clip", async () => {
    const playlist: NavigationRecording = { id: "playlist", clips: [
      { id: "one", blob: recordings[0].blob }, { id: "two", blob: recordings[1].blob }, { id: "one", blob: recordings[0].blob },
    ] };
    const { result } = renderHook(useNavigationAudio, { initialProps: { ...props, recordings: [playlist] } });
    await waitFor(() => expect(players()).toHaveLength(1));
    act(() => players()[0]?.onended?.());
    await waitFor(() => expect(players()).toHaveLength(2));
    act(() => players()[1]?.onerror?.());
    expect(result.current.message).toMatch(/não iniciou|Não foi possível/);
    expect(result.current.playing).toBe(false);
    expect(players()).toHaveLength(2);
  });

  it("legacy complete and farewell never autoplay, manual farewell marks only actual success", async () => {
    const { result, rerender } = renderHook(useNavigationAudio, { initialProps: { ...props, automatic: false } });
    await act(async () => {});
    expect(players()).toHaveLength(0);
    rerender({ ...props, contentKey: "arrived", automatic: false });
    act(() => result.current.play("farewell", recordings[0].blob));
    await waitFor(() => expect(result.current.heard.has("farewell")).toBe(true));
    rerender({ ...props, contentKey: "arrived", automatic: false });
    expect(players()).toHaveLength(1);
    expect(players()[0]?.pause).not.toHaveBeenCalled();
  });

  it.each([59.9, 60, 60.1])("uses total real duration %s instead of declared metadata", async value => {
    const { result } = renderHook(useNavigationAudio, { initialProps: props });
    await waitFor(() => expect(result.current.playing).toBe(true));
    expect(result.current.duration).toBeNull();
    await act(async () => { probes()[0]!.duration = value; probes()[0]!.onloadedmetadata?.(); });
    await waitFor(() => expect(result.current.duration).toBe(value));
  });

  it("sums repeated occurrences, resets on change and ignores stale metadata", async () => {
    const playlist: NavigationRecording = { id: "playlist", clips: [
      { id: "one", blob: recordings[0].blob }, { id: "two", blob: recordings[1].blob }, { id: "one", blob: recordings[0].blob },
    ] };
    const { result, rerender } = renderHook(useNavigationAudio, { initialProps: { ...props, recordings: [playlist] } });
    await waitFor(() => expect(probes()).toHaveLength(2));
    await act(async () => {
      probes()[0]!.duration = 20; probes()[0]!.onloadedmetadata?.();
      probes()[1]!.duration = 40; probes()[1]!.ondurationchange?.();
    });
    await waitFor(() => expect(result.current.duration).toBe(80));
    rerender({ ...props, contentKey: "section2", recordings: [{ id: "changed", blob: new Blob(["changed"]) }] });
    expect(result.current.duration).toBeNull();
    const oldProbe = probes()[0]!;
    act(() => oldProbe.onloadedmetadata?.());
    expect(result.current.duration).toBeNull();
    await waitFor(() => expect(probes()).toHaveLength(3));
    await act(async () => { probes()[2]!.duration = Infinity; probes()[2]!.onloadedmetadata?.(); });
    expect(result.current.duration).toBeNull();
    act(() => result.current.stop());
    expect(result.current.duration).toBeNull();
  });

  it("ignores a pending play promise after synchronous stop", async () => {
    let resolve: (() => void) | undefined;
    const pending = new Promise<void>(r => { resolve = r; });
    class PendingAudio extends AudioMock { override play = vi.fn(() => pending); }
    vi.stubGlobal("Audio", PendingAudio);
    const { result } = renderHook(useNavigationAudio, { initialProps: props });
    await waitFor(() => expect(players()).toHaveLength(1));
    act(() => result.current.stop());
    await act(async () => { resolve?.(); await pending; });
    expect(result.current.heard.size).toBe(0);
    expect(result.current.playing).toBe(false);
  });
});

