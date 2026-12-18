import { afterEach, describe, expect, it, vi } from "vitest";
import { createImportedAudioPlayer } from "../lib/imported-audio";

describe("imported audio transitions", () => {
  afterEach(() => vi.unstubAllGlobals());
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