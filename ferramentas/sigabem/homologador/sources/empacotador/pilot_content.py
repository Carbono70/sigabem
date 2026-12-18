"""Shared local editorial library. Geometry-derived commands remain rehearsal drafts."""
import json

EXPECTED = [143,141,140,139,113,114,115,116,130,131,132,133,417,138]
FAREWELL = 'Obrigado pela companhia. Siga Bem.'

def content(snapshot):
    names = {p['id']: p['name'] for p in snapshot['pois']}
    a, b = names['A'], names['B']
    sections = [
        ('Saída da '+a, [143,141,140,139,113], f'Comece na {a}, voltado para o caminho externo. Na primeira bifurcação em T, siga à direita. Acompanhe as curvas à esquerda e à direita. Na bifurcação em T seguinte, siga em frente até a próxima bifurcação em T. Me avise quando chegar lá.'),
        ('Caminho até a rampa', [114,115,116], 'Na bifurcação em T, siga à esquerda. Acompanhe o caminho até a bifurcação em Y, antes da rampa. Me avise quando chegar lá.'),
        ('Rampa e curvas', [130,131,132], 'Na bifurcação em Y, siga à esquerda e desça a rampa. Depois, acompanhe a curva à esquerda e a curva à direita, até o final desta última. Me avise quando chegar lá.'),
        ('Aproximação da '+b, [133,417], 'Acompanhe a curva à esquerda e depois a curva à direita, até a bifurcação em T. Me avise quando chegar lá.'),
        ('Chegada à '+b, [138], f'Na bifurcação em T, siga à esquerda até a {b}. Me avise quando chegar lá.'),
    ]
    commands = [
        f'Na {a}, voltado para o caminho externo, siga em frente até a primeira bifurcação em T.',
        'Na bifurcação em T, siga à direita até a curva à esquerda.',
        'Acompanhe a curva à esquerda até a próxima curva, à direita.',
        'Acompanhe a curva à direita até a bifurcação em T.',
        'Na bifurcação em T, siga em frente até a próxima bifurcação em T.',
        'Na bifurcação em T, siga à esquerda até a próxima curva à esquerda.',
        'Acompanhe a curva à esquerda até a mudança suave de direção à direita.',
        'Acompanhe a mudança suave de direção à direita até a bifurcação em Y, antes da rampa.',
        'Na bifurcação em Y, siga à esquerda e desça a rampa até o final.',
        'Depois da rampa, acompanhe a curva à esquerda até a curva à direita.',
        'Acompanhe a curva à direita até o final desta curva.',
        'Acompanhe a curva à esquerda até a próxima curva, à direita.',
        'Acompanhe a curva à direita até a bifurcação em T.',
        f'Na bifurcação em T, siga à esquerda até a {b}.',
    ]
    overview = f'Da {a} à {b}, pelo piso tátil. Cerca de 142 metros, com uma rampa de descida e cinco trechos. É o mais curto dos três caminhos disponíveis.'
    items = [
        ('apresentacao', 'Sobre este teste', f'Teste da {a} à {b}. As direções foram inferidas do mapa e precisam de conferência no local.'),
        ('visao-geral','Conhecer o trajeto',overview),
        *[(f'trecho-{i}',f'{i}. {title}',text) for i,(title,_,text) in enumerate(sections,1)],
        ('despedida','Ao finalizar, opcionalmente',FAREWELL),
    ]
    return {'sections':sections,'segments':dict(zip(EXPECTED,commands)),'items':items,'overview':overview}

def write_poi_library(snapshot, path):
    # Names/descriptions are always refreshed from the map, never invented from geometry.
    library = {'source_revision':snapshot['revision'],'source':'data/project.sqlite3',
        'description_policy':'Descrição física ausente permanece não informada; completar no mapa após observação.',
        'items':[{'id':p['source_id'],'app_id':p['id'],'name':p['name'],
                  'description':p.get('description'),
                  'description_status':'from_map' if p.get('description') else 'not_provided'} for p in snapshot['pois']]}
    path.write_text(json.dumps(library,ensure_ascii=False,indent=2),encoding='utf-8')
