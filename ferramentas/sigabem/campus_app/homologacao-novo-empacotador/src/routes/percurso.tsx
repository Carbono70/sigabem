import { createFileRoute, Link, useNavigate } from "@tanstack/react-router";
import { useEffect, useRef, useState } from "react";
import { ArrowRight, Check, RotateCcw, Pause, Volume2, LogOut, NotebookPen } from "lucide-react";
import { captureReviewContext, reviewSchemeEntry } from "@/lib/review/model";
import { reviewStore } from "@/lib/review/store";
import { recordedAudioAllowed } from "@/lib/prefs";
import { Button } from "@/components/ui/button";
import { FlowTitle } from "@/components/flow-ui";
import { useApp } from "@/lib/app-state";
import { arrive, completeInterfaceTest, confirmNext, confirmSectionEnd, finalizeSession, farewellText, poiName, nextConfirmableIndex, consultNext, consultPrev, getRouteSteps, getRouteGroups, pause, resume, setReadingMode } from "@/lib/navigation";
import { currentStage } from "@/lib/prototype";
import { useNavigationAudio } from "@/hooks/use-navigation-audio";
import { LocalityJourney } from "@/components/locality-journey";
import { pageHead } from "@/lib/page-head";
import { NavigationNarration } from "@/components/navigation-narration";
import { GuidanceTransitionNotice } from "@/components/guidance-transition";
import { transitionWindow } from "@/lib/package/guidance-transitions";
import { confirmGuidanceTransition } from "@/lib/navigation";
import { arrivalAfterConfirmation } from "@/lib/package/navigation-phase-timing";
import { navigationText, rehearsalNavigationText } from "@/lib/package/navigation-texts";
import { navigationInstructionLabel, routeSectionCountLabel, routeTitleLabel } from "@/lib/route-presentation";
import { journeyEndpointLabel } from "@/lib/package/localities";
import { canPauseRecording } from "@/lib/imported-audio";
import { useHostBadgeClearance } from "@/hooks/use-host-badge-clearance";
import { resolveAudioReference } from "@/lib/package/audio-playlists";
import { evaluateRouteChoices } from "@/lib/route-preferences";
import type { ImportedAudioClip } from "@/lib/imported-audio";

export const Route = createFileRoute("/percurso")({ head: () => pageHead("Percurso", "Instruções importadas e chegada confirmada por você."), component: Navigation });

function Navigation() {
  const { ready, pkg, packageError, session, setSession, prefs, endJourney, reviewEnabled, reviewAccess, repositoryUserId, setReviewCapture } = useApp();
  const navigate = useNavigate();
  const captureOwner = useRef({ userId: repositoryUserId, access: reviewAccess });
  captureOwner.current = { userId: repositoryUserId, access: reviewAccess };
  const [msg, setMsg] = useState("");
  const title = useRef<HTMLHeadingElement>(null);
  const navigationScreen = useRef<HTMLDivElement>(null);
  useHostBadgeClearance(navigationScreen, ready && !!session);
  const sr = !recordedAudioAllowed(prefs);
  const audioManifest = pkg?.manifest;
  const audioRoute = session && audioManifest && resume(session, audioManifest).ok ? audioManifest.routes.find(r => r.id === session.routeId) : undefined;
  const audioSteps = audioManifest && audioRoute ? getRouteSteps(audioManifest, audioRoute) : [];
  const audioGroups = audioManifest && audioRoute ? getRouteGroups(audioManifest, audioRoute) : [];
  const audioMode = session?.mode === "trecho" && !audioGroups.length ? "detalhado" : session?.mode;
  const audioGroup = audioGroups.find(g => g.indices.includes(session?.consultIndex ?? -1));
  const rawAudioListed = audioMode === "completo" ? audioSteps : audioMode === "trecho" && audioGroup ? audioGroup.indices.flatMap(i => audioSteps[i] ? [audioSteps[i]] : []) : audioSteps.filter((_, i) => i === session?.consultIndex);
  const audioIndices = rawAudioListed.map(step => audioRoute?.instruction_ids.indexOf(step.id) ?? -1);
  const audioReview = !!session && Math.min(...audioIndices) < currentStage(session, audioSteps, audioGroups);
  const audioWindow = audioManifest && audioRoute && !audioReview ? transitionWindow(audioManifest, audioRoute.id, audioIndices, session?.confirmedTransitionIds) : { indices: audioIndices, event: undefined, hasEvents: false };
  const audioListed = rawAudioListed.filter(step => audioWindow.indices.includes(audioRoute?.instruction_ids.indexOf(step.id) ?? -1));
  const resolveAudio = (reference: string | null | undefined) => audioManifest && pkg ? resolveAudioReference(audioManifest, reference, pkg.audio) : undefined;
  const sectionSequence = audioMode === "trecho" && !audioWindow.hasEvents ? resolveAudio(audioGroup?.audio_id) : undefined;
  const recordings = sectionSequence && audioGroup?.audio_id ? [{ id: audioGroup.audio_id, clips: sectionSequence.clips }] : audioListed.flatMap(step => {
    const logical = resolveAudio(step.audio_id);
    return logical ? [{ id: step.id, clips: logical.clips }] : [];
  });
  const contentKey = JSON.stringify([session?.packageId, session?.packageVersion, session?.routeId, audioMode, audioMode === "trecho" ? audioGroup?.id : session?.consultIndex, session?.paused, session?.arrived, session?.confirmedTransitionIds]);
  const { stop, play: playRecording, playing, duration, heard, message: audioMessage } = useNavigationAudio({ contentKey, enabled: !sr, automatic: Boolean(ready && audioRoute && session && !session.paused && !session.arrived && audioMode !== "completo"), recordings });

  useEffect(() => { title.current?.focus(); }, [session?.consultIndex, session?.mode, session?.paused, session?.arrived, session?.finalized]);
  if (!ready) return <p role="status">Carregando…</p>;
  if (!session) return <div className="space-y-4"><FlowTitle>Nenhum trajeto em andamento</FlowTitle><Button asChild><Link to="/">Ir para Início</Link></Button></div>;
  const m = pkg?.manifest;
  const pinned = m && m.package_id === session.packageId && m.package_version === session.packageVersion;
  const r = pinned ? m.routes.find(x => x.id === session.routeId) : undefined;
  const exit = async () => { stop(); if (await endJourney()) { setSession(null); void navigate({ to: "/" }); } };
  if (!m || !r) return <div className="space-y-4"><FlowTitle>Trajeto indisponível</FlowTitle>{packageError && <p role="alert" className="text-destructive">{packageError}</p>}<p>O mapa ativo não é a versão usada neste trajeto. Seu progresso guardado foi mantido.</p><Button asChild variant="outline"><Link to="/mapa">Ir para Mapas</Link></Button><Button onClick={() => void exit()}>Encerrar trajeto</Button></div>;
  const permission = resume(session, m);
  if (!permission.ok) return <div className="space-y-4"><FlowTitle>Trajeto indisponível</FlowTitle><p>{permission.reason}</p><p>Seu progresso guardado foi mantido.</p><Button asChild><Link to="/pontos" search={{ origin: "", destination: "" }}>Escolher origem e destino</Link></Button><Button onClick={() => void exit()}>Encerrar trajeto</Button></div>;

  const steps = getRouteSteps(m, r);
  const groups = getRouteGroups(m, r);
  const mode = session.mode === "trecho" && !groups.length ? "detalhado" : session.mode;
  const s = { ...session, mode };
  const stage = currentStage(s, steps, groups);
  const gi = groups.findIndex(g => g.indices.includes(s.consultIndex));
  const group = groups[gi];
  const currentGroup = groups.find(g => g.indices.includes(stage));
  const review = mode === "trecho" ? group !== currentGroup : mode !== "completo" && s.consultIndex < stage;
  const next = nextConfirmableIndex(s, steps, groups);
  const final = next >= 0 && (mode === "trecho" ? groups.find(g => g.indices.includes(next)) === groups.at(-1) : !steps.slice(next + 1).some(i => i.confirmable));
  const atCurrent = mode === "trecho" ? group === currentGroup : s.consultIndex === stage;
  const physicalCanConfirm = mode === "trecho" ? atCurrent && next >= 0 : s.consultIndex === next;
  const indices = mode === "trecho" && group ? group.indices : [s.consultIndex];
  const window = review ? { indices, event: undefined, hasEvents: false } : transitionWindow(m, r.id, indices, s.confirmedTransitionIds);
  const event = window.event;
  const transitionInstruction = event ? m.instructions.find(instruction => instruction.id === event.instruction_id) : undefined;
  const transitionRecording = resolveAudio(transitionInstruction?.audio_id);
  const canConfirm = physicalCanConfirm && !event;
  const rawSectionText = mode === "trecho" && !window.hasEvents && group?.text?.trim() ? group.text : undefined;
  const sectionText = rawSectionText ? navigationInstructionLabel(rawSectionText) : undefined;
  const cur = steps[s.consultIndex];
  const rawListed = mode === "completo" ? steps : mode === "trecho" && group ? group.indices.flatMap(i => steps[i] ? [steps[i]] : []) : cur ? [cur] : [];
  const listed = rawListed.filter(step => window.indices.includes(r.instruction_ids.indexOf(step.id)));
  const isTest = s.purpose === "interface_test";
  const sectionRecording = mode === "trecho" && !window.hasEvents ? resolveAudio(group?.audio_id) : undefined;
  const farewellEntry = navigationText(m, r.id, "farewell") ?? (isTest ? rehearsalNavigationText(m, r.id, "farewell") : undefined);
  const farewellId = farewellEntry?.audio_id || r.farewell_audio_id;
  const farewellRecording = resolveAudio(farewellId);
  const overviewEntry = navigationText(m, r.id, "journey_overview");
  const overviewText = overviewEntry?.text || r.overview.trim() || "Descrição geral não informada.";
  const boundOverview = resolveAudio(overviewEntry?.audio_id);
  const fallbackOverview = boundOverview ? undefined : resolveAudio(r.overview_audio_id);
  const overviewRecording = boundOverview ?? fallbackOverview;
  const overviewAudioId = overviewRecording?.id;
  const originLabel = journeyEndpointLabel(m, r.origin, false, s);
  const destinationLabel = journeyEndpointLabel(m, r.destination, true, s);
  const sectionCount = routeSectionCountLabel(r.section_ids.length, groups.length);
  const currentPreferenceCompatible = evaluateRouteChoices(m, [r], prefs.routePreferences).compatible.length > 0;
  const play = (clips: ImportedAudioClip[], id = "farewell") => { setMsg(""); playRecording(id, clips); };
  const update = (n: typeof session) => {
    if (JSON.stringify(n?.confirmedTransitionIds) !== JSON.stringify(session.confirmedTransitionIds) || n?.consultIndex !== session.consultIndex || n?.mode !== session.mode || n?.paused !== session.paused || n?.arrived !== session.arrived || n?.finalized !== session.finalized) stop();
    setMsg("");
    setSession(n);
  };
  const confirm = () => {
    if (!canConfirm || review) return;
    const n = mode === "trecho" ? confirmSectionEnd(s, steps, groups) : confirmNext(s, steps, groups);
    if (n.confirmedIndex === s.confirmedIndex) return;
    if (final) update(finalizeSession(isTest ? completeInterfaceTest(n, steps, groups) : arrive(n)));
    else update(mode === "trecho" ? n : { ...n, consultIndex: Math.min(n.confirmedIndex + 1, steps.length - 1) });
  };
  const overviewTextDetails = <details className="support-details"><summary>Ler descrição geral do trajeto</summary><p>{overviewText}</p></details>;
  const active = !s.arrived && !s.paused;
  const arrivalLabel = next < 0 || final ? "Cheguei ao destino" : mode === "trecho" ? "Cheguei ao final deste trecho" : "Cheguei. Próximo segmento";
  const arrivalAction = active && !review && !event && (next < 0 || canConfirm) ? <div className="arrival-action">
    <Button aria-label={arrivalLabel} onClick={next < 0 ? () => update(finalizeSession(isTest ? completeInterfaceTest(s, steps, groups) : arrive(s))) : confirm}><Check aria-hidden /><span className="arrival-label-full">{arrivalLabel}</span><span className="arrival-label-compact" aria-hidden="true">Cheguei</span></Button>
  </div> : null;
  const pauseAudioControl = !sr && playing && canPauseRecording(duration) ? <Button variant="outline" className="w-full" onClick={stop}><Pause aria-hidden />Pausar áudio</Button> : null;
  const audioFeedback = (msg || audioMessage) && <p role="alert" className="text-destructive">{msg || audioMessage}</p>;

  return <div ref={navigationScreen} className={active ? `navigation-screen navigation-screen-active${arrivalAction ? " navigation-screen-with-arrival" : ""}` : "navigation-screen space-y-5"}>
    {!s.arrived && !currentPreferenceCompatible && <p role="note" className="support-band">Suas preferências atuais não atendem a este trajeto já iniciado. A sessão foi preservada; as novas escolhas serão aplicadas somente a futuros trajetos.</p>}
      {s.arrived ? <>
      <h1 ref={title} tabIndex={-1} className="text-2xl font-bold">{s.finalized ? "Siga Bem" : "Você confirmou a chegada"}</h1>
      <p>{isTest ? `Teste concluído: ${poiName(m,r.destination)}.` : `Você chegou ao destino: ${poiName(m,r.destination)}.`}</p>
      <NavigationNarration m={m} routeId={r.id} phases={arrivalAfterConfirmation(m)?["arrival_guidance","destination_entry"]:["destination_entry"]} rehearsal={isTest} audio={pkg?.audio} recorded={!sr} onPlay={(id, clips) => playRecording(id, clips)} />
      {isTest && <p className="text-sm">Teste da interface concluído. Isso não confirma a segurança do percurso.</p>}
      {s.finalized ? <>
        <p>{farewellEntry?.text || farewellText(r)}</p>
        {!sr && farewellRecording && <Button variant="outline" className="w-full" onClick={() => play(farewellRecording.clips)}><Volume2 aria-hidden />{heard.has("farewell") ? "Ouvir novamente" : "Ouvir despedida"}</Button>}
      </> : <Button className="w-full" onClick={() => { update(finalizeSession(s)); if (!sr && farewellRecording) play(farewellRecording.clips); }}><Check aria-hidden />Finalizar trajeto</Button>}
      <Button variant="outline" className="w-full" onClick={() => { stop(); setSession(null); void navigate({ to: "/" }); }}><LogOut aria-hidden />Sair do trajeto</Button>
    </> : s.paused ? <>
      <h1 ref={title} tabIndex={-1} className="text-2xl font-bold">Percurso pausado</h1>
      <p>Seu progresso foi mantido.</p>
      <Button className="w-full" onClick={() => { const result = resume(s, m); if (result.ok) update(result.session); else setMsg(result.reason); }}><ArrowRight aria-hidden />Retomar trajeto</Button>
      <Button variant="outline" className="w-full" onClick={() => void exit()}><LogOut aria-hidden />Encerrar trajeto</Button>
    </> : <>
      <div className="navigation-scroll">
        <h1 className="journey-compact">{originLabel} → {destinationLabel}</h1>
        <section className="instruction-band navigation-instruction" aria-labelledby="current-instruction">
        <h2 id="current-instruction" ref={title} tabIndex={-1} className="navigation-stage text-xl font-bold">{mode === "completo" ? "Roteiro completo" : mode === "trecho" ? `Trecho ${gi + 1} de ${groups.length}` : `Segmento ${s.consultIndex + 1} de ${steps.length}`}</h2>
        {!review && event && <GuidanceTransitionNotice event={event} onConfirm={() => update(confirmGuidanceTransition(s, event.id, steps, groups))} {...(!sr && transitionRecording ? { onListen: () => play(transitionRecording.clips, event.instruction_id) } : {})} />}
        {sectionText ? <p className="text-lg">{sectionText}</p> : <div className="space-y-3">{listed.map(step => {
          const text = navigationInstructionLabel(step.text);
          return <div key={step.id}>{text && <p className="text-lg">{text}</p>}{step.landmark && <p className="text-sm text-muted-foreground">{step.landmark}</p>}</div>;
        })}</div>}
        {group && <h3 className="text-lg font-bold">{mode === "detalhado" ? `Trecho ${gi + 1} de ${groups.length}: ` : ""}{group.title}</h3>}
        {isTest && <p className="text-sm text-muted-foreground">Teste da interface. Simule as chegadas sem percorrer o caminho.</p>}
        {review && <p className="font-semibold text-primary">Revendo conteúdo anterior. Sua posição não mudou.</p>}
        <div className="navigation-audio space-y-3">
          {!sr && (sectionRecording && group?.audio_id ? <Button variant="outline" className="w-full" onClick={() => play(sectionRecording.clips, group.audio_id)}><Volume2 aria-hidden />{heard.has(group.audio_id) ? "Ouvir novamente" : "Ouvir instrução"}</Button> : listed.map(step => { const logical = resolveAudio(step.audio_id); return logical ? <Button key={step.id} variant="outline" className="w-full" onClick={() => play(logical.clips, step.id)}><Volume2 aria-hidden />{heard.has(step.id) ? "Ouvir novamente" : "Ouvir instrução"}{listed.length > 1 && <span className="sr-only">: {navigationInstructionLabel(step.text)}</span>}</Button> : null; }))}
        </div>
      </section>
      {final && !review && !arrivalAfterConfirmation(m) && <NavigationNarration m={m} routeId={r.id} phases={["arrival_guidance"]} audio={pkg?.audio} recorded={!sr} onPlay={(id, clips) => playRecording(id, clips)} />}
      <p className="text-sm text-muted-foreground">{s.confirmedIndex < 0 ? `Origem informada: ${poiName(m, r.origin)}.` : mode === "trecho" ? `Fim do trecho ${groups.findIndex(g => g.indices.includes(s.confirmedIndex)) + 1} confirmado.` : `Segmento ${s.confirmedIndex + 1} confirmado.`}</p>
      {event && !review ? <p>Confirme a transição indicada antes de avançar neste trecho.</p> : review ? <Button className="w-full" onClick={() => update({ ...s, consultIndex: stage })}><ArrowRight aria-hidden />Voltar ao trecho atual</Button> : next >= 0 && !canConfirm ? <Button className="w-full" onClick={() => update(consultNext(s, steps.length, groups))}>Continuar instruções<ArrowRight aria-hidden /></Button> : null}
      {mode !== "completo" && <Button variant="outline" className="w-full" disabled={s.consultIndex === 0} onClick={() => update(consultPrev(s, steps.length, groups))}><RotateCcw aria-hidden />{mode === "trecho" ? "Rever trecho anterior" : "Rever segmento anterior"}</Button>}
      {reviewEnabled && reviewAccess === "write" && mode !== "completo" && <Button variant="outline" className="w-full" onClick={async () => {
        const owner = repositoryUserId;
        const entry = pkg ? reviewSchemeEntry(pkg.review, r.id) : null;
        const stored = entry ? pkg?.review?.schemes[entry.path] : undefined;
        const ctx = captureReviewContext(m, r, s, new Set(Object.keys(pkg?.audio ?? {})), new Date(), { sourceSha256: pkg?.sourceSha256 ?? pkg?.distribution?.sha256 ?? null, sessionId: session.id ?? null, scheme: entry && stored ? { scheme_id: entry.scheme_id, scheme_version: entry.scheme_version, scheme_sha256: entry.sha256.toLowerCase(), path: entry.path } : null });
        if (!ctx) { setMsg("Não foi possível identificar o trecho atual para anotar."); return; }
        stop();
        if (entry && stored) {
          try { await reviewStore().putScheme({ sha256: entry.sha256.toLowerCase(), scheme_id: entry.scheme_id, scheme_version: entry.scheme_version, route_id: entry.route_id, package_id: m.package_id, package_version: m.package_version, bytes: stored.bytes }); }
          catch { setMsg("Não foi possível guardar o esquema neste aparelho. Tente novamente."); return; }
        }
        if (!owner || captureOwner.current.userId !== owner || captureOwner.current.access !== "write") return;
        setReviewCapture(ctx);
        void navigate({ to: "/anotacoes/editar", search: {} });
      }}><NotebookPen aria-hidden />Anotar este trecho</Button>}
      {reviewEnabled && reviewAccess === "write" && mode === "completo" && <p className="text-sm text-muted-foreground">Para anotar, mude para instruções por segmentos ou por trechos.</p>}
      {m.locality_navigation && <details className="support-details"><summary>Dados de origem, destino e acessos</summary><LocalityJourney m={m} origin={r.origin} destination={r.destination} places={s} /></details>}
      <section className="support-band space-y-3" aria-labelledby="overall-description">
        <h2 id="overall-description" className="font-bold">Descrição geral do trajeto</h2>
        <p id="overall-section-count">{sectionCount}</p>
        {sr ? overviewTextDetails : overviewRecording && overviewAudioId ? <Button variant="outline" className="w-full" aria-describedby="overall-section-count" onClick={() => play(overviewRecording.clips, overviewAudioId)}><Volume2 aria-hidden />Ouvir descrição do trajeto novamente</Button> : <><p role="note">A descrição geral não tem gravação disponível neste mapa.</p>{overviewTextDetails}</>}
      </section>
      {mode !== "completo" ? <>
        <Button variant="outline" className="w-full" disabled={mode === "detalhado" && !groups.length} onClick={() => update(setReadingMode(s, mode === "trecho" ? "detalhado" : "trecho", groups))}>{mode === "trecho" ? "Mudar para instruções por segmentos" : "Mudar para instruções por trechos"}</Button>
        {mode === "detalhado" && !groups.length && <p className="text-sm">A divisão em trechos não está íntegra neste mapa; as instruções por segmentos foram mantidas.</p>}
      </> : <Button variant="outline" className="w-full" onClick={() => update(setReadingMode(s, "detalhado", groups))}>Mudar para instruções por segmentos</Button>}
      <Button variant="outline" className="w-full" onClick={() => update(pause(s))}><Pause aria-hidden />Pausar percurso</Button>
      <Button variant="ghost" className="w-full" onClick={() => void exit()}><LogOut aria-hidden />Encerrar trajeto</Button>
        {pauseAudioControl}
        {audioFeedback}
      </div>
      {arrivalAction}
    </>}
    {!active && pauseAudioControl}
    {!active && audioFeedback}
  </div>;
}

