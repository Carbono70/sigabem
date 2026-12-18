import {departureCoverage,departureDeclaration,departureSessionMatches,type DeparturePreparationDeclaration} from './package/departure-coverage';
import { validateManifest, type Instruction, type Manifest, type PoiId, type Route } from "./package/schema";
import { checkCompatibility } from "./package/compatibility";
import { accessAllowed, journeyLocalitiesAllowed, type JourneyLocalities } from './package/localities';
import {routeTransitions,transitionOperational} from './package/guidance-transitions';
import {textInterfaceRehearsal} from './package/navigation-texts';

/** Compatibility is independent of route eligibility; malformed collections never reach navigation. */
function navigationContractReasons(m: Manifest): string[] {
  const compatible = checkCompatibility(m);
  if (!compatible.ok) return [compatible.message];
  if (m.departure_preparation_coverage!==undefined || m.producer_access_choices!==undefined || m.producer_route_ranking!==undefined || m.navigation_phase_timing!==undefined || m.guidance_transitions!==undefined || m.locality_navigation !== undefined || m.compatibility?.required_features.some(f=>['departure-preparation-coverage-v1','producer-access-choices-v1','producer-route-ranking-v1','navigation-phase-timing-v1','guidance-transitions-v1','locality-navigation-v1','locality-units-v1','locality-roles-v1'].includes(f))) {
    const validated = validateManifest(m);
    if (!validated.ok) return validated.errors;
  }
  const lists = [m.pois, m.routes, m.instructions, m.sections, m.segments, m.audio];
  if (lists.some(list => !Array.isArray(list) || list.some(item => !item || typeof item !== "object" || Array.isArray(item))) || m.routes.some(r => !Array.isArray(r.instruction_ids) || !Array.isArray(r.section_ids)) || m.sections.some(s => !Array.isArray(s.instruction_ids)) || m.instructions.some(i => typeof i.text !== "string")) {
    const validation = validateManifest(m);
    return validation.ok ? ["Dados do mapa inválidos."] : validation.errors;
  }
  return [];
}

export type ReadingMode = "trecho" | "detalhado" | "completo";
export type SessionPurpose = "guidance" | "interface_test";
export interface ReadingGroup { id: string; title: string; indices: number[]; text?: string; audio_id?: string }

export interface Session extends JourneyLocalities {
  /** Explicit start declaration; never sensor position or checkpoint confirmation. */
  departurePreparation?: DeparturePreparationDeclaration;
  transitionRequirements?: {id:string;instructionIndex:number}[];
  confirmedTransitionIds?:string[];
  /** Collection identity for annotated mode; absent in sessions persisted before this field. */
  id?: string;
  packageId: string;
  packageVersion: string;
  routeId: string;
  /** Instruction being read/heard. Never implies physical position. */
  consultIndex: number;
  /** Last instruction the user physically confirmed. -1 = only at origin. */
  confirmedIndex: number;
  paused: boolean;
  arrived: boolean;
  /** Optional farewell requested after manual arrival; older sessions omit this. */
  finalized?: boolean;
  mode: ReadingMode;
  /** "interface_test" = rehearsal of a draft route; never implies route safety. */
  purpose: SessionPurpose;
}

export function getRouteSteps(m: Manifest, r: Route): Instruction[] {
  const byId = new Map(m.instructions.map((i) => [i.id, i]));
  return r.instruction_ids.map((id) => byId.get(id)).filter((x): x is Instruction => !!x);
}

function placeAndInstructionReasons(m: Manifest, r: Route, textRehearsal = false): string[] {
  const contractReasons = navigationContractReasons(m);
  if (contractReasons.length) return contractReasons;
  const reasons: string[] = [];
  const origin = m.pois.find((p) => p.id === r.origin);
  const destination = m.pois.find((p) => p.id === r.destination);
  if (!origin || origin.active === false) reasons.push("Origem indisponível ou inativa.");
  if (origin?.destination === false) reasons.push('Origem fora da lista compartilhada de origem e destino.');
  if (!destination || destination.active === false) reasons.push("Destino indisponível ou inativo.");
  if (destination?.destination === false) reasons.push("Este bloco não está disponível como destino.");
  if (!accessAllowed(m,r.origin,false) || !accessAllowed(m,r.destination,true)) reasons.push('Acesso ou localidade não habilitado para este trajeto.');
  const steps = getRouteSteps(m, r);
  // Draft events stay inert during a text rehearsal. Rejected events still block it.
  if(routeTransitions(m,r.id).some(e=>!transitionOperational(e)&&!(textRehearsal&&e.review_status==='draft')))reasons.push('Transições do trajeto ainda não revisadas; somente consulta.');
  if (r.instruction_ids.length === 0 || steps.length !== r.instruction_ids.length || steps.some((s) => !s.text.trim()))
    reasons.push("Instruções ausentes ou inválidas.");
  return reasons;
}

export function startability(m: Manifest, r: Route): { ok: boolean; reasons: string[] } {
  const contract = navigationContractReasons(m);
  if (contract.length) return { ok: false, reasons: contract };
  const reasons = placeAndInstructionReasons(m, r);
  if (r.status !== "approved") reasons.push("Trajeto em preparação (rascunho).");
  if (r.eligible !== true) reasons.push("Trajeto não marcado como elegível para orientação.");
  return { ok: reasons.length === 0, reasons };
}

/** Interface rehearsal: requires BOTH manifest publication_status "interface_test" and route interface_test:true.
 *  Does not change status/eligible; place and instruction guards still apply. */
export function interfaceTestability(m: Manifest, r: Route): { ok: boolean; reasons: string[] } {
  const contract = navigationContractReasons(m);
  if (contract.length) return { ok: false, reasons: contract };
  const reasons = placeAndInstructionReasons(m, r, textInterfaceRehearsal(m,r.id));
  if (m.publication_status !== "interface_test") reasons.push("O mapa não está marcado para teste da interface.");
  if (r.interface_test !== true) reasons.push("Trajeto não marcado para teste da interface.");
  return { ok: reasons.length === 0, reasons };
}

/** Initial cost is imported total length, never legacy reasons or inferred accessibility. */
export function validRouteDistance(distance: unknown): distance is number {
  return typeof distance === "number" && Number.isFinite(distance) && distance >= 0;
}

function compareRouteLengths(a: Route, b: Route): number {
  const left = validRouteDistance(a.distance_m) ? a.distance_m : Infinity;
  const right = validRouteDistance(b.distance_m) ? b.distance_m : Infinity;
  if (left !== right) return left < right ? -1 : 1;
  return a.id < b.id ? -1 : a.id > b.id ? 1 : 0;
}

export function suggestedRoute(alts: Route[]): Route | null {
  return alts.filter(r => validRouteDistance(r.distance_m)).sort(compareRouteLengths)[0] ?? null;
}

/** Shared explanation so choice and preparation cannot disagree about the criterion. */
export function lengthRecommendation(alts: Route[]): { route: Route; reason: string; tied: boolean; hasUnknown: boolean } | null {
  const route = suggestedRoute(alts);
  if (!route) return null;
  const tied = alts.filter(r => r.distance_m === route.distance_m).length > 1;
  const hasUnknown = alts.some(r => !validRouteDistance(r.distance_m));
  const criterion = tied
    ? "Recomendamos esta rota por ser uma das rotas de menor comprimento informado no mapa."
    : "Recomendamos esta rota por ter o menor comprimento informado no mapa.";
  const unknown = hasUnknown ? " A comparação é apenas entre as rotas com distância informada; as demais têm comprimento desconhecido." : "";
  const tie = tied ? " Há empate de comprimento; a seleção usa a ordem dos identificadores das rotas, sem outro critério de preferência." : "";
  return { route, tied, hasUnknown, reason: `${criterion} Distância: ${distanceLabel(route)}.${unknown}${tie} O comprimento não confirma tempo, facilidade ou acessibilidade.` };
}

/** Only use imported sections when they form an unambiguous ordered partition. */
export function getRouteGroups(m: Manifest, r: Route): ReadingGroup[] {
  const groups = r.section_ids.flatMap((id) => {
    const section = m.sections.find((s) => s.id === id);
    if (!section) return [];
    const indices = r.instruction_ids.flatMap((instructionId, index) => section.instruction_ids.includes(instructionId) ? [index] : []);
    return indices.length ? [{ id, title: section.title, indices, ...(section.text !== undefined ? { text: section.text } : {}), ...(section.audio_id !== undefined ? { audio_id: section.audio_id } : {}) }] : [];
  });
  const ordered = groups.flatMap((g) => g.indices);
  return ordered.length === r.instruction_ids.length && ordered.every((n, i) => n === i) ? groups : [];
}

export function startSession(m: Manifest, routeId: string, current: Session | null = null, purpose: SessionPurpose = "guidance", selectedMode?: ReadingMode, places: JourneyLocalities = {}, departurePrepared = false): Session {
  const contractReasons = navigationContractReasons(m);
  if (contractReasons.length) throw new Error(contractReasons.join(" "));
  const r = m.routes.find((x) => x.id === routeId);
  if (!r) throw new Error("Trajeto inexistente.");
  if (!journeyLocalitiesAllowed(m,r.origin,r.destination,places)) throw new Error('Acesso não atende à localidade escolhida.');
  const s = purpose === "interface_test" ? interfaceTestability(m, r) : startability(m, r);
  if (!s.ok) throw new Error(s.reasons.join(" "));
  if (current && !current.arrived) {
    if(current.packageId===m.package_id && current.packageVersion===m.package_version && current.routeId===routeId && !departureSessionMatches(m,routeId,current))throw new Error('A preparação desta sessão não corresponde ao mapa. A sessão foi preservada.');
    if (current.packageId === m.package_id && current.packageVersion === m.package_version && current.routeId === routeId && (current.purpose ?? "guidance") === purpose && current.originLocality === places.originLocality && current.destinationLocality === places.destinationLocality && current.originParentLocality === places.originParentLocality && current.destinationParentLocality === places.destinationParentLocality) return current;
    throw new Error("Encerre o trajeto em andamento antes de iniciar outro.");
  }
  const coverage=departureCoverage(m,routeId);
  if(coverage && departurePrepared!==true)throw new Error('Confirme que está no ponto indicado pela preparação antes de iniciar.');
  const groups = getRouteGroups(m, r);
  const requested = selectedMode ?? (purpose === "interface_test" && groups.length ? "trecho" : "detalhado");
  const mode: ReadingMode = requested === "trecho" && !groups.length ? "detalhado" : requested;
  const transitions=transitionRequirements(m,r);
  if(transitions.length&&mode==='completo')throw new Error('Transições exigem orientação com confirmações manuais por trecho.');
  return { ...places, ...(coverage?{departurePreparation:departureDeclaration(coverage)}:{}), ...(transitions.length?{transitionRequirements:transitions,confirmedTransitionIds:[]}:{}), id: crypto.randomUUID(), packageId: m.package_id, packageVersion: m.package_version, routeId, consultIndex: 0, confirmedIndex: -1, paused: false, arrived: false, mode, purpose };
}
function transitionRequirements(m:Manifest,r:Route){return routeTransitions(m,r.id).filter(transitionOperational).map(e=>({id:e.id,instructionIndex:r.instruction_ids.indexOf(e.instruction_id)})).sort((a,b)=>a.instructionIndex-b.instructionIndex);}
/** Event acknowledgement never changes consult/arrival indices or asserts sensor position. */
export function confirmGuidanceTransition(s:Session,eventId:string,steps:Instruction[],groups:ReadingGroup[]):Session{
 if(s.paused||s.arrived)return s;
 const next=s.transitionRequirements?.find(e=>!s.confirmedTransitionIds?.includes(e.id));
 const end=nextConfirmableIndex(s,steps,groups);
 if(!next||next.id!==eventId||end<0||next.instructionIndex>end)return s;
 return {...s,confirmedTransitionIds:[...(s.confirmedTransitionIds??[]),eventId]};
}

const clamp = (n: number, max: number) => Math.max(0, Math.min(n, max - 1));

export function consultNext(s: Session, total: number, groups: ReadingGroup[] = []): Session {
  if (s.mode === "completo") return s;
  const group = groups.find((g) => g.indices.includes(s.consultIndex));
  const last = group?.indices.at(-1);
  if (s.mode === "trecho" && last === total - 1) return s;
  return { ...s, consultIndex: clamp(s.mode === "trecho" && last !== undefined ? last + 1 : s.consultIndex + 1, total) };
}
export function consultPrev(s: Session, total: number, groups: ReadingGroup[] = []): Session {
  if (s.mode === "completo") return s;
  const groupIndex = groups.findIndex((g) => g.indices.includes(s.consultIndex));
  const previous = groups[groupIndex - 1]?.indices[0];
  return { ...s, consultIndex: clamp(s.mode === "trecho" ? previous ?? 0 : s.consultIndex - 1, total) };
}
export const consultAt = (s: Session, i: number, total: number): Session => ({ ...s, consultIndex: clamp(i, total) });

export function setReadingMode(s: Session, mode: ReadingMode, groups: ReadingGroup[]): Session {
  if(mode==='completo'&&s.transitionRequirements?.length)return s;
  return { ...s, mode: mode === "trecho" && !groups.length ? "detalhado" : mode };
}

function checkpoints(s: Session, steps: Instruction[], groups: ReadingGroup[]): number[] {
  if (s.mode === "completo") return [];
  if (s.mode === "trecho") return groups.flatMap((g) => {
    const last = g.indices.filter((i) => steps[i]?.confirmable === true).at(-1);
    return last === undefined ? [] : [last];
  });
  return steps.flatMap((step, i) => step.confirmable === true ? [i] : []);
}

/** Next instruction that represents a physical point (confirmable:true) after the confirmed one. */
export function nextConfirmableIndex(s: Session, steps: Instruction[], groups: ReadingGroup[] = []): number {
  return checkpoints(s, steps, groups).find((i) => i > s.confirmedIndex) ?? -1;
}
/** Explicit physical confirmation. Refuses confirmable:false steps (they never change location). */
export function confirmAt(s: Session, steps: Instruction[], index: number, groups: ReadingGroup[] = []): Session {
  if (s.paused || s.arrived) return s;
  if (index !== nextConfirmableIndex(s, steps, groups) || steps[index]?.confirmable !== true) return s;
  if(s.transitionRequirements?.some(e=>e.instructionIndex<=index&&!s.confirmedTransitionIds?.includes(e.id)))return s;
  return { ...s, confirmedIndex: index, consultIndex: index };
}
export function confirmNext(s: Session, steps: Instruction[], groups: ReadingGroup[] = []): Session {
  const i = nextConfirmableIndex(s, steps, groups);
  return i < 0 ? s : confirmAt(s, steps, i, groups);
}
/** Physical return to the previous confirmable point (or origin). */
export function physicalBack(s: Session, steps: Instruction[], groups: ReadingGroup[] = []): Session {
  if (s.paused || s.arrived || s.mode === "completo") return s;
  const c = checkpoints(s, steps, groups).filter((i) => i < s.confirmedIndex).at(-1) ?? -1;
  return { ...s, confirmedIndex: c, consultIndex: Math.max(c, 0) };
}
/** Explicit section checkpoint: confirms its end, then consults the next section, never implies arrival. */
export function confirmSectionEnd(s: Session, steps: Instruction[], groups: ReadingGroup[]): Session {
  const n = confirmNext(s, steps, groups);
  if (n === s || n.confirmedIndex === s.confirmedIndex) return s;
  const gi = groups.findIndex((g) => g.indices.includes(n.confirmedIndex));
  const next = groups[gi + 1]?.indices[0];
  return next === undefined ? n : { ...n, consultIndex: next };
}
/** Final rehearsal completion only after every checkpoint is physically confirmed. */
export function completeInterfaceTest(s: Session, steps: Instruction[], groups: ReadingGroup[]): Session {
  if (s.purpose !== "interface_test" || s.paused || s.arrived) return s;
  return nextConfirmableIndex(s, steps, groups) >= 0 ? s : arrive(s);
}
export const pause = (s: Session): Session => ({ ...s, paused: true });
export const arrive = (s: Session): Session => ({ ...s, arrived: true, paused: false });
/** Farewell is optional and cannot imply arrival or mutate physical progress. */
export const finalizeSession = (s: Session): Session => s.arrived ? { ...s, finalized: true } : s;

/** Exact imported POI names, never fabricated block names or landmarks. */
export function poiName(m: Manifest, id: PoiId): string {
  return m.pois.find((p) => p.id === id)?.name ?? id;
}

export function farewellText(r: Route): string {
  return r.farewell_text?.trim() ? r.farewell_text : "Obrigado por caminhar com o SigaBem. Siga Bem.";
}

/** Resume only against the exact same package version. */
export function resume(s: Session, active: Manifest | null): { ok: true; session: Session } | { ok: false; reason: string } {
  if (active) { const reasons = navigationContractReasons(active); if (reasons.length) return { ok: false, reason: reasons.join(" ") }; }
  if (!active || active.package_id !== s.packageId || active.package_version !== s.packageVersion)
    return { ok: false, reason: "O mapa ativo não é a mesma versão usada neste trajeto." };
  if(!departureSessionMatches(active,s.routeId,s))return {ok:false,reason:'A preparação desta sessão não corresponde ao mapa. A sessão foi preservada; confira a preparação antes de iniciar outro trajeto.'};
  const transitionRoute=active.routes.find(r=>r.id===s.routeId);
  if(transitionRoute){const required=transitionRequirements(active,transitionRoute);if(required.length&&JSON.stringify(required)!==JSON.stringify(s.transitionRequirements))return {ok:false,reason:'Confirmações de transição não correspondem ao mapa desta sessão.'};}
  {
    const route = active.routes.find(r=>r.id===s.routeId);
    if (!route || !accessAllowed(active,route.origin,false) || !accessAllowed(active,route.destination,true) || !journeyLocalitiesAllowed(active,route.origin,route.destination,s)) return {ok:false,reason:'Acesso ou localidade não habilitado para retomar este trajeto.'};
  }
  return { ok: true, session: { ...s, paused: false } };
}

export function sortedAlternatives(m: Manifest, o: PoiId, d: PoiId): Route[] {
  return m.routes
    .filter((r) => r.origin === o && r.destination === d)
    .sort(compareRouteLengths);
}

export function distanceLabel(r: Route): string {
  if (!validRouteDistance(r.distance_m)) return "Distância desconhecida";
  if (r.distance_m>0 && r.distance_m<1) return "menos de 1 metro";
  const meters=Math.round(r.distance_m/(r.distance_m>=10?5:1))*(r.distance_m>=10?5:1);
  return `aproximadamente ${meters.toLocaleString('pt-BR')} ${meters===1?'metro':'metros'}`;
}

const COND: Record<string, string> = {
  entrance_graph_links: "Vínculos das entradas com a rede",
  bidirectional_assumed_for_analysis: "Sentidos de circulação a confirmar",
  field_references_unverified: "Referências de orientação a confirmar",
  tactile_paving: "Piso tátil", piso_tatil: "Piso tátil", ramp: "Rampa", elevator: "Elevador",
  stairs: "Escadas", crossing: "Travessia", surface: "Superfície", lighting: "Iluminação", obstacle: "Obstáculo",
  tactile_discontinuity: "Interrupção do piso tátil", stairs_or_steps: "Escadas ou degraus",
  ramps: "Rampas", vehicles: "Circulação de veículos",
};
const STATUS: Record<string, string> = {
  documented: "Documentado",
  ok: "disponível", available: "disponível", present: "presente", absent: "ausente", partial: "parcial",
  blocked: "bloqueado", damaged: "danificado", unknown: "Não informado", not_verified: "não verificado",
  not_verifiable: "a confirmar",
};
export function conditionLabel(code: string, status: string): string {
  if (code === 'physical_accessibility' && status === 'registered_not_accessible') return 'Acessibilidade física: há segmento cadastrado como não acessível';
  const c = COND[code] ?? `Condição "${code}" (código não reconhecido)`;
  const st = STATUS[status] ?? (status ? `situação "${status}" não reconhecida` : "situação desconhecida");
  return `${c}: ${st}`;
}

