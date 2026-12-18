import type {GuidanceTransition} from '@/lib/package/guidance-transitions';
import {Button} from './ui/button';
export function GuidanceTransitionNotice({event,onConfirm,onListen}:{event:GuidanceTransition;onConfirm:()=>void;onListen?:()=>void}){
 const labels={leave_tactile:'Saída da referência tátil',resume_tactile:'Retomada da referência tátil',before_vehicle_zone:'Atenção antes da circulação de veículos'};
 return <section role="region" aria-label={labels[event.event_type]} className="support-band space-y-3">
  <h2 className="text-xl font-bold">{labels[event.event_type]}</h2>
  {event.vehicle_risk==='present'&&<p role="alert">Há circulação de veículos informada neste trecho. Pare antes da zona indicada e confira a orientação. O mapa não garante prioridade ou segurança.</p>}
  {event.vehicle_risk==='unknown'&&<p>Risco de veículos não informado.</p>}
  <p>Marco: {event.landmark}. Superfície: {event.surface}.</p>
  <p>{event.distance.method==='map_geometry'?'Estimativa cartográfica':'Medida de campo'}: {event.distance.meters} m; incerteza informada: {event.distance.uncertainty_m} m. Fonte: {event.distance.source}.</p>
  {event.distance.method==='map_geometry'&&<p>A estimativa cartográfica não é uma medição de campo.</p>}
  <p>{event.to_method==='metric_guidance'?'A orientação seguinte é por metros e marcos; não anuncia continuidade tátil.':'Reconheça o caminho tátil e alinhe-se conforme a instrução revisada antes de confirmar.'} A mudança de orientação não certifica acessibilidade.</p>
  {onListen&&<Button variant="outline" onClick={onListen}>Ouvir orientação da transição</Button>}
  <Button onClick={onConfirm}>{event.event_type==='resume_tactile'?'Reencontrei e me alinhei ao caminho tátil':event.event_type==='before_vehicle_zone'?'Li o alerta; decidi prosseguir':'Estou no marco indicado para mudar a orientação'}</Button>
 </section>;
}

