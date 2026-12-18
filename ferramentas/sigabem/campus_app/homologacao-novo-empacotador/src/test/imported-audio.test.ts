import { afterEach, describe, expect, it, vi } from "vitest";
import { canPauseRecording, createImportedAudioPlayer, createLogicalAudioPlayer } from "../lib/imported-audio";

describe("imported audio transitions", () => {
  afterEach(() => vi.unstubAllGlobals());
  it.each([[null,false],[NaN,false],[Infinity,false],[59.9,false],[60,false],[60.1,true]] as const)("gates pause for duration %s", (duration, expected) => {
    expect(canPauseRecording(duration)).toBe(expected);
  });
  it("passes MP3 Blob unchanged to the existing player", async () => {
    const blob=new Blob([new Uint8Array([255,251])],{type:"audio/mpeg"});
    const createObjectURL=vi.fn(()=>"blob:mp3");
    class AudioMock { play=()=>Promise.resolve(); pause=vi.fn(); removeAttribute=vi.fn(); load=vi.fn(); }
    vi.stubGlobal("Audio",AudioMock); vi.stubGlobal("URL",{createObjectURL,revokeObjectURL:vi.fn()});
    const player=createImportedAudioPlayer(); await expect(player.play(blob,vi.fn())).resolves.toBe(true);
    expect(createObjectURL).toHaveBeenCalledWith(blob); expect(blob.type).toBe("audio/mpeg"); player.stop();
  });
  it("synchronously pauses, removes source and releases the previous recording", async () => {
    const events: string[] = [];
    class AudioMock {
      play = () => { events.push("play"); return Promise.resolve(); };
      pause = () => { events.push("pause"); };
      removeAttribute = (name: string) => { events.push(`remove:${name}`); };
      load = () => { events.push("load"); };
    }
    vi.stubGlobal("Audio", AudioMock);
    vi.stubGlobal("URL", { createObjectURL: () => "blob:synthetic", revokeObjectURL: () => events.push("revoke") });
    const player = createImportedAudioPlayer();
    await player.play(new Blob(), vi.fn());
    player.stop();
    expect(events).toEqual(["play", "pause", "remove:src", "load", "revoke"]);
    await player.play(new Blob(), vi.fn());
    await player.play(new Blob(), vi.fn());
    expect(events.slice(-5)).toEqual(["pause", "remove:src", "load", "revoke", "play"]);
  });
  it("does not display a delayed failure from a recording stopped during a transition", async () => {
    let rejectPlay: ((reason: Error) => void) | undefined;
    class AudioMock {
      play = () => new Promise<void>((_, reject) => { rejectPlay = reject; });
      pause = vi.fn();
      removeAttribute = vi.fn();
      load = vi.fn();
    }
    vi.stubGlobal("Audio", AudioMock);
    vi.stubGlobal("URL", { createObjectURL: () => "blob:synthetic", revokeObjectURL: vi.fn() });
    const player = createImportedAudioPlayer();
    const error = vi.fn();
    const pending = player.play(new Blob(), error);
    player.stop();
    if (!rejectPlay) throw new Error("Playback did not start");
    rejectPlay(new Error("stopped"));
    await pending;
    expect(error).not.toHaveBeenCalled();
  });
});

describe("logical audio metadata worker pool", () => {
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
    onplaying?: () => void;
    pause = vi.fn();
    removeAttribute = vi.fn();
    load = vi.fn();
    play = vi.fn(() => Promise.resolve());
    constructor(url?: string) { this.output = url !== undefined; AudioMock.all.push(this); }
  }
  const outputs = () => AudioMock.all.filter(audio => audio.output);
  const probes = () => AudioMock.all.filter(audio => !audio.output);
  const pendingProbes = () => probes().filter(probe => !probe.pause.mock.calls.length);
  const clips = (count: number) => Array.from({ length: count }, (_, index) => ({
    id: `clip-${index}`, blob: new Blob([String(index)]),
  }));

  afterEach(() => vi.unstubAllGlobals());
  function setup() {
    AudioMock.all = [];
    vi.stubGlobal("Audio", AudioMock);
    vi.stubGlobal("URL", { createObjectURL: vi.fn(() => "blob:synthetic"), revokeObjectURL: vi.fn() });
  }

  it("starts playback immediately, runs at most four probes and sums repeated occurrences", async () => {
    setup();
    const player = createLogicalAudioPlayer();
    const items = clips(6);
    const onDuration = vi.fn();
    await expect(player.play([...items, items[0]!], vi.fn(), { onDuration })).resolves.toBe(true);
    expect(outputs()).toHaveLength(1);
    expect(outputs()[0]!.play).toHaveBeenCalledOnce();
    expect(probes()).toHaveLength(4);
    expect(probes().every(probe => !probe.play.mock.calls.length)).toBe(true);

    while (pendingProbes().length) {
      expect(pendingProbes().length).toBeLessThanOrEqual(4);
      const probe = pendingProbes()[0]!;
      probe.duration = 10;
      probe.onloadedmetadata?.();
    }
    await vi.waitFor(() => expect(onDuration).toHaveBeenLastCalledWith(70));
    expect(probes()).toHaveLength(6);
    player.stop();
  });

  it("cancels active probes and never starts queued probes after stop", async () => {
    setup();
    const player = createLogicalAudioPlayer();
    const onDuration = vi.fn();
    const onError = vi.fn();
    await player.play(clips(8), onError, { onDuration });
    const staleReads = probes().map(probe => probe.onloadedmetadata);
    expect(probes()).toHaveLength(4);
    player.stop();
    staleReads.forEach(read => read?.());
    await Promise.resolve();
    await Promise.resolve();
    expect(probes()).toHaveLength(4);
    expect(probes().every(probe => probe.pause.mock.calls.length === 1)).toBe(true);
    expect(onDuration).toHaveBeenCalledTimes(1);
    expect(onDuration).toHaveBeenCalledWith(null);
    expect(onError).not.toHaveBeenCalled();
  });

  it("invalidates pending metadata before the single final logical ended callback", async () => {
    setup();
    const player = createLogicalAudioPlayer();
    const onDuration = vi.fn();
    const onEnded = vi.fn();
    const onError = vi.fn();
    await player.play(clips(2), onError, { onDuration, onEnded });
    const staleReads = probes().map(probe => probe.onloadedmetadata);
    outputs()[0]!.onended?.();
    outputs()[1]!.onended?.();
    expect(onEnded).toHaveBeenCalledOnce();
    const durationCalls = onDuration.mock.calls.length;
    staleReads.forEach(read => read?.());
    await Promise.resolve();
    await Promise.resolve();
    expect(onEnded).toHaveBeenCalledOnce();
    expect(onDuration).toHaveBeenCalledTimes(durationCalls);
    expect(onDuration).toHaveBeenLastCalledWith(null);
    expect(onError).not.toHaveBeenCalled();
  });

  it("does not cache non-finite measurements", async () => {
    setup();
    const player = createLogicalAudioPlayer();
    const item = clips(1)[0]!;
    const onDuration = vi.fn();
    await player.play([item], vi.fn(), { onDuration });
    probes()[0]!.duration = Infinity;
    probes()[0]!.onerror?.();
    await vi.waitFor(() => expect(onDuration).toHaveBeenCalledTimes(2));
    expect(onDuration).toHaveBeenLastCalledWith(null);
    player.stop();
    await player.play([item], vi.fn(), { onDuration });
    expect(probes()).toHaveLength(2);
    player.stop();
  });
});
