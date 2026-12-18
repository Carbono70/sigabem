import type { Manifest } from '@/lib/package/schema';
import { accessChoices, localityLabel, type JourneyLocalities } from '@/lib/package/localities';

/** Display only declared relationships; never infer a locality from a door's name. */
export function LocalityJourney({m,origin,destination,places}: {m:Manifest;origin:string;destination:string;places:JourneyLocalities}) {
  if (!m.locality_navigation) return null;
  return <section aria-label="Localidades e acessos" className="space-y-2">{([
    ['Origem',places.originLocality,origin,false],['Destino',places.destinationLocality,destination,true],
  ] as const).map(([label,id,poiId,dest])=> {
    if (!id) return null;
    const locality = m.locality_navigation!.localities.find(l=>l.id===id);
    const parentId=dest ? places.destinationParentLocality : places.originParentLocality;
    const parent=m.locality_navigation!.localities.find(l=>l.id===parentId);
    const service = accessChoices(m,id,dest).find(a=>a.poi_id===poiId);
    if (!locality || !service) return <p key={label}>Associação de {label.toLowerCase()} inválida. Selecione novamente.</p>;
    return <div key={label}><p>{label}: {parent ? `${localityLabel(parent)}. Unidade: ` : ''}{localityLabel(locality)}. Acesso: {service.poi.name}.</p>
      {locality.description && <p>{locality.description}</p>}
      {locality.operational_status === 'unknown' && <p>Funcionamento da localidade não informado.</p>}
      {service.access.availability === 'unknown' && <p>Disponibilidade física do acesso não informada.</p>}
      {service.access.conditions.length ? <ul>{service.access.conditions.map((c,i)=><li key={i}>{c}</li>)}</ul> : <p>Condições do acesso não informadas; a acessibilidade não está confirmada.</p>}
      {service.mode === 'building_access' && <p>A chegada é ao acesso atendente da edificação. Não confirma orientação interna até o setor.</p>}
    </div>;
  })}</section>;
}
