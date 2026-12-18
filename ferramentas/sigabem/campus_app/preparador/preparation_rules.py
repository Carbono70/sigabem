"""Visible rule inventory plus versioned, declarative editorial additions."""
import copy
from core import require

INVENTORY=[
 ('f-e-single-step','trajetos','Preferência pelo degrau sinalizado F–E','guidance_configuration','Somente neste projeto de apoio visual, permite priorizar o segmento 47 entre F e E ao desvio sem piso tátil. Mantém o aviso de degrau e o cadastro de não acessível. Não se aplica a outras escadas nem ao apoio à mobilidade.',False),
 ('audio-sentence-reuse','audios','Clipes reutilizáveis e perfis A2/A3','audio_reuse','A2: 32 kbps; A3: 48 kbps. Ambos mono 44,1 kHz, sem alterar o ritmo. Sequências preservam transcrição, ordem e separadores; cada clipe tem hash e voz verificáveis. A escuta permanece pendente e a reprodução não confirma deslocamento.',True),
 ('actual-section-count','trajetos','Quantidade real de trechos','route_presentation_rules','Novas descrições recebem a quantidade efetiva de trechos no texto e no áudio de entrega após definir os trechos; não altera descrições históricas nem gera áudio automaticamente.',True),
 ('arrival-button','roteiros','Confirmação pelo botão de chegada','editorial_profile','Novos roteiros preservam as referências de chegada e os pontos de confirmação, sem acrescentar pedidos redundantes de confirmação ao texto. A ação permanece no aplicativo.',True),
 ('estimated-route-distance','trajetos','Apresentação da distância estimada','route_presentation_rules','Na descrição e no resumo do trajeto, arredonda para a dezena de metros mais próxima: 362,8 vira aproximadamente 360 metros; 237,8 vira aproximadamente 240 metros. Trajetos abaixo de 10 metros usam menos de 10 metros. Preserva medidas exatas do grafo, classificação das alternativas e instruções métricas dos trechos. Aplica-se a novas gerações, sem reescrever textos ou áudios existentes.',True),
 ('route-alternatives','trajetos','Quantidade de alternativas','alternatives_per_pair','Quantidade de alternativas por par de localidades.',False),
 ('metric-guidance','trajetos','Orientação por medidas','guidance_configuration','Permite propor deslocamentos sem piso tátil conforme configuração e revisões.',False),
 ('explicit-network','trajetos','Conexões explícitas','source','Não liga pontos por proximidade nem habilita acessos indisponíveis.',True),
 ('shared-access','trajetos','Acesso compartilhado','source','Atende à interconexão sem inventar trajeto entre localidades internas.',True),
 ('reuse-level','trechos','Grau de reúso e comprimentos','section_partition','Equilibra reaproveitamento e limites de comprimento.',False),
 ('mandatory-boundaries','trechos','Manobras e mudanças de condição','source','Preserva mudanças de direção, orientação, risco e chegada.',True),
 ('close-decisions','roteiros','Decisões próximas','editorial_profile','Agrupamento por distância e mensagens de confirmação.',False),
 ('merge-forward','roteiros','Continuidade em frente','editorial_profile','Agrupa comandos consecutivos sem nova informação.',False),
 ('phrasing','roteiros','Frases e termos','editorial_profile','Avisos, conectores e despedida. A confirmação de chegada fica no botão do aplicativo; frases históricas são preservadas.',False),
 ('audio-identity','audios','Reúso de gravações','voice','Exige texto, voz, modelo, ritmo, pronúncia e integridade compatíveis.',True),
 ('contract-gates','revisao','Revisões e contrato do aplicativo','source','A revisão editorial não habilita caminhada física.',True)]

def inventory():return [{'id':id,'stage':stage,'name':name,'setting':setting,'description':description,'structural':structural} for id,stage,name,setting,description,structural in INVENTORY]

def validate(rows):
    require(isinstance(rows,list) and len(rows)<=100,'Use até100 regras adicionais.')
    result=copy.deepcopy(rows);ids=set()
    for r in result:
        require(isinstance(r,dict) and isinstance(r.get('id'),str) and r['id'] not in ids,'Identidade de regra inválida.');ids.add(r['id'])
        require(isinstance(r.get('name'),str) and 0<len(r['name'].strip())<=200,'Informe o nome da regra.')
        require(r.get('condition') in ('always','stairs','ramp','non_tactile','vehicle'),'Condição inválida.')
        require(r.get('target') in ('overview','sections','instructions'),'Destino da regra inválido.')
        require(isinstance(r.get('text'),str) and 0<len(r['text'].strip())<=1000,'Informe o texto da regra.')
        require(type(r.get('enabled')) is bool and type(r.get('priority')) is int and 0<=r['priority']<=100,'Prioridade/habilitação inválida.')
    return result

def matching(p,r,target,segment_ids=None):
    edges={s['id']:s for s in p['source']['snapshot']['segments']};segments=[edges[id] for id in (segment_ids if segment_ids is not None else r['segment_ids'])]
    tests={'always':True,'stairs':any(s.get('escada') is True for s in segments),'ramp':any(s.get('rampa') is True for s in segments),'non_tactile':any(s.get('piso_tatil') is False for s in segments),'vehicle':any(s.get('rua') is True or s.get('vehicle_risk')=='present' for s in segments)}
    return [x for x in sorted(validate(p.get('preparation_rules',[])),key=lambda x:(x['priority'],x['id'])) if x['enabled'] and x['target']==target and tests[x['condition']]]

def append(p,r,target,text,segment_ids=None):return ' '.join([text]+[x['text'].strip() for x in matching(p,r,target,segment_ids)]).strip()
