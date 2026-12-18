import { useEffect, useRef, useState } from 'react';
import { createFileRoute } from '@tanstack/react-router';
import { Button } from '@/components/ui/button';
import { Back, FlowTitle } from '@/components/flow-ui';
import { pageHead } from '@/lib/page-head';
import { parseCandidatePreview, PREVIEW_MAX_BYTES, type CandidatePreview } from '@/lib/package/candidate-preview';
import { commitCandidatePreview, loadCandidatePreviewRaw } from '@/lib/package/candidate-preview-store';
export const Route = createFileRoute('/homologacao/candidatos')({ head: () => pageHead('Candidatos em revisão', 'Inspeção local dos candidatos e roteiros do novo empacotador.'), component: CandidateInspection });
const kinds: Record<string, string> = { route_presentation: 'Apresentação do trajeto', initial_orientation: 'Orientação inicial', initial_orientation_pending: 'Orientação inicial pendente', checkpoint_approach: 'Aproximação', checkpoint_reference: 'Referência de chegada', checkpoint_pending: 'Referência/confirmação pendentes', native_text: 'Texto do mapa', action_expression: 'Instrução', metric_movement: 'Orientação por distância', tactile_metric_movement: 'Deslocamento tátil por distância', distance_anchored_turn: 'Direção após o deslocamento', unresolved_action: 'Instrução pendente', warning: 'Aviso', confirmation_reminder: 'Lembrete do botão', farewell: 'Despedida' };
const stages: Record<string, string> = { before_route: 'Antes de iniciar', section_movement: 'Durante o trecho', await_checkpoint_confirmation: 'Ao pedir confirmação do trecho', after_final_checkpoint_confirmation: 'Após confirmar o último trecho', after_arrival_guidance: 'Após a orientação de chegada' };
export function CandidateInspection() {
    const [preview, setPreview] = useState<CandidatePreview | null>(null), [busy, setBusy] = useState(true), [error, setError] = useState(''), [pairId, setPairId] = useState(''), [routeId, setRouteId] = useState(''), [sectionId, setSectionId] = useState(''), [highlight, setHighlight] = useState<string[]>([]);
    const lock = useRef(true), alive = useRef(true);
    function activate(p: CandidatePreview) { setPreview(p); const pair = p["candidate"]["package"].pairs[0]; setPairId(pair?.id || ''); setRouteId(pair?.["routes"][0]?.id || ''); setSectionId(''); setHighlight([]); }
    useEffect(() => { alive.current = true; void (async () => { try {
        const raw = await loadCandidatePreviewRaw();
        if (raw) {
            const p = await parseCandidatePreview(raw);
            if (alive.current)
                activate(p);
        }
    }
    catch (e) {
        if (alive.current)
            setError(String(e instanceof Error ? e.message : e));
    }
    finally {
        lock.current = false;
        if (alive.current)
            setBusy(false);
    } })(); return () => { alive.current = false; }; }, []);
    async function importFile(file: File) { if (lock.current)
        return; lock.current = true; setBusy(true); setError(''); try {
        if (file.size > PREVIEW_MAX_BYTES)
            throw Error('Arquivo acima do limite de 32 MiB.');
        const p = await commitCandidatePreview(await file.text());
        if (alive.current)
            activate(p);
    }
    catch (e) {
        if (alive.current)
            setError(String(e instanceof Error ? e.message : e));
    }
    finally {
        lock.current = false;
        if (alive.current)
            setBusy(false);
    } }
    const pairs = preview ? preview.candidate["package"].pairs : [], pair = pairs.find((p: any) => p.id === pairId), routes = pair?.["routes"] || [], route = routes.find((r: any) => r.id === routeId);
    const planned = preview ? preview.action_plan["routes"].find((r: any) => r.route_id === routeId) : null, story = preview ? preview.narrative["routes"].find((r: any) => r.route_id === routeId) : null;
    const sections = planned?.sections || [];
    const name = (id: string) => preview ? preview.map_view["pois"].find((p: any) => p.id === id)?.name || id : id;
    function chooseRoute(id: string) { setRouteId(id); setSectionId(''); setHighlight([]); }
    return <div className="space-y-4 candidate-inspection"><Back /><FlowTitle>Candidatos em revisão</FlowTitle><p>Prévia de homologação. Estes roteiros têm pendências e não estão liberados para caminhada. A inspeção fica somente neste aparelho e preserva seus mapas e sessões.</p>
 <label className="block">Importar prévia do novo empacotador (JSON, até 32 MiB)<input aria-label="Importar candidato em revisão" className="block max-w-full" type="file" accept="application/json,.json" disabled={busy} onChange={e => { const file = e["target"].files?.[0]; e["target"].value = ''; if (file)
        void importFile(file); }}/></label>
 {busy && <p role="status">Conferindo os artefatos e suas fontes…</p>}{error && <p role="alert">{error.replace(/[.!?]$/,'')}. A inspeção anterior foi preservada.</p>}
 {preview && <><p>Mapa revisão {preview["candidate"]["package"].map["revision"]}; configuração revisão {preview["candidate"]["package"].configuration["revision"]}. {preview["source"]["review_key"] ? 'Com revisão manual fixada.' : 'Plano original.'}</p>
 <label className="block">Origem e destino<select aria-label="Origem e destino" className="block max-w-full" value={pairId} onChange={e => { setPairId(e["target"].value); chooseRoute(pairs.find((p: any) => p.id === e["target"].value)?.["routes"][0]?.id || ''); }}>{pairs.map((p: any) => <option key={p.id} value={p.id}>{name(p.request.origin_id)} → {name(p.request.destination_id)}</option>)}</select></label>
 <label className="block">Alternativa distribuída<select aria-label="Alternativa distribuída" className="block max-w-full" value={routeId} onChange={e => chooseRoute(e["target"].value)}>{routes.map((r: any, i: number) => <option key={r.id} value={r.id}>{i + 1}. {r.is_recommended ? 'Recomendação original' : 'Alternativa'} · {Math.round(r["distance_m"])} m</option>)}</select></label>
 {!route && <p>Nenhum trajeto distribuído neste par. Consulte o relatório.</p>}
 {route && <><p>Comprimento real: {Math.round(route["distance_m"])} m. Custo equivalente: {typeof route.score?.equivalent_m === 'number' ? Math.round(route.score.equivalent_m) + ' m equivalentes' : 'não informado'}. A recomendação original do empacotador foi preservada.</p>
 <details><summary>Condições e evidências do trajeto</summary><p>Presença, ausência verificada e informação não verificável são estados distintos.</p><pre className="overflow-auto max-h-80 text-sm">{JSON.stringify(route.features, null, 2)}</pre></details>
 <label className="block">Trecho<select aria-label="Trecho" className="block max-w-full" value={sectionId} onChange={e => { setSectionId(e["target"].value); setHighlight(sections.find((s: any) => s.section_id === e["target"].value)?.segment_ids || []); }}><option value="">Trajeto completo</option>{sections.map((s: any) => <option value={s.section_id} key={s.section_id}>Trecho {s.index} · {s.segment_ids.length} segmentos</option>)}</select></label>
 <PreviewGraph preview={preview} route={route} highlight={highlight}/><p>Cinza: demais segmentos. Azul: trajeto. Laranja: trecho ou ações selecionadas.</p>
 <h2>Roteiro para inspeção</h2>{story?.events.filter((e: any) => !sectionId || !e.section_id || e.section_id === sectionId).map((event: any) => <article className="border rounded-lg p-3 space-y-2" key={event.id} data-event-kind={event.kind}><h3>{event.index}. {kinds[event.kind] || event.kind}</h3><p className="text-sm">{stages[event["stage"]] || event["stage"]}</p><p>{event.text ?? 'Informação necessária ainda não resolvida.'}</p>{event.evidence?.departure_handoff && event.kind === 'native_text' && <p>Esta preparação já inclui o deslocamento inicial destacado. A próxima instrução começa no ponto comum de partida, sem repetir esse deslocamento.</p>}{event.action_ids.length > 0 && <Button variant="outline" onClick={() => { const actions = sections.flatMap((s: any) => s.actions).filter((a: any) => event.action_ids.includes(a.id)); setHighlight(actions.flatMap((a: any) => a.kind === 'turn' ? [a.incoming_segment_id, a.outgoing_segment_id] : a.segment_ids)); }}>Destacar ações no mapa</Button>}<details><summary>Fontes e pendências de revisão</summary><pre className="overflow-auto max-h-80 text-sm">{JSON.stringify(event.evidence, null, 2)}</pre></details></article>)}
 <details><summary>Pendências do roteiro</summary><pre className="overflow-auto max-h-80 text-sm">{JSON.stringify({ narrativa: story?.pending, origem: story?.source_pending }, null, 2)}</pre></details></>}
 <details><summary>Proveniência e relatório do candidato</summary><pre className="overflow-auto max-h-80 text-sm">{JSON.stringify({ source: preview["source"], report: preview["candidate"]["report"] }, null, 2)}</pre></details></>}
 </div>;
}
function PreviewGraph({ preview, route, highlight }: {
    preview: CandidatePreview;
    route: any;
    highlight: string[];
}) {
    const segments = preview.map_view["segments"].filter((s: any) => s.geometry?.type === 'LineString' && Array.isArray(s.geometry.coordinates) && s.geometry.coordinates.length >= 2 && s.geometry.coordinates.every((p: any) => Array.isArray(p) && p.length >= 2 && p.slice(0, 2).every(Number.isFinite)));
    if (!segments.length)
        return <p>Sem geometria desenhável nesta projeção.</p>;
    const points = segments.flatMap((s: any) => s.geometry.coordinates), xs = points.map((p: any) => p[0]), ys = points.map((p: any) => p[1]), minX = xs.reduce((a:number,b:number)=>Math.min(a,b),Infinity), minY = ys.reduce((a:number,b:number)=>Math.min(a,b),Infinity), scale = Math.min(750 / Math.max(xs.reduce((a:number,b:number)=>Math.max(a,b),-Infinity) - minX, 1e-7), 450 / Math.max(ys.reduce((a:number,b:number)=>Math.max(a,b),-Infinity) - minY, 1e-7));
    const chosen = new Set(route.segment_ids), focus = new Set(highlight);
    const drawWidth=(xs.reduce((a:number,b:number)=>Math.max(a,b),-Infinity)-minX)*scale,drawHeight=(ys.reduce((a:number,b:number)=>Math.max(a,b),-Infinity)-minY)*scale,left=(800-drawWidth)/2,bottom=(500+drawHeight)/2;
    return <svg viewBox="0 0 800 500" role="img" aria-label="Grafo do mapa com trajeto e trecho destacados" className="w-full border rounded-lg"><title>Trajeto e segmentos selecionados</title>{[...segments.filter((s: any) => !chosen.has(s.id)), ...segments.filter((s: any) => chosen.has(s.id))].map((s: any) => <polyline key={s.id} fill="none" stroke={focus.has(s.id) ? '#bf4a00' : chosen.has(s.id) ? '#174cb6' : '#999'} strokeWidth={focus.has(s.id) ? 6 : chosen.has(s.id) ? 4 : 1} points={s.geometry.coordinates.map((p: any) => `${left + (p[0] - minX) * scale},${bottom - (p[1] - minY) * scale}`).join(' ')}><title>{s.number ?? s.id}</title></polyline>)}</svg>;
}
