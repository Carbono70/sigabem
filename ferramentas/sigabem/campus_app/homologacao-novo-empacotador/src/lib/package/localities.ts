import type { Manifest } from './schema';

export interface Locality {
  id: string;
  name: string;
  short_name?: string;
  descriptive_name?: string;
  description?: string;
  alternate_names?: string[];
  /** v2/v3: grouped units are hidden from the initial list unless explicitly true. */
  direct_selection?: boolean;
  type: 'building' | 'structure' | 'area' | 'unit_establishment';
  operational_status: 'active' | 'inactive' | 'unknown';
  destination_selection: 'included' | 'excluded' | 'undecided';
  /** v3 only. Absent/undecided is pending, never an implicit permission. */
  origin_selection?: 'included' | 'excluded' | 'undecided';
  building_id?: string;
  parent_id?: string;
}
export interface LocalityAccess {
  poi_id: string;
  availability: 'available' | 'unavailable' | 'unknown';
  navigation_enabled: boolean;
  conditions: string[];
}
export interface AccessService {
  locality_id: string;
  poi_id: string;
  priority: 'primary' | 'secondary' | 'unknown';
  mode: 'direct' | 'own_external_access' | 'building_access';
  via_building_id?: string;
}
export interface UnitGroup {
  locality_id: string;
  unit_ids: string[];
  allow_parent_access: boolean;
}
export interface LocalityNavigation {
  selection_policy?: 'same_list_for_origin_and_destination';
  schema_version: 1 | 2 | 3;
  localities: Locality[];
  accesses: LocalityAccess[];
  services: AccessService[];
  /** Required for v2/v3; parent_id/building_id alone never create a unit-choice menu. */
  unit_groups?: UnitGroup[];
}
export interface JourneyLocalities { originLocality?: string; destinationLocality?: string; originParentLocality?: string; destinationParentLocality?: string }
export function readLocalitySearch(s: Record<string, unknown>): JourneyLocalities {
  const result: JourneyLocalities = {};
  for (const key of ['originLocality','destinationLocality','originParentLocality','destinationParentLocality'] as const) if (typeof s[key] === 'string' && s[key]) result[key] = s[key];
  return result;
}
export function journeyLocalitiesAllowed(m: Manifest, origin: string, destination: string, context: JourneyLocalities): boolean {
  return ([['originLocality',origin,false],['destinationLocality',destination,true]] as const).every(([key,poi,dest]) => {
    const id=context[key], parent=context[dest ? 'destinationParentLocality' : 'originParentLocality'];
    return localityContextAllowed(m,poi,dest,id,parent);
  });
}
export function localityContextAllowed(m: Manifest, poi: string, destination: boolean, id?: string, parent?: string): boolean {
  const v2=(m.locality_navigation?.schema_version ?? 0)>=2;
  if (id === undefined) return !v2 && parent === undefined;
  if (!localityChoices(m,destination).some(l=>l.id===id) || !accessChoices(m,id,destination).some(a=>a.poi_id===poi && a.enabled)) return false;
  if (parent !== undefined) return v2 && topLevelChoices(m,destination).some(l=>l.id===parent) && unitChoices(m,parent,destination).some(l=>l.id===id);
  if (v2) return topLevelChoices(m,destination).some(l=>l.id===id) && (!unitGroup(m,id) || unitGroup(m,id)!.allow_parent_access);
  return true;
}
const object = (v: unknown): v is Record<string, unknown> => !!v && typeof v === 'object' && !Array.isArray(v);
const text = (v: unknown): v is string => typeof v === 'string' && !!v.trim();

/** Reject the entire extension, never silently fall back to a list of doors. */
export function localityErrors(value: unknown, pois: { id: string }[]): string[] {
  if (value === undefined) return [];
  const errors: string[] = [];
  const fail = (message: string) => errors.push(`locality_navigation: ${message}`);
  if (!object(value) || ![1,2,3].includes(Number(value['schema_version'])) || typeof value['schema_version'] !== 'number' || !Array.isArray(value['localities']) || !Array.isArray(value['accesses']) || !Array.isArray(value['services'])) return ['locality_navigation: contrato v1/v2/v3 inválido.'];
  const localities = value['localities'], accesses = value['accesses'], services = value['services'];
  if (value['selection_policy'] !== undefined && value['selection_policy'] !== 'same_list_for_origin_and_destination') fail('política de seleção não suportada.');
  const ids = new Set<string>(), accessIds = new Set<string>(), pairs = new Set<string>();
  for (const l of localities) {
    if (!object(l) || !text(l['id']) || !text(l['name'])) { fail('localidade sem identidade/nome.'); continue; }
    if (ids.has(l['id'])) fail('localidade duplicada.');
    ids.add(l['id']);
    for (const field of ['short_name','descriptive_name','description']) if (l[field] !== undefined && !text(l[field])) fail('nome/descrição opcional inválido.');
    if (l['alternate_names'] !== undefined && (!Array.isArray(l['alternate_names']) || !l['alternate_names'].every(text))) fail('nomes alternativos inválidos.');
    if (l['direct_selection'] !== undefined && (value['schema_version'] === 1 || typeof l['direct_selection'] !== 'boolean')) fail('direct_selection exige contrato v2/v3 e booleano.');
    if (l['origin_selection'] !== undefined && (value['schema_version'] !== 3 || !['included','excluded','undecided'].includes(String(l['origin_selection'])))) fail('origin_selection exige contrato v3 e estado válido.');
    if (!['building','structure','area','unit_establishment'].includes(String(l['type'])) || !['active','inactive','unknown'].includes(String(l['operational_status'])) || !['included','excluded','undecided'].includes(String(l['destination_selection']))) fail('tipo ou estado de localidade inválido.');
  }
  for (const l of localities) {
    if (!object(l)) continue;
    for (const key of ['building_id','parent_id']) {
      const id = l[key];
      if (id !== undefined && (!text(id) || !ids.has(id) || id === l['id'])) fail('associação de localidade inválida.');
    }
    if (l['building_id'] !== undefined && !localities.some(b => object(b) && b['id'] === l['building_id'] && b['type'] === 'building')) fail('building_id deve apontar para edificação.');
    if (l['building_id'] !== undefined && l['type'] !== 'unit_establishment') fail('associação à edificação exige unidade/estabelecimento.');
    const visited = new Set<unknown>([l['id']]);
    const visit = (id: unknown): boolean => {
      if (visited.has(id)) return false;
      const node = localities.find(n => object(n) && n['id'] === id);
      if (!object(node)) return true;
      visited.add(id);
      const ok = ['parent_id','building_id'].every(k => node[k] === undefined || visit(node[k]));
      visited.delete(id);
      return ok;
    };
    if (['parent_id','building_id'].some(k => l[k] !== undefined && !visit(l[k]))) fail('ciclo entre localidades.');
  }
  for (const a of accesses) {
    if (!object(a) || !text(a['poi_id'])) { fail('acesso inválido.'); continue; }
    if (accessIds.has(a['poi_id']) || !pois.some(p => p.id === a['poi_id'])) fail('POI de acesso duplicado ou inexistente.');
    accessIds.add(a['poi_id']);
    if (!['available','unavailable','unknown'].includes(String(a['availability'])) || typeof a['navigation_enabled'] !== 'boolean' || !Array.isArray(a['conditions']) || !a['conditions'].every(text)) fail('condições ou estados de acesso inválidos.');
  }
  for (const s of services) {
    if (!object(s) || !text(s['locality_id']) || !text(s['poi_id'])) { fail('atendimento inválido.'); continue; }
    const pair = JSON.stringify([s['locality_id'],s['poi_id']]);
    if (pairs.has(pair) || !ids.has(s['locality_id']) || !accessIds.has(s['poi_id'])) fail('atendimento duplicado ou referência inexistente.');
    pairs.add(pair);
    if (!['primary','secondary','unknown'].includes(String(s['priority'])) || !['direct','own_external_access','building_access'].includes(String(s['mode']))) fail('prioridade ou modo inválido.');
    if (s['mode'] === 'building_access') {
      const locality = localities.find(l => object(l) && l['id'] === s['locality_id']);
      if (!object(locality) || !text(s['via_building_id']) || locality['building_id'] !== s['via_building_id'] || !services.some(b => object(b) && b['locality_id'] === s['via_building_id'] && b['poi_id'] === s['poi_id'] && b['mode'] !== 'building_access')) fail('acesso pela edificação sem atendimento/associação coerente.');
    } else if (s['via_building_id'] !== undefined) fail('via_building_id só se aplica a building_access.');
  }
  for (const id of accessIds) if (!services.some(s => object(s) && s['poi_id'] === id)) fail('acesso sem localidade atendida.');
  if (value['schema_version'] === 1 && value['unit_groups'] !== undefined) fail('unit_groups exige contrato v2.');
  if (value['schema_version'] === 2 || value['schema_version'] === 3) {
    const groups=value['unit_groups'];
    if (!Array.isArray(groups)) fail('v2/v3 exige unit_groups.');
    else {
      const parents=new Set<string>();
      for (const g of groups) {
        if (!object(g) || !text(g['locality_id']) || !ids.has(g['locality_id']) || !Array.isArray(g['unit_ids']) || !g['unit_ids'].every(text) || typeof g['allow_parent_access'] !== 'boolean') { fail('grupo de unidades inválido.'); continue; }
        if (parents.has(g['locality_id'])) fail('grupo de unidades duplicado.');
        parents.add(g['locality_id']);
        if (new Set(g['unit_ids']).size !== g['unit_ids'].length) fail('unidade repetida no grupo.');
        for (const id of g['unit_ids']) {
          const unit=localities.find(l=>object(l) && l['id']===id);
          if (!object(unit) || id===g['locality_id'] || unit['type']!=='unit_establishment' || unit['parent_id']!==undefined && unit['parent_id']!==g['locality_id']) fail('unidade inexistente, incompatível ou associação conflitante.');
          if (groups.some(other=>object(other) && other['locality_id']===id)) fail('grupos aninhados não suportados no contrato v2/v3.');
        }
      }
    }
  }
  return errors;
}

export function unitGroup(m: Manifest, id: string): UnitGroup | undefined {
  return (m.locality_navigation?.schema_version ?? 0) >= 2 ? m.locality_navigation?.unit_groups?.find(g=>g.locality_id===id) : undefined;
}
export function topLevelChoices(m: Manifest, destination: boolean): Locality[] {
  const n=m.locality_navigation;
  if (!n) return [];
  return localityChoices(m,destination).filter(l => {
    if (n.schema_version >= 2) {
      const grouped=n.unit_groups!.some(g=>g.unit_ids.includes(l.id));
      if (!(l.direct_selection === true || (!grouped && l.direct_selection !== false))) return false;
    }
    const group=unitGroup(m,l.id);
    if (group && unitChoices(m,l.id,destination).length>0) return true;
    return accessChoices(m,l.id,destination).some(a=>a.enabled) && (!group || group.allow_parent_access);
  });
}
export function unitChoices(m: Manifest, parentId: string, destination: boolean): Locality[] {
  const group=unitGroup(m,parentId);
  if (!group) return [];
  return localityChoices(m,true).filter(l=>group.unit_ids.includes(l.id) && accessChoices(m,l.id,destination).some(a=>a.enabled));
}
export function localityLabel(m: Manifest, l: Locality): string {
  let descriptive = text(l.descriptive_name) ? l.descriptive_name.trim() : undefined;
  if (!descriptive) {
    const catalog = m['locality_catalog'];
    const entry = object(catalog) && Array.isArray(catalog['localities'])
      ? catalog['localities'].find(candidate => object(candidate) && candidate['id'] === l.id)
      : undefined;
    if (object(entry) && text(entry['descriptive_name'])) descriptive = entry['descriptive_name'].trim();
  }
  const usual = l.name.trim();
  if (!descriptive) return usual;
  const comparable = (value: string) => value.trim().replace(/\s+/g, ' ').replace(/\(\s+/g, '(').replace(/\s+\)/g, ')').toLocaleLowerCase('pt-BR');
  const normalizedUsual = comparable(usual), normalizedDescriptive = comparable(descriptive);
  if (normalizedDescriptive === normalizedUsual) return usual;
  if (normalizedDescriptive.endsWith(`(${normalizedUsual})`)) return descriptive;
  return `${descriptive} (${usual})`;
}

/** Compact active-journey names use only the explicitly selected locality and parent. */
export function journeyEndpointLabel(m: Manifest, poiId: string, destination: boolean, places: JourneyLocalities): string {
  const id = places[destination ? 'destinationLocality' : 'originLocality'];
  const parentId = places[destination ? 'destinationParentLocality' : 'originParentLocality'];
  if (id && localityContextAllowed(m, poiId, destination, id, parentId)) {
    const locality = m.locality_navigation!.localities.find(l => l.id === id)!;
    const parent = m.locality_navigation!.localities.find(l => l.id === parentId);
    const compact = (l: Locality) => text(l.short_name) ? l.short_name!.trim() : l.name.trim();
    return parent ? `${compact(parent)} / ${compact(locality)}` : compact(locality);
  }
  return m.pois.find(p => p.id === poiId)?.name ?? poiId;
}

export function localityChoices(m: Manifest, destination: boolean): Locality[] {
  // Current product policy: one curated list. Per-role selection is a future feature.
  return m.locality_navigation?.localities.filter(l => l.operational_status !== 'inactive' && l.destination_selection === 'included') ?? [];
}
export function accessChoices(m: Manifest, localityId: string, destination: boolean) {
  const n = m.locality_navigation;
  if (!n) return [];
  const rank = { primary: 0, secondary: 1, unknown: 2 };
  return n.services.filter(s => s.locality_id === localityId).map(s => {
    const access = n.accesses.find(a => a.poi_id === s.poi_id)!;
    const poi = m.pois.find(p => p.id === s.poi_id)!;
    return { ...s, access, poi, enabled: access.navigation_enabled && access.availability !== 'unavailable' && poi.active !== false && poi.destination !== false };
  }).sort((a,b) => rank[a.priority]-rank[b.priority] || a.poi.name.localeCompare(b.poi.name));
}

/** Shared by setup, direct route URLs, start and resume. Legacy flags retain their meaning. */
export function accessAllowed(m: Manifest, poiId: string, destination: boolean): boolean {
  const poi = m.pois.find(p => p.id === poiId);
  if (!poi || poi.active === false || poi.destination === false || poi['access_availability'] === 'unavailable') return false;
  if (!m.locality_navigation) return true;
  return localityChoices(m,destination).some(l => (!unitGroup(m,l.id) || unitGroup(m,l.id)!.allow_parent_access) && accessChoices(m,l.id,destination).some(a => a.poi_id === poiId && a.enabled));
}

