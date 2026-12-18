export function canPauseRecording(duration: number | null): duration is number {
  return duration !== null && Number.isFinite(duration) && duration > 60;
}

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
  const play = async (blob: Blob, onError: () => void, callbacks: { onStarted?: () => void; onEnded?: () => void; onDuration?: (duration: number | null) => void } = {}): Promise<boolean> => {
    stop();
    const current = generation;
    url = URL.createObjectURL(blob);
    audio = new Audio(url);
    const element = audio;
    let started = false;
    const markStarted = () => { if (current !== generation || started) return; started = true; callbacks.onStarted?.(); };
    const readDuration = () => {
      if (current !== generation) return;
      const duration = element.duration;
      callbacks.onDuration?.(Number.isFinite(duration) && duration >= 0 ? duration : null);
    };
    element.onloadedmetadata = readDuration;
    element.ondurationchange = readDuration;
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

export interface ImportedAudioClip { id: string; blob: Blob }
export interface LogicalAudioCallbacks {
  onStarted?: () => void;
  onEnded?: () => void;
  onDuration?: (duration: number | null) => void;
}

/**
 * One generation-guarded owner for a logical reference. Physical clips advance audio only;
 * onEnded fires once, after the final occurrence. Metadata probes never call play().
 */
export function createLogicalAudioPlayer() {
  const player = createImportedAudioPlayer();
  const measured = new WeakMap<Blob, number>();
  const maxConcurrentProbes = 4;
  type PendingProbe = { blob: Blob; resolve: (duration: number | null) => void };
  let generation = 0;
  let queued: PendingProbe[] = [];
  const active = new Set<() => void>();

  const pumpProbes = () => {
    while (active.size < maxConcurrentProbes && queued.length) {
      const task = queued.shift()!;
      const url = URL.createObjectURL(task.blob);
      const element = new Audio();
      let settled = false;
      const finish = (value: number | null) => {
        if (settled) return;
        settled = true;
        element.onloadedmetadata = null;
        element.ondurationchange = null;
        element.onerror = null;
        element.pause();
        element.removeAttribute("src");
        element.load();
        URL.revokeObjectURL(url);
        active.delete(cancel);
        if (value !== null && Number.isFinite(value) && value >= 0) measured.set(task.blob, value);
        task.resolve(value);
        pumpProbes();
      };
      const read = () => {
        const value = element.duration;
        if (Number.isFinite(value) && value >= 0) finish(value);
      };
      const cancel = () => finish(null);
      active.add(cancel);
      element.preload = "metadata";
      element.onloadedmetadata = read;
      element.ondurationchange = read;
      element.onerror = () => finish(null);
      element.src = url;
      element.load();
    }
  };

  const cancelProbes = () => {
    const pending = queued;
    queued = [];
    pending.forEach(task => task.resolve(null));
    [...active].forEach(cancel => cancel());
  };

  const probeDuration = (blob: Blob): Promise<number | null> => {
    const cached = measured.get(blob);
    if (cached !== undefined) return Promise.resolve(cached);
    return new Promise(resolve => {
      queued.push({ blob, resolve });
      pumpProbes();
    });
  };

  const stop = () => {
    generation++;
    cancelProbes();
    player.stop();
  };

  const play = (clips: ImportedAudioClip[], onError: () => void, callbacks: LogicalAudioCallbacks = {}): Promise<boolean> => {
    stop();
    const current = generation;
    callbacks.onDuration?.(null);
    if (!clips.length) {
      onError();
      return Promise.resolve(false);
    }

    const unique = new Map<Blob, Promise<number | null>>();
    for (const clip of clips) if (!unique.has(clip.blob)) unique.set(clip.blob, probeDuration(clip.blob));
    void Promise.all(clips.map(clip => unique.get(clip.blob)!)).then(values => {
      if (current !== generation) return;
      const total = values.every((value): value is number => value !== null && Number.isFinite(value) && value >= 0)
        ? values.reduce((sum, value) => sum + value, 0)
        : null;
      callbacks.onDuration?.(total);
    });

    let index = 0;
    let started = false;
    const fail = () => {
      if (current !== generation) return;
      generation++;
      cancelProbes();
      player.stop();
      callbacks.onDuration?.(null);
      onError();
    };
    const startClip = (): Promise<boolean> => {
      const clip = clips[index];
      if (!clip || current !== generation) return Promise.resolve(false);
      return player.play(clip.blob, fail, {
        onStarted: () => {
          if (current !== generation || started) return;
          started = true;
          callbacks.onStarted?.();
        },
        onEnded: () => {
          if (current !== generation) return;
          if (index + 1 < clips.length) {
            index++;
            void startClip();
            return;
          }
          generation++;
          cancelProbes();
          player.stop();
          callbacks.onDuration?.(null);
          callbacks.onEnded?.();
        },
      });
    };
    return startClip();
  };

  return { stop, play };
}

