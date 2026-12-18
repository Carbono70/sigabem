/** One imported recording at a time; generation invalidates every stale callback. */
export function createImportedAudioPlayer() {
  let audio: HTMLAudioElement | null = null;
  let url: string | null = null;
  let generation = 0;
  const stop = () => {
    generation++;
    if (audio) { audio.pause(); audio.removeAttribute("src"); audio.load(); }
    audio = null;
    if (url) URL.revokeObjectURL(url);
    url = null;
  };
  const play = async (blob: Blob, onError: () => void, callbacks: { onStarted?: () => void; onEnded?: () => void } = {}): Promise<boolean> => {
    stop();
    const current = generation;
    url = URL.createObjectURL(blob);
    audio = new Audio(url);
    const element = audio;
    let started = false;
    const markStarted = () => { if (current !== generation || started) return; started = true; callbacks.onStarted?.(); };
    element.onplaying = markStarted;
    element.onended = () => { if (current === generation) callbacks.onEnded?.(); };
    element.onerror = () => { if (current === generation) { stop(); onError(); } };
    try {
      await element.play();
      if (current !== generation) return false;
      markStarted();
      return true;
    } catch { if (current === generation) { stop(); onError(); } return false; }
  };
  return { stop, play };
}
