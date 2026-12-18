import { useId, useRef, useState } from 'react';
import { useNavigate } from '@tanstack/react-router';
import type { Manifest } from '@/lib/package/schema';
import { accessChoices, journeyLocalitiesAllowed, localityContextAllowed, localityLabel, topLevelChoices, unitChoices, unitGroup, type JourneyLocalities } from '@/lib/package/localities';
import { validPair } from '@/lib/prototype';
import { Button } from './ui/button';

interface Choice { rootId: string; unitId: string; poiId: string; generic: boolean }
const emptyChoice = (): Choice => ({rootId:'',unitId:'',poiId:'',generic:false});
function effectiveLocality(m: Manifest, choice: Choice): string {
  return choice.unitId || (!unitGroup(m,choice.rootId) || choice.generic ? choice.rootId : '');
}
function restoreChoice(m: Manifest, destination: boolean, initial: JourneyLocalities & {origin?:string;destination?:string}): Choice {
  const id=destination ? initial.destinationLocality : initial.originLocality;
  const parent=destination ? initial.destinationParentLocality : initial.originParentLocality;
  const poiId=(destination ? initial.destination : initial.origin) ?? '';
  if (!id || !localityContextAllowed(m,poiId,destination,id,parent)) return emptyChoice();
  return {rootId:parent ?? id,unitId:parent ? id : '',poiId,generic:!parent && !!unitGroup(m,id)};
}

function PlaceField({ m, destination, choice, onChange }: { m: Manifest; destination: boolean; choice: Choice; onChange: (choice:Choice) => void }) {
  const id = useId(), unitSelect=useRef<HTMLSelectElement>(null), placeSelect=useRef<HTMLSelectElement>(null);
  const places = topLevelChoices(m,destination);
  const locality = places.find(l => l.id === choice.rootId);
  const group=locality ? unitGroup(m,locality.id) : undefined;
  const units=group ? unitChoices(m,group.locality_id,destination) : [];
  const leafId=effectiveLocality(m,choice);
  const leaf=m.locality_navigation?.localities.find(l=>l.id===leafId);
  const accesses = leaf ? accessChoices(m,leaf.id,destination) : [];
  const selected = accesses.find(a => a.poi_id === choice.poiId && a.enabled);
  const label = destination ? 'Destino' : 'Origem';
  const priorities = { primary: 'principal', secondary: 'secundário', unknown: 'prioridade não informada' };
  const clearUnit=() => {onChange({...choice,unitId:'',poiId:'',generic:false});unitSelect.current?.focus();};
  const clearPlace=() => {onChange(emptyChoice());placeSelect.current?.focus();};
  return <fieldset className="space-y-3"><legend className="text-xl font-bold">{label}</legend>
    <label htmlFor={`${id}-place`}>Localidade</label>
    <select ref={placeSelect} id={`${id}-place`} value={choice.rootId} onChange={e => onChange({...emptyChoice(),rootId:e.target.value})}>
      <option value="">Escolha a localidade de {label.toLowerCase()}</option>
      {places.map(l => <option key={l.id} value={l.id}>{localityLabel(l)}{l.operational_status === 'unknown' ? ' (funcionamento não informado)' : ''}</option>)}
    </select>
    {!places.length && <p role="status">Nenhuma localidade foi disponibilizada para origem e destino neste mapa.</p>}
    {locality?.description && <p>{locality.description}</p>}
    {group && <div className="space-y-2">
      {units.length ? <><label htmlFor={`${id}-unit`}>Qual unidade de {locality!.name}?</label>
        <p id={`${id}-unit-hint`}>Escolha uma unidade, mesmo quando houver apenas uma opção. Depois você escolherá o acesso que a atende.</p>
        <select ref={unitSelect} id={`${id}-unit`} aria-describedby={`${id}-unit-hint`} value={choice.unitId} onChange={e=>onChange({...choice,unitId:e.target.value,poiId:'',generic:false})}>
          <option value="">Escolha a unidade</option>
          {units.map(u=><option key={u.id} value={u.id}>{localityLabel(u)}{u.operational_status==='unknown' ? ' (funcionamento não informado)' : ''}</option>)}
        </select></> : <p role="status">Nenhuma unidade elegível com acesso habilitado foi informada para {locality!.name}.</p>}
      {choice.unitId && leaf?.description && <p>{leaf.description}</p>}
      {group.allow_parent_access && !choice.generic && <Button type="button" variant="outline" onClick={()=>onChange({...choice,unitId:'',poiId:'',generic:true})}>Escolher acesso de {locality!.name} sem selecionar unidade</Button>}
      {!group.allow_parent_access && !units.length && <p>Não há chegada genérica liberada. Escolha outra localidade.</p>}
      {(choice.unitId || choice.generic) && units.length > 0 && <Button type="button" variant="outline" onClick={clearUnit}>Voltar à escolha da unidade</Button>}
    </div>}
    {leaf && <>{accesses.some(a=>a.enabled) ? <><label htmlFor={`${id}-access`}>Acesso de {label.toLowerCase()} para {leaf.name}</label>
      <select id={`${id}-access`} value={choice.poiId} onChange={e=>onChange({...choice,poiId:accesses.some(a=>a.poi_id===e.target.value && a.enabled) ? e.target.value : ''})}>
        <option value="">Escolha o acesso</option>
        {accesses.map(a => <option key={a.poi_id} value={a.poi_id} disabled={!a.enabled}>{a.poi.name} — {priorities[a.priority]}{!a.enabled ? ' (não habilitado)' : a.access.availability === 'unknown' ? ' (disponibilidade não informada)' : ''}</option>)}
      </select></> : <p role="status">Nenhum acesso habilitado informado para esta localidade.</p>}
      {selected && <div role="status" className="space-y-2"><p>{selected.poi.description}</p>
        {selected.access.conditions.length ? <ul>{selected.access.conditions.map((c,i) => <li key={i}>{c}</li>)}</ul> : <p>Condições do acesso não informadas. Isso não confirma acessibilidade.</p>}
        {selected.access.availability === 'unknown' && <p>Disponibilidade física não informada.</p>}
        {leaf.operational_status==='unknown' && <p>Funcionamento da unidade/localidade não informado.</p>}
        {selected.mode === 'building_access' && <p>A chegada será pelo acesso indicado da edificação. O mapa não confirma orientação interna até o setor.</p>}
      </div>}
    </>}
    {locality && <Button type="button" variant="ghost" onClick={clearPlace}>Cancelar escolha da localidade de {label.toLowerCase()}</Button>}
  </fieldset>;
}

export function LocalityPoints({m,initial = {}}: {m: Manifest; initial?: JourneyLocalities & {origin?: string;destination?: string}}) {
  const [origin,setOrigin] = useState(()=>restoreChoice(m,false,initial)), [destination,setDestination] = useState(()=>restoreChoice(m,true,initial));
  const navigate = useNavigate();
  const places: JourneyLocalities={originLocality:effectiveLocality(m,origin),destinationLocality:effectiveLocality(m,destination),...(origin.unitId ? {originParentLocality:origin.rootId} : {}),...(destination.unitId ? {destinationParentLocality:destination.rootId} : {})};
  const valid=validPair(m,origin.poiId,destination.poiId) && journeyLocalitiesAllowed(m,origin.poiId,destination.poiId,places);
  return <form className="space-y-5" onSubmit={e => { e.preventDefault(); if (valid) void navigate({to:'/rotas',search:{origin:origin.poiId,destination:destination.poiId,...places}}); }}>
    <p>Escolha a localidade, a unidade vinculada quando houver, e depois o acesso. Os acessos principais aparecem primeiro; essa prioridade não certifica acessibilidade. As rotas disponíveis serão verificadas na próxima etapa.</p>
    <PlaceField m={m} destination={false} choice={origin} onChange={setOrigin}/>
    <PlaceField m={m} destination choice={destination} onChange={setDestination}/>
    {origin.poiId && origin.poiId === destination.poiId && <p role="status">Origem e destino usam o mesmo acesso. Escolha acessos diferentes.</p>}
    <Button type="submit" className="w-full" disabled={!valid}>Escolher trajeto</Button>
  </form>;
}
