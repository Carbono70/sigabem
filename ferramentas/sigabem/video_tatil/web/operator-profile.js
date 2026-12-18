// Display only: identity comes from the frozen execution, never from settings.
export function collectorLabel(evidence){const p=evidence?.operator_profile;return p?.email?`${p.name?p.name+' · ':''}${p.email}`:'Não informado (retorno legado)'}
