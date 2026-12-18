import { previewHandoffs, validateHandoffEvents } from './candidate-handoff';
/** Local homologation inspection only. Never produces a StoredPackage or session. */
type Obj = Record<string, any>;
export interface CandidatePreview {
    candidate: Obj;
    action_plan: Obj;
    narrative: Obj;
    map_view: Obj;
    source: Obj;
    raw: string;
}
export const PREVIEW_MAX_BYTES = 32 * 1024 * 1024;
const fail = (message: string): never => { throw new Error('Candidato em revisão: ' + message); };
const obj = (v: any): v is Obj => v !== null && typeof v === 'object' && !Array.isArray(v);
const arr = (v: any): any[] => Array.isArray(v) ? v : fail('lista ausente ou inválida');
const id = (v: any): string => typeof v === 'string' && v.trim() ? v : fail('identificador inválido');
const finite = (v: any): number => typeof v === 'number' && Number.isFinite(v) && v >= 0 ? v : fail('distância inválida');
const hash = (v: any) => typeof v === 'string' && /^[a-f0-9]{64}$/.test(v);
const ordered = (v: any): any => Array.isArray(v) ? v.map(ordered) : obj(v) ? Object.fromEntries(Object.keys(v).sort().map(k => [k, ordered(v[k])])) : v;
const equal = (a: any, b: any) => JSON.stringify(ordered(a)) === JSON.stringify(ordered(b));
export async function previewSha(text: string) { return Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256', new TextEncoder().encode(text)))).map(v => v.toString(16).padStart(2, '0')).join(''); }
function draft(v: Obj) { if (!obj(v) || v["operational"] !== false || v["audio_synthesized"] !== false || v["publication_performed"] !== false || !obj(v["approval"]) || ['editorial', 'listening', 'field'].some(k => v["approval"][k] !== 'not_evaluated') || Object.values(v["approval"]).some(x => x !== 'not_evaluated'))
    fail('rascunho indevidamente aprovado ou operacional'); }
function unique(values: any[], label: string) { const ids = values.map(v => id(v.id ?? v.route_id)); if (new Set(ids).size !== ids.length)
    fail(label + ' duplicado'); }
function safeNumbers(value: any, depth = 0) { if (depth > 100)
    fail('estrutura excessivamente profunda'); if (typeof value === 'number' && !Number.isFinite(value))
    fail('número não finito'); if (value && typeof value === 'object')
    for (const v of Object.values(value))
        safeNumbers(v, depth + 1); }
export async function parseCandidatePreview(raw: string): Promise<CandidatePreview> {
    if (new TextEncoder().encode(raw).byteLength > PREVIEW_MAX_BYTES)
        fail('arquivo acima de 32 MiB');
    let outer: Obj = {};
    try {
        outer = JSON.parse(raw);
    }
    catch {
        fail('JSON inválido');
    }
    if (!obj(outer) || outer["format"] !== 'sigabem.homologation-preview/1' || outer["schema_version"] !== 1 || outer["target"] !== 'homologation' || outer["operational"] !== false || outer["audio_synthesized"] !== false || outer["publication_performed"] !== false)
        fail('formato/destino não suportado');
    if (!obj(outer["source"]) || typeof outer["source"]["candidate_key"] !== 'string' || typeof outer["source"]["action_plan_key"] !== 'string' || typeof outer["source"]["narrative_key"] !== 'string' || (outer["source"]["review_key"] !== null && typeof outer["source"]["review_key"] !== 'string'))
        fail('proveniência ausente');
    const artifacts = arr(outer["artifacts"]);
    if (artifacts.length !== 4)
        fail('são necessários quatro artefatos');
    const values: Obj = Object.create(null), hashes: Obj = Object.create(null);
    for (const artifact of artifacts) {
        if (!obj(artifact) || !['candidate', 'action_plan', 'narrative', 'map_view'].includes(artifact["role"]) || artifact["role"] in values || !hash(artifact["sha256"]) || typeof artifact["json"] !== 'string')
            fail('artefato inválido ou repetido');
        if (await previewSha(artifact["json"]) !== artifact["sha256"])
            fail('hash do artefato não confere');
        try {
            values[artifact["role"]] = JSON.parse(artifact["json"]);
        }
        catch {
            fail('JSON do artefato inválido');
        }
        hashes[artifact["role"]] = artifact["sha256"];
        safeNumbers(values[artifact["role"]]);
    }
    const { candidate, action_plan: plan, narrative, map_view: map } = values;
    const pack = candidate?.["package"];
    if (!obj(pack) || pack["format"] !== 'sigabem.route-choice/1' || pack["schema_version"] !== 1 || pack["target"] !== 'homologation' || pack["stage"] !== 'candidate' || pack["support_profile"] !== 'visual' || pack["purpose"] !== 'walking_guidance' || !obj(pack["approval"]) || ['editorial', 'listening', 'field'].some(k => pack["approval"][k] !== 'not_evaluated') || Object.values(pack["approval"]).some(x => x !== 'not_evaluated'))
        fail('candidato incompatível ou aprovado');
    if (!obj(pack.map) || !obj(pack.configuration) || !hash(pack.map["sha256"]) || !hash(pack.map.source_snapshot_sha256) || !hash(pack.configuration["sha256"]))
        fail('proveniência do mapa/configuração inválida');
    draft(plan);
    draft(narrative);
    if (plan["format"] !== 'sigabem.oriented-actions/1' || narrative["format"] !== 'sigabem.narrative-draft/1' || plan.candidate_sha256 !== hashes["candidate"] || narrative.candidate_sha256 !== hashes["candidate"] || narrative.action_plan_sha256 !== hashes["action_plan"] || plan.configuration_sha256 !== pack.configuration["sha256"] || narrative.configuration_sha256 !== pack.configuration["sha256"] || !equal(plan.map, pack.map) || !equal(narrative.map, pack.map))
        fail('artefatos pertencem a fontes diferentes');
    if (!obj(map) || map["view_only"] !== true || map["project_id"] !== pack.map.id || map["revision"] !== pack.map["revision"] || !obj(map["nodes"]))
        fail('projeção do mapa incompatível');
    const edges = arr(map["segments"]);
    unique(edges, 'segmento');
    const edgeMap = new Map(edges.map(e => [e.id, e]));
    const pairs = arr(pack.pairs);
    unique(pairs, 'par');
    const expected = new Map<string, Obj>(), expectedPairs = new Map<string, string>();
    for (const pair of pairs) {
        const routes = arr(pair["routes"]);
        if (routes.length > 4 || routes.length > (pack.configuration.distribution?.max_routes_per_pair ?? 4))
            fail('excesso de alternativas');
        if (routes.length && (pair.recommended_route_id !== routes[0].id || routes[0].is_recommended !== true || routes.filter(r => r.is_recommended === true).length !== 1))
            fail('recomendação original inválida');
        if (!obj(pair.request))
            fail('extremos ausentes');
        for (const route of routes) {
            const rid = id(route.id);
            if (expected.has(rid))
                fail('trajeto duplicado');
            expected.set(rid, route);
            expectedPairs.set(rid, pair.id);
            if (route.origin_id !== pair.request.origin_id || route.destination_id !== pair.request.destination_id)
                fail('extremos de outro par');
            finite(route["distance_m"]);
            const steps = arr(route["oriented_segments"]);
            if (!steps.length || !equal(steps.map(s => s.segment_id), route.segment_ids))
                fail('trajeto orientado inválido');
            let node = pair.request.origin_node;
            for (const step of steps) {
                const edge = edgeMap.get(step.segment_id);
                if (!edge || !['forward', 'reverse'].includes(step.direction))
                    fail('segmento ausente ou sentido inválido');
                const a = step.direction === 'forward' ? edge.nodeA : edge.nodeB, b = step.direction === 'forward' ? edge.nodeB : edge.nodeA;
                if (a !== node || !Object.hasOwn(map["nodes"], a) || !Object.hasOwn(map["nodes"], b))
                    fail('trajeto sem conexão nativa');
                node = b;
            }
            if (node !== pair.request.destination_node)
                fail('trajeto não termina no destino');
        }
    }
    if (!['narrative/1','narrative/2','narrative/3','narrative/4'].includes(narrative.method_version)) fail('método narrativo não suportado');
    const plans = arr(plan["routes"]), narratives = arr(narrative["routes"]);
    unique(plans, 'plano de trajeto');
    unique(narratives, 'narrativa de trajeto');
    if (plans.length !== expected.size || narratives.length !== expected.size)
        fail('cobertura de trajetos incompleta');
    const handoffs = await previewHandoffs(narrative, plans, previewSha);
    for (const route of plans) {
        const handoff = handoffs.get(route.route_id);
        const original = expected.get(route.route_id) ?? fail("plano órfão");
        if (!original || route.pair_id !== expectedPairs.get(route.route_id) || route["operational"] !== false)
            fail('plano órfão/operacional');
        if (route.initial_orientation && (route.initial_orientation.status !== 'draft_requires_review' || route.initial_orientation.physical_approval_granted !== false))
            fail('orientação inicial indevidamente aprovada');
        const sections = arr(route.sections);
        const sectionIds = sections.map(s => id(s.section_id));
        if (new Set(sectionIds).size !== sectionIds.length)
            fail('trecho repetido');
        const steps: any[] = [], actions = new Map<string, string>();
        let length = 0;
        for (const section of sections) {
            if (section["operational"] !== false || section.checkpoint?.status !== 'requires_review')
                fail('trecho homologado indevidamente');
            const sectionSteps: any[] = [];
            for (const action of arr(section.actions)) {
                const aid = id(action.id);
                if (actions.has(aid))
                    fail('ação duplicada');
                actions.set(aid, section.section_id);
                if (action.kind === 'traverse') {
                    const oriented = arr(action["oriented_segments"]);
                    if (!equal(action.segment_ids, oriented.map(s => s.segment_id)))
                        fail('deslocamento inválido');
                    sectionSteps.push(...oriented);
                    steps.push(...oriented);
                    length += finite(action.length_m);
                }
                else if (action.kind !== 'turn')
                    fail('tipo de ação inválido');
            }
            if (!equal(section.segment_ids, sectionSteps.map(s => s.segment_id)))
                fail('trecho perdeu segmentos');
        }
        if (!equal(steps, original["oriented_segments"]) || Math.abs(length - original["distance_m"]) > 1e-7)
            fail('plano perdeu segmentos ou distância');
        const story = narratives.find(r => r.route_id === route.route_id);
        if (!story || story.pair_id !== route.pair_id || story["operational"] !== false)
            fail('narrativa órfã/operacional');
        const covered = new Set<string>();
        const events = arr(story.events);
        unique(events, 'evento');
        const summaries = events.filter(e => e.kind === 'route_presentation');
        const presentation = candidate["package"].configuration.effective.configuration.presentation;
        if (['narrative/2','narrative/3','narrative/4'].includes(narrative["method_version"]) && presentation !== undefined) {
            if (!obj(presentation) || typeof presentation["include_section_count"] !== 'boolean' ||
                typeof presentation["distance_rounding_m"] !== 'number' || !Number.isFinite(presentation["distance_rounding_m"]) || presentation["distance_rounding_m"] < 0 || summaries.length !== 1)
                fail('apresentação sem configuração ou quantidade válida');
            const summary = summaries[0], evidence = summary.evidence;
            if (events[0] !== summary || summary.section_id !== null || arr(summary.action_ids).length ||
                typeof summary.text !== 'string' || !summary.text.trim() || !obj(evidence) ||
                evidence["source"] !== 'frozen_candidate_and_effective_action_plan' ||
                evidence["real_length_m"] !== original["distance_m"] || evidence["effective_section_count"] !== sections.length ||
                !equal(evidence["section_ids"], sectionIds) || !equal(evidence["settings"], presentation))
                fail('apresentação difere da distância real ou dos trechos efetivos');
        } else if (summaries.length) fail('apresentação não configurada para o método narrativo');
        for (const [index, event] of events.entries()) {
            if (event.index !== index + 1 || event["operational"] !== false || event.status !== 'requires_review' || (event.section_id !== null && !sectionIds.includes(event.section_id)) || !['before_route', 'section_movement', 'await_checkpoint_confirmation', 'after_final_checkpoint_confirmation', 'after_arrival_guidance'].includes(event["stage"]))
                fail('evento fora de sequência/trecho');
            const requiredStage = event.kind === 'native_text' ? (event.evidence?.["purpose"] === 'exit_guidance' ? 'before_route' : ['arrival_guidance', 'entry_guidance'].includes(event.evidence?.["purpose"]) ? 'after_final_checkpoint_confirmation' : null) : ['initial_orientation', 'initial_orientation_pending', 'route_presentation'].includes(event.kind) ? 'before_route' : ['checkpoint_reference', 'checkpoint_pending', 'confirmation_reminder'].includes(event.kind) ? 'await_checkpoint_confirmation' : event.kind === 'farewell' ? 'after_arrival_guidance' : ['action_expression', 'metric_movement', 'unresolved_action', 'warning', 'checkpoint_approach', ...(['narrative/3','narrative/4'].includes(narrative.method_version) ? ['tactile_metric_movement','distance_anchored_turn'] : [])].includes(event.kind) ? 'section_movement' : null;
            if (requiredStage !== event["stage"] || (['section_movement', 'await_checkpoint_confirmation'].includes(event["stage"]) && event.section_id === null))
                fail('evento apresentado na fase errada');
            if (event.text !== null && (typeof event.text !== 'string' || !event.text.trim()))
                fail('texto inválido');
            if (event.text_sha256 !== (event.text === null ? null : await previewSha(event.text)))
                fail('hash do texto não confere');
            for (const aid of arr(event.action_ids)) {
                const preparationCoverage = handoff && aid === handoff.movement.id && event.kind === 'native_text' && event.stage === 'before_route' && event.section_id === null;
                if (covered.has(aid) || (!preparationCoverage && actions.get(aid) !== event.section_id))
                    fail('ação duplicada ou evento de outro trecho');
                covered.add(aid);
            }
        }
        if (handoff) validateHandoffEvents(story, handoff, pack.configuration.effective.configuration);
        if (covered.size !== actions.size)
            fail('ações sem representação na narrativa');
    }
    // No mutation of incoming source documents, no active-map/session adapter.
    return { candidate, action_plan: plan, narrative, map_view: map, source: outer["source"], raw };
}
