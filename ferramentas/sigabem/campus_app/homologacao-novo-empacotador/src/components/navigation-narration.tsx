import { useEffect, useRef, useState } from 'react';
import type { Manifest } from '@/lib/package/schema';
import { navigationText, rehearsalNavigationText, type NarrativePhase } from '@/lib/package/navigation-texts';
import { createLogicalAudioPlayer, type ImportedAudioClip } from '@/lib/imported-audio';
import { resolveAudioReference } from '@/lib/package/audio-playlists';
import { Button } from '@/components/ui/button';

// One manual logical player across all alternative cards. Navigation delegates to its existing owner.
let player: ReturnType<typeof createLogicalAudioPlayer> | undefined;
let owner: symbol | undefined;
export function NavigationNarration({ m, routeId, phases, audio = {}, recorded = false, rehearsal = false, fallback, fallbackAudioId, onPlay }: {
  m: Manifest;
  routeId: string;
  phases: NarrativePhase[];
  audio?: Record<string, Blob> | undefined;
  recorded?: boolean;
  rehearsal?: boolean;
  fallback?: string | undefined;
  fallbackAudioId?: string | null | undefined;
  onPlay?: (id: string, clips: ImportedAudioClip[]) => void;
}) {
  const token = useRef(Symbol());
  const [error, setError] = useState('');
  const selected = phases.flatMap<{ id: string; text: string; audio_id?: string | null | undefined; inReview?: boolean }>(phase => {
    const approved = navigationText(m, routeId, phase);
    const draft = !approved && rehearsal ? rehearsalNavigationText(m, routeId, phase) : undefined;
    return approved ? [approved] : draft ? [{ id: draft.id, text: draft.text, audio_id: draft.audio_id, inReview: true }] : phase === phases[0] && fallback ? [{ id: 'legacy-overview', text: fallback, audio_id: fallbackAudioId }] : [];
  });
  // Producer preparations can already contain the overview verbatim.
  const entries = selected.filter((entry,index) => !(index===0&&entry.id==='legacy-overview'&&selected.slice(1).some(other=>other.text.startsWith(entry.text))));
  const key = JSON.stringify([m.package_id, m.package_version, routeId, entries.map(entry => entry.id)]);
  useEffect(() => () => {
    if (owner === token.current) { player?.stop(); owner = undefined; }
  }, [key, recorded]);
  const resolved = (reference: string | null | undefined) => resolveAudioReference(m, reference, audio);
  return <div className="space-y-3">{entries.map(entry => {
    const logical = recorded ? resolved(entry.audio_id) : undefined;
    return <section key={entry.id} className="space-y-2">{entry.inReview&&<p className="text-sm font-semibold">Texto para revisão no teste da interface.</p>}<p className="whitespace-pre-line">{entry.text}</p>{recorded && entry.audio_id && logical && <Button variant="outline" onClick={() => {
      setError('');
      if (onPlay) { onPlay(logical.id, logical.clips); return; }
      player ??= createLogicalAudioPlayer();
      owner = token.current;
      void player.play(logical.clips, () => {
        if (owner === token.current) setError('Não foi possível reproduzir. Tente novamente.');
      });
    }}>Ouvir descrição<span className="sr-only">: {entry.text}</span></Button>}</section>;
  })}{recorded && !onPlay && entries.some(entry => resolved(entry.audio_id)) && <Button variant="outline" onClick={() => {
    if (owner === token.current) player?.stop();
  }}>Parar descrição</Button>}{error && <p role="alert">{error}</p>}</div>;
}

