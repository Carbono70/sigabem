import { useId, useRef, useState } from 'react';
import { useNavigate } from '@tanstack/react-router';
import type { Manifest } from '@/lib/package/schema';
import { accessChoices, journeyLocalitiesAllowed, localityContextAllowed, localityLabel, topLevelChoices, unitChoices, unitGroup, type JourneyLocalities } from '@/lib/package/localities';
import { validPair } from '@/lib/prototype';
import { Button } from './ui/button';
import {accessChoiceErrors,accessChoiceGroup,contextualCombinations} from '@/lib/package/access-choices';
import {evaluateAccessCombinations,DEFAULT_ROUTE_PREFERENCES,type RoutePreferences} from '@/lib/route-preferences';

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
function resolvedAccess(m: Manifest, destination: boolean, choice: Choice) {
  const leafId=effectiveLocality(m,choice);
  if (!leafId) return undefined;
  const enabled=accessChoices(m,leafId,destination).filter(a=>a.enabled);
  return enabled.length===1 ? enabled[0] : enabled.find(a=>a.poi_id===choice.poiId);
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
  const enabledAccesses=accesses.filter(a=>a.enabled);
  const selected = enabledAccesses.length===1 ? enabledAccesses[0] : enabledAccesses.find(a=>a.poi_id===choice.poiId);
  const label = destination ? 'Destino' : 'Origem';
  const priorities = { primary: 'principal', secondary: 'secundário' };
  const clearUnit=() => {onChange({...choice,unitId:'',poiId:'',generic:false});unitSelect.current?.focus();};
  const clearPlace=() => {onChange(emptyChoice());placeSelect.current?.focus();};
  return <fieldset className="space-y-3"><legend className="text-xl font-bold">{label}</legend>
    <label htmlFor={`${id}-place`}>Localidade</label>
    <select ref={placeSelect} id={`${id}-place`} value={choice.rootId} onChange={e => onChange({...emptyChoice(),rootId:e.target.value})}>
      <option value="">Escolha a localidade de {label.toLowerCase()}</option>
      {places.map(l => <option key={l.id} value={l.id}>{localityLabel(m,l)}</option>)}
    </select>
    {!places.length && <p role="status">Nenhuma localidade foi disponibilizada para origem e destino neste mapa.</p>}
    {locality?.description && <p>{locality.description}</p>}
    {group && <div className="space-y-2">
      {units.length ? <><label htmlFor={`${id}-unit`}>Qual unidade de {locality!.name}?</label>
        <p id={`${id}-unit-hint`}>Escolha uma unidade, mesmo quando houver apenas uma opção. Depois você verá o acesso que a atende.</p>
        <select ref={unitSelect} id={`${id}-unit`} aria-describedby={`${id}-unit-hint`} value={choice.unitId} onChange={e=>onChange({...choice,unitId:e.target.value,poiId:'',generic:false})}>
          <option value="">Escolha a unidade</option>
          {units.map(u=><option key={u.id} value={u.id}>{localityLabel(m,u)}</option>)}
        </select></> : <p role="status">Nenhuma unidade elegível com acesso habilitado foi informada para {locality!.name}.</p>}
      {choice.unitId && leaf?.description && <p>{leaf.description}</p>}
      {group.allow_parent_access && !choice.generic && <Button type="button" variant="outline" onClick={()=>onChange({...choice,unitId:'',poiId:'',generic:true})}>Escolher acesso de {locality!.name} sem selecionar unidade</Button>}
      {!group.allow_parent_access && !units.length && <p>Não há chegada genérica liberada. Escolha outra localidade.</p>}
      {(choice.unitId || choice.generic) && units.length > 0 && <Button type="button" variant="outline" onClick={clearUnit}>Voltar à escolha da unidade</Button>}
    </div>}
    {leaf && <>{m.producer_access_choices ? <p>Os acessos serão comparados depois da escolha das duas localidades.</p> : enabledAccesses.length > 1 ? <><label htmlFor={`${id}-access`}>Acesso de {label.toLowerCase()} para {leaf.name}</label>
      <select id={`${id}-access`} value={choice.poiId} onChange={e=>onChange({...choice,poiId:enabledAccesses.some(a=>a.poi_id===e.target.value) ? e.target.value : ''})}>
        <option value="">Escolha o acesso</option>
        {enabledAccesses.map(a => <option key={a.poi_id} value={a.poi_id}>{a.poi.name}{a.priority!=='unknown' ? ` — ${priorities[a.priority]}` : ''}</option>)}
      </select></> : enabledAccesses.length===0 ? <p role="status">Nenhum acesso habilitado informado para esta localidade.</p> : null}
      {!m.producer_access_choices && selected && <div role="status" className="space-y-2">
        {enabledAccesses.length===1 && <p><strong>Acesso de {label.toLowerCase()} para {leaf.name}:</strong> {selected.poi.name}{selected.priority!=='unknown' ? ` — ${priorities[selected.priority]}` : ''}</p>}
        {selected.poi.description && <p>{selected.poi.description}</p>}
        {selected.access.conditions.length>0 && <ul>{selected.access.conditions.map((c,i) => <li key={i}>{c}</li>)}</ul>}
        {selected.mode === 'building_access' && <p>A chegada será pelo acesso indicado da edificação. O mapa não confirma orientação interna até o setor.</p>}
      </div>}
    </>}
    {locality && <Button type="button" variant="ghost" onClick={clearPlace}>Cancelar escolha da localidade de {label.toLowerCase()}</Button>}
  </fieldset>;
}

export function LocalityPoints({m,initial = {},preferences=DEFAULT_ROUTE_PREFERENCES}: {m: Manifest; initial?: JourneyLocalities & {origin?: string;destination?: string};preferences?:RoutePreferences}) {
  const [origin,setOrigin] = useState(()=>restoreChoice(m,false,initial)), [destination,setDestination] = useState(()=>restoreChoice(m,true,initial));
  const navigate = useNavigate();
  const originPoiId=resolvedAccess(m,false,origin)?.poi_id??'',destinationPoiId=resolvedAccess(m,true,destination)?.poi_id??'';
  const places: JourneyLocalities={originLocality:effectiveLocality(m,origin),destinationLocality:effectiveLocality(m,destination),...(origin.unitId ? {originParentLocality:origin.rootId} : {}),...(destination.unitId ? {destinationParentLocality:destination.rootId} : {})};
  const group=accessChoiceGroup(m,places);
  const nativeCombinations=contextualCombinations(m,places);
  const options=group?evaluateAccessCombinations(m,{...group,combinations:nativeCombinations},preferences):[];
  const offered=m.producer_access_choices?.policy==='best_ranked_access'?options.slice(0,1):options;
  const contractErrors=accessChoiceErrors(m);
  const valid=validPair(m,originPoiId,destinationPoiId) && journeyLocalitiesAllowed(m,originPoiId,destinationPoiId,places);
  return <form className="space-y-5" onSubmit={e => { e.preventDefault(); if (!m.producer_access_choices && valid) void navigate({to:'/rotas',search:{origin:originPoiId,destination:destinationPoiId,...places}}); }}>
    <p>{m.producer_access_choices?'Escolha as localidades e as unidades vinculadas. Depois compare os acessos para o percurso completo. Suas exigências e prioridades serão verificadas antes da escolha.':'Escolha a localidade e a unidade vinculada quando houver. Se houver mais de um acesso elegível, escolha um deles. Os acessos principais aparecem primeiro; essa prioridade não certifica acessibilidade. As rotas disponíveis serão verificadas na próxima etapa.'}</p>
    <PlaceField m={m} destination={false} choice={origin} onChange={setOrigin}/>
    <PlaceField m={m} destination choice={destination} onChange={setDestination}/>
    {originPoiId && originPoiId === destinationPoiId && <p role="status">Origem e destino usam o mesmo acesso. Escolha acessos diferentes.</p>}
    {m.producer_access_choices ? <section aria-label="Comparação dos acessos" className="space-y-4">
      {contractErrors.length>0?<p role="alert">Não foi possível validar a comparação dos acessos deste mapa.</p>:places.originLocality&&places.destinationLocality?<>
        <h2 className="text-xl font-bold">Acessos para este percurso</h2>
        {!group?<p role="status">O mapa não inclui comparação de acessos para estas localidades. Escolha outro par de localidades.</p>:<>
          <p>{m.producer_access_choices.policy==='best_ranked_access'?'Apresentamos a combinação mais bem classificada entre as opções que atendem às suas exigências e prioridades.':'Compare as combinações que atendem às suas exigências. A ordem considera suas prioridades e a classificação do mapa.'} A classificação não certifica segurança ou acessibilidade física.</p>
          {!options.length&&<p role="status">Nenhuma combinação disponível atende às suas exigências. Isso não significa que não exista um caminho físico. Revise suas preferências.</p>}
          {offered.map(({combination,evaluation})=><article key={combination.pair_id} className="card space-y-3">
            <h3 className="font-bold">{m.pois.find(p=>p.id===combination.origin_id)?.name} → {m.pois.find(p=>p.id===combination.destination_id)?.name}</h3>
            <p>{evaluation.route.distance_m===null?'Distância não informada':`${Math.round(evaluation.route.distance_m)} metros`}{evaluation.producerRank?` · Custo equivalente: ${Math.round(evaluation.producerRank.equivalent_m)} m`:''}</p>
            {evaluation.route.id!==combination.recommended_route_id&&<p>Uma alternativa desta combinação atende melhor às suas preferências do que o trajeto inicialmente recomendado pelo mapa.</p>}
            {[...accessChoices(m,places.originLocality!,false).filter(a=>a.poi_id===combination.origin_id),...accessChoices(m,places.destinationLocality!,true).filter(a=>a.poi_id===combination.destination_id)].map(a=><div key={a.poi_id}>{a.poi.description&&<p>{a.poi.description}</p>}{a.access.conditions.map((condition,i)=><p key={i}>{condition}</p>)}{a.mode==='building_access'&&<p>A chegada será pelo acesso indicado da edificação. O mapa não confirma orientação interna até o setor.</p>}</div>)}
            <Button type="button" onClick={()=>void navigate({to:'/rotas',search:{origin:combination.origin_id,destination:combination.destination_id,...places}})}>Comparar trajetos por estes acessos</Button>
          </article>)}
        </>}
      </>:<p>Escolha as duas localidades para comparar os acessos.</p>}
    </section>:<Button type="submit" className="w-full" disabled={!valid}>Escolher trajeto</Button>}
  </form>;
}

