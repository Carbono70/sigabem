import { useCallback, useLayoutEffect, useRef, useState } from "react";
import { createImportedAudioPlayer } from "@/lib/imported-audio";

export interface NavigationRecording { id: string; blob: Blob }

/** Only navigation mounts this hook. Complete mode remains manual; sections use an ordered queue. */
export function useNavigationAudio({ contentKey, enabled, automatic, recordings }: {
  contentKey: string; enabled: boolean; automatic: boolean; recordings: NavigationRecording[];
}) {
  const [player] = useState(createImportedAudioPlayer);
  const generation = useRef(0);
  const current = useRef({ enabled, recordings });
  current.current = { enabled, recordings };
  const [heard, setHeard] = useState<Set<string>>(new Set());
  const [playing, setPlaying] = useState(false);
  const [message, setMessage] = useState("");
  const stop = useCallback(() => { generation.current++; player.stop(); setPlaying(false); }, [player]);
  const playQueue = useCallback((queue: NavigationRecording[], auto: boolean) => {
    stop();
    if (!current.current.enabled || !queue.length) return;
    const ticket = generation.current;
    setMessage("");
    const next = (index: number) => {
      const recording = queue[index];
      if (!recording || ticket !== generation.current || !current.current.enabled) return;
      void player.play(recording.blob, () => {
        if (ticket !== generation.current) return;
        generation.current++;
        setPlaying(false);
        setMessage(auto ? "O áudio não iniciou automaticamente. Use Ouvir instrução para tentar novamente." : "Não foi possível reproduzir o áudio. Tente ouvir novamente.");
      }, {
        onStarted: () => {
          if (ticket !== generation.current) return;
          setHeard(previous => new Set(previous).add(recording.id));
          setPlaying(true);
        },
        onEnded: () => {
          if (ticket !== generation.current) return;
          setPlaying(false);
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
  const play = useCallback((id: string, blob: Blob) => playQueue([{ id, blob }], false), [playQueue]);
  return { stop, play, playing, heard, message };
}
