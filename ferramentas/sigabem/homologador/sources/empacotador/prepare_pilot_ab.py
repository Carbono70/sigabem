"""Build an editorial audio rehearsal from the map; never approves navigation."""
import html,json,math,subprocess,sys,wave
from pathlib import Path
from compile_map import read_snapshot,compile_snapshot

BASE=Path(__file__).resolve().parent
OUT=BASE/'build/pilot-ab-v1'
from pilot_content import content, write_poi_library

SOURCES=[
 ('ABNT NBR 16537:2024, 2ª edição, 08/01/2024. Itens 6.3, 6.4, 6.5 e 7.4; pp. 11–16 e 27–30 da norma. Terminologia de encontros e mudanças de direção; sinalização em rampas. Exemplar consultado em PDF, hospedado pela Total Acessibilidade.', 'https://totalacessibilidade.com.br/wp-content/uploads/2019/04/NBR-16537-2024-NORMA-SINALIZA%C3%87%C3%83O-T%C3%81TIL-NO-PISO-TOTAL-ACESSIBILIDADE.pdf'),
 ('ABNT NBR 9050:2020, exemplar na publicação do Confea Acessibilidade: de acordo com a norma ABNT NBR 9050:2020, 2022. Itens 6.3, 6.6 e 6.9; pp. 53–54, 56–59 e 61–64 da norma. Subsídio aos atributos de rampas.', 'https://www.confea.org.br/midias/acessibilidade_abnt_2022.pdf'),
 ('IBC. Reformulação do Projeto Político-Pedagógico, 2020. Seção Conceitos básicos da Orientação e Mobilidade: pistas e pontos de referência. Consultado somente o trecho indexado na busca; a abertura integral encontrou bloqueio de acesso. Não atribuímos ao IBC a redação exata dos comandos.', 'https://www.gov.br/ibc/pt-br/centrais-de-conteudos/publicacoes/documentos-institucionais/planos-politico-pedagogicos/reformulacao_ppp_2020docx.pdf'),
 ('Conselho da Justiça Federal. Manual de Acessibilidade nas edificações da Justiça Federal, 2019, p. 36, figuras 22–23. O trecho indexado emprega bifurcação e cruzamento; PDF integral excedeu limite da ferramenta. Manual anterior à NBR 16537:2024: consultado apenas para vocabulário.', 'https://www.cjf.jus.br/publico/biblioteca/Res%20560-2019.pdf'),
 ('IBC. Rompendo barreiras: guia prático de orientação e mobilidade do Instituto Benjamin Constant. Localizado, mas conteúdo integral não consultado por bloqueio de acesso; não utilizado para fundamentar os comandos.', 'https://www.gov.br/ibc/pt-br/centrais-de-conteudos/publicacoes/revista-cientifica-2014-benjamin-constant/copy_of_livros/materiais-didaticos-1/guia-o-m_final___-1.pdf'),
 ('IBC. Deficiência visual: guia de orientações básicas. Tentativa de acesso bloqueada; não utilizado como fundamento.', 'https://www.gov.br/ibc/pt-br/assuntos/noticias/gepom-lanca-guia-sobre-abordagem-e-conducao/online_dv_guia-de-orientacoes-basicas___livreto.pdf'),
]
RAMP='''ATRIBUTOS DE RAMPA PARA O MAPA — proposta de dados, não laudo de conformidade
1. Identificador da rampa e segmentos que a compõem; nós de início e fim.
2. Sentido de subida: nó inferior e nó superior, ou sobe A→B / sobe B→A / desconhecido. O aplicativo inverte a instrução ao inverter o percurso.
3. Desnível em metros, comprimento horizontal em metros e inclinação longitudinal em porcentagem; registrar método, fonte, data e incerteza da medição. Não converter automaticamente “alto/moderado” em porcentagem.
4. Inclinação transversal e largura livre mínima, com unidade e método de obtenção.
5. Patamares inicial, final e intermediários: existência, localização, dimensões e mudanças de direção.
6. Corrimãos por lado: existência, continuidade, alturas, prolongamentos e estado; lados relativos à orientação canônica A→B do segmento, não ao observador.
7. Guarda-corpo e guia de balizamento por lado, com estado de conservação.
8. Piso tátil direcional: presença, posição e continuidade antes, durante e depois da rampa; interrupções e conexão com os caminhos.
9. Piso tátil de alerta: presença e posição no início e no fim, dimensões e afastamentos medidos. Não presumir instalação por ser exigida em norma; patamares têm regras próprias.
10. Superfície: material, regularidade, firmeza, aderência observada no seco/molhado, defeitos, drenagem e obstáculos.
11. Referências não visuais para encontrar o início e o fim; instruções por sentido, com situação editorial (rascunho/revisado/conferido).
12. Disponibilidade: livre/interditada/parcial/desconhecida; motivo, data e eventual validade.
13. Evidência e revisão: observação, medição, inferência do mapa ou convenção; responsável, data, notas e anexos opcionais. Separar revisão topológica, confirmação física e avaliação de acessibilidade.
Todos os campos devem admitir “não informado/não verificado”, sem confundir ausência de informação com “não existe”.
Já existem rampa, slope_grade e slope_direction em partes do mapa: ampliar/reutilizar os campos, evitando duplicação. Na revisão 2226, a rampa 130 tinha slope_grade=alto por convenção e sentido ausente. O usuário confirmou neste chat a descida no trajeto Bloco A → Bloco B em 03/11/2026 e está atualizando o mapa.
'''

def main():
    snap=read_snapshot(BASE.parent/'data/project.sqlite3');package,_=compile_snapshot(snap)
    TEXTS=content(snap)['items']
    route=next(r for r in package['routes'] if r['id']=='A-B-1')
    assert route['segment_numbers']==[143,141,140,139,113,114,115,116,130,131,132,133,417,138], 'Percurso mudou: revisar texto'
    edges={s['id']:s for s in snap['segments']};node=next(p['source_node_id'] for p in snap['pois'] if p['id']=='A');prior=None;turns=[]
    def vector(a,b):return ((b[0]-a[0])*math.cos(math.radians(a[1])),b[1]-a[1])
    for sid in route['segment_ids']:
        s=edges[sid];assert node in [s['nodeA'],s['nodeB']]
        points=s['geometry']['coordinates'][::1 if node==s['nodeA'] else -1];v=vector(*points[:2])
        angle=None if prior is None else math.degrees(math.atan2(prior[0]*v[1]-prior[1]*v[0],prior[0]*v[0]+prior[1]*v[1]))
        turns.append({'outgoing_segment':s['number'],'turn_degrees_positive_left':None if angle is None else round(angle,1),'incident_tactile_segments':[x['number'] for x in snap['segments'] if node in [x['nodeA'],x['nodeB']]],'basis':'inference_from_oriented_geometry','field_verified':False})
        prior=vector(*points[-2:]);node=s['nodeB'] if node==s['nodeA'] else s['nodeA']
    OUT.mkdir(parents=True,exist_ok=True)
    write_poi_library(snap, OUT / "pontos-de-interesse.json")
    catalog={'locale':'pt-BR','purpose':'Ensaio editorial local, não navegação aprovada','source_revision':snap['revision'],'route_id':route['id'],'navigation_approved':False,'eligible':False,'items':[{'id':i,'title':title,'text':t} for i,title,t in TEXTS]}
    (OUT/'textos.json').write_text(json.dumps(catalog,ensure_ascii=False,indent=2),encoding='utf-8')
    (OUT/'inferencias.json').write_text(json.dumps({'source_revision':snap['revision'],'route':route,'turns':turns,'assumptions':['Partida alinhada ao segmento 143, no sentido de saída do A; referência corporal de alinhamento não confirmada.','Piso tátil contínuo conforme atributos do mapa; instalação física não conferida.','Rampa 130: descida no trajeto Bloco A → Bloco B, conforme confirmação do usuário neste chat em 03/11/2026; atualização do cadastro está sendo feita pelo usuário.','Chegada limitada ao ponto de acesso cadastrado; porta/soleira e referência não visual não confirmadas.'],'navigation_approved':False},ensure_ascii=False,indent=2),encoding='utf-8')
    (OUT/'atributos-rampas.txt').write_text(RAMP,encoding='utf-8')
    (OUT/'preferencias-registradas.txt').write_text('Formulário adiado; preservar respostas existentes.\nData e condições da visita comuns ao trajeto, herdadas por todos os segmentos, com substituição opcional por segmento.\nPreferir “ao encontrar”. Comandos completos com direita, esquerda e em frente, relativos ao sentido de deslocamento.\nTestar por conversa primeiro, refinar o formulário depois. Não exigir confirmação por segmento.\n',encoding='utf-8')
    (OUT/'fontes.txt').write_text('Consulta em 03/11/2026. Fontes utilizadas e tentativas de acesso explicitadas abaixo. Resultados de busca não utilizados não fundamentam este roteiro.\n\n'+'\n\n'.join(t+'\n'+u for t,u in SOURCES),encoding='utf-8')
    (OUT/'roteiro.txt').write_text(f'Ensaio A → B — mapa revisão {snap["revision"]}; direções inferidas, sem aprovação de campo.\n\n'+'\n\n'.join(title+'\n'+t for _,title,t in TEXTS),encoding='utf-8')
    voices=[('faber','Faber · referência atual'),('dii','Dii · candidata feminina')];indices={}
    for voice,_ in voices:
        subprocess.run([sys.executable,str(BASE/'generate_audio.py'),'--input',str(OUT/'textos.json'),'--model',str(BASE/f'models/pt_BR-{voice}-medium.onnx'),'--out',str(OUT/voice)],check=True)
        indices[voice]={i['id']:i for i in json.loads((OUT/voice/'index.json').read_text(encoding='utf-8'))}
    cards=[]
    for id,title,text in TEXTS:
        players=''
        for voice,label in voices:
            src=voice+'/'+Path(indices[voice][id]['path']).name
            players+=f'<p>{label}</p><audio controls preload="none" aria-label="{html.escape(title+", "+label)}" src="{src}"></audio>'
        cards.append(f'<article><h2>{html.escape(title)}</h2><p>{html.escape(text)}</p>{players}</article>')
    page='''<!doctype html><html lang="pt-BR"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Ensaio A → B · SigaBem</title><style>body{font:20px/1.6 system-ui;background:#f5f5ef;color:#153d39;margin:auto;max-width:850px;padding:22px}h1,h2{line-height:1.25}article{background:white;border:1px solid #bdcdc5;border-radius:12px;padding:22px;margin:22px 0}audio{width:100%}a{color:#075e53}:focus-visible{outline:3px solid #164ee0;outline-offset:4px}.note{border-left:5px solid #a44d16;padding:15px;background:#fff}button{font:inherit;min-height:48px;padding:10px}</style><main><h1>Ensaio de roteiro A → B</h1>'''+f'<p>Mapa revisão {snap["revision"]} · cerca de 142 m estimados · cinco trechos.</p>'+'''<p class="note">Direções inferidas do mapa para teste de escuta e ensaio acompanhado. A descida da rampa no sentido Bloco A → Bloco B foi confirmada pelo usuário. Referências físicas, alinhamento inicial e chegada ainda precisam de conferência. Avanço manual; esta página não detecta sua posição e não libera o trajeto no aplicativo.</p><p>Ouça uma voz de cada vez. Faber continua como referência; Dii é uma candidata feminina. A divisão em cinco trechos é editorial e pode ser ajustada nesta conversa.</p><button type="button" onclick="document.querySelectorAll('audio').forEach(a=>a.pause())">Pausar áudio</button>'''+''.join(cards)+'''<h2>Materiais do teste</h2><p><a href="roteiro.txt">Roteiro em texto</a> · <a href="pontos-de-interesse.json">Biblioteca dos pontos de interesse</a> · <a href="atributos-rampas.txt">Atributos de rampas para o mapa</a> · <a href="inferencias.json">Inferências e hipóteses</a> · <a href="fontes.txt">Fontes e limitações de acesso</a></p><p>Síntese local com Piper. Dii: TigreGotico Lda / OpenVoiceOS, CC BY-NC-ND 4.0, uso não comercial com atribuição. <a href="https://huggingface.co/OpenVoiceOS/pipertts_pt-BR_dii">Ficha da voz Dii</a>. Sem envio dos textos a serviço de voz.</p></main><script>document.querySelectorAll('audio').forEach(a=>a.addEventListener('play',()=>document.querySelectorAll('audio').forEach(b=>{if(a!==b)b.pause()})));</script></html>'''
    (OUT/'index.html').write_text(page,encoding='utf-8')
    print(json.dumps({'output':str(OUT/'index.html'),'revision':snap['revision'],'audio_count':len(TEXTS)*len(voices),'navigation_approved':False},ensure_ascii=False))

if __name__=='__main__':main()
