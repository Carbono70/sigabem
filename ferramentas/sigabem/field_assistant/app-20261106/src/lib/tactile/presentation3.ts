import type { Status } from './sensors';
export function sensorStatus(status?: Status) {
  return status ? ({ collected: 'Coletado', unreliable: 'Leitura não confiável', denied: 'Sem permissão', not_requested: 'Não solicitado', unavailable: 'Sem leitura' } satisfies Record<Status,string>)[status] : 'Não verificado';
}
const keys: Record<string,string> = { wetness:'Umidade', condition:'Conservação', cleanliness:'Limpeza', interruptions:'Continuidade', joints:'Juntas', alert_colour:'Cor dos blocos de alerta', directional_colour:'Cor dos blocos direcionais', tile_size_source:'Origem da dimensão', tile_size_cm:'Dimensão no avanço (cm)', start_alert:'Blocos no início', end_alert:'Blocos no final', colour:'Cor registrada anteriormente' };
const values: Record<string,string> = { unknown:'Não sei informar', present:'Há blocos de alerta', absent:'Não há blocos de alerta', dry:'Seco', damp:'Úmido', wet:'Molhado', mixed:'Misto', good:'Boa', regular:'Regular', bad:'Ruim', blocked:'Obstruído', clean:'Limpo', partly_dirty:'Parcialmente sujo', very_dirty:'Muito sujo', yes:'Sim', no:'Não', irregular:'Irregulares', damaged:'Danificadas', mission:'Informada pela missão', measured:'Medida em campo', reported:'Pessoa / documento' };
export function conditionLabel(key:string,value:string) { return `${keys[key] ?? 'Registro adicional'}: ${values[value] ?? value}`; }
