import { useCallback, useLayoutEffect, useRef, useState } from "react";
import { createLogicalAudioPlayer, type ImportedAudioClip } from "@/lib/imported-audio";

export interface NavigationRecording { id: string; blob?: Blob; clips?: ImportedAudioClip[] }
const clipsFor = (recording: NavigationRecording): ImportedAudioClip[] =>
  recording.clips ?? (recording.blob ? [{ id: recording.id, blob: recording.blob }] : []);

/** Only navigation mounts this hook. Complete mode remains manual; sections use an ordered queue. */
export function useNavigationAudio({ contentKey, enabled, automatic, recordings }: {
  contentKey: string; enabled: boolean; automatic: boolean; recordings: NavigationRecording[];
}) {
  const [player] = useState(createLogicalAudioPlayer);
  const generation = useRef(0);
  const current = useRef({ enabled, recordings });
  current.current = { enabled, recordings };
  const [heard, setHeard] = useState<Set<string>>(new Set());
  const [playing, setPlaying] = useState(false);
  const [duration, setDuration] = useState<number | null>(null);
  const [message, setMessage] = useState("");
  const stop = useCallback(() => {
    generation.current++;
    player.stop();
    setPlaying(false);
    setDuration(null);
  }, [player]);
  const playQueue = useCallback((queue: NavigationRecording[], auto: boolean) => {
    stop();
    if (!current.current.enabled || !queue.length) return;
    const ticket = generation.current;
    setMessage("");
    const fail = () => {
      if (ticket !== generation.current) return;
      generation.current++;
      setPlaying(false);
      setDuration(null);
      setMessage(auto ? "O áudio não iniciou automaticamente. Use Ouvir instrução para tentar novamente." : "Não foi possível reproduzir o áudio. Tente novamente.");
    };
    const next = (index: number) => {
      const recording = queue[index];
      if (!recording || ticket !== generation.current || !current.current.enabled) return;
      const clips = clipsFor(recording);
      if (!clips.length) { fail(); return; }
      setDuration(null);
      void player.play(clips, fail, {
        onStarted: () => {
          if (ticket !== generation.current) return;
          setHeard(previous => new Set(previous).add(recording.id));
          setPlaying(true);
        },
        onDuration: value => {
          if (ticket === generation.current) setDuration(value);
        },
        onEnded: () => {
          if (ticket !== generation.current) return;
          setPlaying(false);
          setDuration(null);
          next(index + 1);
        },
      });
    };
    next(0);
  }, [player, stop]);
  useLayoutEffect(() => {
    stop(); setHeard(new Set()); setMessage("");
    let cancelled = false;
    // StrictMode's first setup is cancelled before this task; no duplicate play attempts.
    queueMicrotask(() => {
      if (!cancelled && enabled && automatic) playQueue(current.current.recordings, true);
    });
    return () => { cancelled = true; generation.current++; player.stop(); };
  }, [contentKey, enabled, automatic, player, playQueue, stop]);
  const play = useCallback((id: string, source: Blob | ImportedAudioClip[]) =>
    playQueue([{ id, ...(Array.isArray(source) ? { clips: source } : { blob: source }) }], false), [playQueue]);
  return { stop, play, playing, duration, heard, message };
}

