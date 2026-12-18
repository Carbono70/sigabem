"""Small explicit inspection profile. Observations are not ABNT certification."""
from mission_exchange import require
import math

PROFILE_VERSION = 'tactile-inspection-1.0'
CHECKS = [
    {'id':'inventory','label':'Contagem por tipo','help':'Filme a faixa; registre direcionais, alertas e partes não identificadas.'},
    {'id':'condition','label':'Conservação e interferências','help':'Registre limpeza, juntas, desgaste, obstruções, tampas e ralos, com fotos e posição.'},
    {'id':'width','label':'Largura da faixa direcional','clause':'NBR 16537:2024, 7.3.7','help':'Meça a largura em cm e confirme se é faixa de placas. Configurações de relevos avulsos exigem revisão específica.'},
    {'id':'obstacles','label':'Afastamento de obstáculos','clause':'NBR 16537:2024, 7.7.1','help':'Meça em cm da borda da faixa ao objeto mais próximo. Registre a incerteza da medição.'},
    {'id':'lrv','label':'Contraste de luminância','clause':'NBR 16537:2024, 5.6','help':'Só informar LRV obtido por método adequado; fotografia e cor não medem LRV.'},
    {'id':'special','label':'Escadas, rampas, travessias e encontros','help':'Fotografe o contexto e registre medidas e função do alerta. Avaliação técnica específica, sem aprovação automática.'},
]


def number(value, low=0, high=100000):
    return type(value) in (int,float) and math.isfinite(value) and low <= value <= high


def validate_measurements(measurements):
    require(isinstance(measurements,dict) and len(measurements) <= 50, 'Medições inválidas.')
    for key, item in measurements.items():
        require(isinstance(key,str) and len(key) <= 80 and isinstance(item,dict), 'Medição inválida.')
        require(number(item.get('value')) and number(item.get('uncertainty')), 'Toda medição precisa de valor e incerteza não negativos.')
        require(item.get('unit') in ('cm','mm','m','points','percent','degrees','people/m/min'), 'Unidade de medição inválida.')
        require(isinstance(item.get('method'),str) and 0 < len(item['method']) <= 200, 'Informe o método de medição.')


def assess(execution, mission):
    rows=[]; answers=execution['answers']; measures=execution['measurements']
    def add(key, status, explanation, clause=''):
        rows.append(dict(id=key,status=status,explanation=explanation,clause=clause))
    for key in mission['checks']:
        check = next(x for x in CHECKS if x['id']==key)
        if key in ('inventory','condition','special'):
            add(key,'inconclusive','Evidências disponíveis para conferência do coordenador; este item não tem julgamento automático.',check.get('clause',''))
            continue
        spec = {'width':('directional_width','cm',25,40), 'obstacles':('obstacle_distance','cm',60,None), 'lrv':('lrv_difference','points',30,None)}[key]
        name,unit,minimum,maximum=spec; item=measures.get(name)
        if key=='width' and answers.get('installation')!='plates':
            add(key,'inconclusive','Confirme a configuração de placas; relevos avulsos precisam de análise específica.',check['clause']);continue
        if key=='obstacles' and answers.get('obstacles')=='no':
            add(key,'not_applicable','Agente informou ausência de objetos no contexto observado; confirmar na revisão.',check['clause']);continue
        if key=='obstacles' and answers.get('obstacle_context')!='circulation':
            add(key,'inconclusive','Confirme se é circulação comum. Permanência de pessoas e contextos especiais exigem avaliação própria.',check['clause']);continue
        methods=('instrument','laboratory') if key=='lrv' else ('tape','ruler','caliper','instrument')
        if not item or item.get('unit')!=unit or item.get('method') not in methods:
            add(key,'inconclusive','Falta medição com unidade e método adequados.',check['clause']);continue
        if key=='lrv' and (item['value']>100 or answers.get('wetness') not in ('dry','wet')):
            add(key,'inconclusive','Confirme LRV entre 0 e 100 pontos e a condição seca ou molhada da medição.',check['clause']);continue
        v,u=item['value'],item['uncertainty'];lo,hi=v-u,v+u
        status='pass' if lo>=minimum and (maximum is None or hi<=maximum) else 'fail' if hi<minimum or (maximum is not None and lo>maximum) else 'inconclusive'
        add(key,status,f'Medido {v:g} ± {u:g} {unit}. Critério: mínimo {minimum:g}'+(f', máximo {maximum:g}' if maximum is not None else '')+'. Resultado limitado ao ponto e à condição medidos.',check['clause'])
    return rows
