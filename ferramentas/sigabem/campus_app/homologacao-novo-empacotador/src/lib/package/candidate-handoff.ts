/** Explicit coverage in inspection previews only; never creates a session or confirms arrival. */
type Obj = Record<string, any>;
const fail = (message: string): never => { throw new Error('Candidato em revisão: preparação/partida: ' + message); };
const obj = (v: any): v is Obj => v !== null && typeof v === 'object' && !Array.isArray(v);
const ordered = (v: any): any => Array.isArray(v) ? v.map(ordered) : obj(v) ? Object.fromEntries(Object.keys(v).sort().map(k => [k, ordered(v[k])])) : v;
const equal = (a: any, b: any) => JSON.stringify(ordered(a)) === JSON.stringify(ordered(b));
const keys = ['format','route_id','departure_token','text_id','text_revision','text_hash','convergence_node_id','covered_action_ids','incoming_oriented_segment','actor','reason','created_at'];
export interface PreviewHandoff { binding: Obj; movement: Obj; turn: Obj; text: Obj; }
export async function previewHandoffs(narrative: Obj, plans: Obj[], sha: (text: string) => Promise<string>) {
  const checked = new Map<string, PreviewHandoff>();
  if (narrative.method_version !== 'narrative/4') {
    if (Object.hasOwn(narrative, 'departure_handoffs')) fail('vinculação em método anterior');
    return checked;
  }
  if (!Array.isArray(narrative.departure_handoffs) || !narrative.departure_handoffs.length) fail('vinculações ausentes');
  for (const binding of narrative.departure_handoffs) {
    if (!obj(binding) || !equal(Object.keys(binding).sort(), [...keys].sort()) || binding.format !== 'sigabem.departure-handoff/1') fail('contrato inválido');
    const route = plans.find(r => r.route_id === binding.route_id);
    if (!route || checked.has(binding.route_id) || route.initial_orientation) fail('partida alheia, repetida ou conflitante');
    if (['actor','reason','created_at'].some(k => typeof binding[k] !== 'string' || !binding[k].trim()) ||
        !Number.isFinite(Date.parse(binding.created_at)) || !/(Z|[+-]\d{2}:\d{2})$/.test(binding.created_at)) fail('autoria/data ausente');
    const section = route.sections?.[0], first = section?.actions?.[0], turn = section?.actions?.[1];
    if (!first || first.kind !== 'traverse' || !equal(binding.covered_action_ids, [first.id]) ||
        !Array.isArray(first.oriented_segments) || !first.oriented_segments.length || !turn || turn.kind !== 'turn') fail('prefixo fora do contrato');
    const incoming = first.oriented_segments.at(-1);
    const context = {route_id: route.route_id, node_id: first.start_node, first_oriented_segment: first.oriented_segments[0]};
    if (binding.departure_token !== await sha(JSON.stringify(ordered(context)))) fail('contexto de partida alterado');
    if (binding.convergence_node_id !== first.end_node || !equal(binding.incoming_oriented_segment, incoming) ||
        turn.node_id !== first.end_node || turn.offset !== first.end_offset ||
        turn.incoming_segment_id !== incoming.segment_id || turn.incoming_direction !== incoming.direction ||
        !['left','right','straight'].includes(turn.classification) || turn.geometry?.status !== 'geometric_draft') fail('nó/sentido da convergência alterado');
    if (!Array.isArray(section.action_clips) || section.action_clips.some((c: Obj) => c.action_ids?.includes(first.id)) ||
        !Array.isArray(section.warning_clips) || section.warning_clips.some((c: Obj) => c.event?.offset < first.end_offset)) fail('aviso ou composição conflitante no prefixo');
    const texts = route.native_texts?.inventory?.filter((t: Obj) => t.selected && t.role === 'origin' && t.purpose === 'exit_guidance' && t.scope === 'access' && t.entity_id === binding.text_id);
    if (!Array.isArray(texts) || texts.length !== 1) fail('texto não é a saída selecionada do acesso');
    const text = texts[0], record = text.record;
    const slots = route.native_texts?.slots?.filter((slot: Obj) => slot.role === 'origin' && slot.scope === 'access' && slot.purpose === 'exit_guidance' && slot.selected_text_id === text.entity_id && slot.target_id === record?.target_id);
    if (!Array.isArray(slots) || slots.length !== 1) fail('seleção de saída não corresponde ao alvo do acesso');
    if (!Array.isArray(text.issues) || text.issues.length || !Number.isInteger(binding.text_revision) ||
        binding.text_revision !== text.text_revision || binding.text_hash !== text.text_hash ||
        record?.review_status !== 'approved' || !['confirmed','not_applicable'].includes(record.fact_check_status) ||
        !record.reviewed_by || !record.reviewed_at || typeof record.text !== 'string' || await sha(record.text) !== binding.text_hash) fail('texto alterado, inelegível ou não aprovado');
    checked.set(route.route_id, {binding, movement: first, turn, text});
  }
  return checked;
}
export function validateHandoffEvents(story: Obj, handoff: PreviewHandoff, configuration: Obj) {
  const {binding, movement, turn, text} = handoff, events = story.events;
  const preparation = events.filter((e: Obj) => e.action_ids.includes(movement.id));
  if (preparation.length !== 1) fail('cobertura do deslocamento não é única');
  const e = preparation[0];
  if (e.kind !== 'native_text' || e.stage !== 'before_route' || e.section_id !== null ||
      !equal(e.action_ids, [movement.id]) || e.text !== text.record.text || e.text_sha256 !== binding.text_hash ||
      e.evidence?.entity_id !== binding.text_id || e.evidence?.text_revision !== binding.text_revision ||
      e.evidence?.purpose !== 'exit_guidance' || e.evidence?.scope !== 'access' || !equal(e.evidence?.departure_handoff, binding)) fail('prefixo não está coberto pelo texto vinculado');
  if (events.some((e: Obj) => ['initial_orientation','initial_orientation_pending'].includes(e.kind))) fail('orientação inicial conflitante');
  const commands = events.filter((e: Obj) => e.action_ids.includes(turn.id));
  if (commands.length !== 1) fail('manobra seguinte não é única');
  const command = commands[0], evidence = command.evidence, clip = evidence?.clip;
  const action = ({left: 'vire à esquerda', right: 'vire à direita', straight: 'siga em frente'} as Obj)[turn.classification];
  const variants = configuration.editorial?.templates?.turn_at_section_start;
  if (command.index <= e.index || command.kind !== 'distance_anchored_turn' || command.stage !== 'section_movement' ||
      !equal(command.action_ids, [turn.id]) || command.offset !== turn.offset || turn.canonical_action !== action ||
      !equal(evidence?.departure_handoff, binding) || !equal(evidence?.incoming_oriented_segment, binding.incoming_oriented_segment) ||
      !equal(evidence?.geometry, turn.geometry) || evidence?.checkpoint_between !== false ||
      clip?.expression !== 'template:turn_at_section_start' || !equal(clip?.variables, {action}) || clip?.text !== command.text ||
      !Array.isArray(variants) || !variants.some((v: any) => typeof v === 'string' && (() => { const value = v.replaceAll('{action}', action); return value[0]?.toUpperCase() + value.slice(1) === command.text; })())) fail('manobra não parte da convergência declarada');
  if (!story.pending?.some((p: Obj) => p.code === 'departure_handoff_requires_editorial_and_field_review')) fail('revisão da integração não foi preservada');
}
