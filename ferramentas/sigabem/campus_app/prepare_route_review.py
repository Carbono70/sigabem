"""Produce a local editorial review, never executable navigation instructions."""
import hashlib,html,json,math,sqlite3
from datetime import datetime,timezone
from pathlib import Path
from compile_map import read_snapshot,compile_snapshot

BASE=Path(__file__).resolve().parent
OUT=BASE/'build/route-review-ab'
def esc(v): return html.escape(str(v))
def main():
    snapshot=read_snapshot(BASE.parent/'data/project.sqlite3')
    package,_=compile_snapshot(snapshot)
    route=next(r for r in package['routes'] if r['id']=='A-B-1')
    edges={s['id']:s for s in package['segments']}
    ordered=[];node=next(p['source_node_id'] for p in snapshot['pois'] if p['id']=='A')
    for sid in route['segment_ids']:
        s=edges[sid];forward=s['nodeA']==node
        assert forward or s['nodeB']==node, 'Disconnected route'
        points=s['geometry']['coordinates'][::1 if forward else -1]
        end=s['nodeB'] if forward else s['nodeA']
        ordered.append({'id':sid,'number':s['number'],'from':node,'to':end,'direction':'A→B' if forward else 'B→A','points':points,'length_m':s['length_m'],'ramp':s.get('rampa'),'condition':s.get('estado')})
        node=end
    assert node==next(p['source_node_id'] for p in snapshot['pois'] if p['id']=='B')
    with sqlite3.connect((BASE.parent/'data/project.sqlite3').resolve().as_uri()+'?mode=ro',uri=True) as db:
        db.execute('PRAGMA query_only=ON');db.execute('BEGIN')
        rev=db.execute('select revision from project').fetchone()[0]
        records=[{'id':i,'layer':l,'data':json.loads(d)} for i,l,d in db.execute("select id,layer_id,data from entities where deleted=0 and kind='feature'")]
    assert rev==snapshot['revision'], 'Map changed during preparation; rerun'
    bynode={}
    for item in records:
        d=item['data'];nid=d.get('junction_node_id')
        if nid: bynode.setdefault(nid,[]).append({'id':item['id'],'name':d.get('name'),'layer':item['layer']})
    # These are editorial groups for this exact pilot, not automatically approved reusable sections.
    groups=[[143,141,140,139],[113,114,115,116],[130],[131,132,133,417],[138]]
    assert [n for g in groups for n in g]==route['segment_numbers'], 'Route changed: review grouping first'
    sections=[]
    for i,g in enumerate(groups,1):
        selected=[s for s in ordered if s['number'] in g]
        sections.append({'id':f'T{i}','segment_ids':[s['id'] for s in selected],'segment_numbers':g,'estimated_length_m':round(sum(s['length_m'] for s in selected),1),'status':'editorial_proposal'})
    events=[];cumulative=0
    nodes=[ordered[0]['from']]+[s['to'] for s in ordered]
    for i,nid in enumerate(nodes):
        if i:cumulative+=ordered[i-1]['length_m']
        alerts=bynode.get(nid,[])
        if i not in [0,len(ordered)] and not alerts:continue
        before=ordered[i-1]['number'] if i else None
        after=ordered[i]['number'] if i<len(ordered) else None
        events.append({'id':f'P{len(events):02}','node_id':nid,'position_m_estimated':round(cumulative,1),'incoming_segment':before,'outgoing_segment':after,'mapped_alerts':alerts,'coordinate':ordered[i]['points'][0] if i<len(ordered) else ordered[-1]['points'][-1],'role':'departure' if i==0 else 'arrival' if i==len(ordered) else 'junction','review_status':'pending'})
    fingerprint=hashlib.sha256(json.dumps(ordered,sort_keys=True).encode()).hexdigest()
    data={'format':'campus-route-editorial-review','schema_version':1,'source_revision':rev,'source_database':'data/project.sqlite3 (read-only transaction)','route_id':route['id'],'route_fingerprint':fingerprint,'generated_at':datetime.now(timezone.utc).isoformat(),'status':'draft','navigation_approved':False,'eligible':False,'estimated_distance_m':route['distance_m'],'estimated_time_minutes':None,'sections':sections,'oriented_segments':ordered,'review_points':events,'source_pois':snapshot['pois'][:2]}
    OUT.mkdir(parents=True,exist_ok=True);(OUT/'roteiro-ab-rascunho.json').write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8')
    points=[p for s in ordered for p in s['points']];lat=sum(p[1] for p in points)/len(points)
    def xy(p):return (p[0]*111195*math.cos(math.radians(lat)),-p[1]*111195)
    coords=[xy(p) for p in points];xmin=min(x for x,y in coords)-12;ymin=min(y for x,y in coords)-12
    width=max(x for x,y in coords)-xmin+12;height=max(y for x,y in coords)-ymin+12
    def coord(p):x,y=xy(p);return f'{x-xmin:.3f},{y-ymin:.3f}'
    svg=f'<svg xmlns="http://www.w3.org/2000/svg" role="img" aria-labelledby="map-title map-desc" viewBox="0 0 {width:.3f} {height:.3f}"><title id="map-title">Percurso A para B, alternativa 1</title><desc id="map-desc">Desenho do mapa, com segmentos e pontos de revisão. A lista textual a seguir contém os mesmos identificadores. Não é guia de caminhada.</desc><defs><marker id="arrow" markerWidth="5" markerHeight="5" refX="4" refY="2.5" orient="auto"><path d="M0,0 L5,2.5 L0,5" fill="none" stroke="#075e53" stroke-width="1"/></marker></defs>'
    for s in snapshot['segments']:
        svg+=f'<polyline points="{" ".join(coord(p) for p in s["geometry"]["coordinates"])}" fill="none" stroke="#c8cfcc" stroke-width=".4"/>'
    for s in ordered:
        svg+=f'<polyline points="{" ".join(coord(p) for p in s["points"])}" fill="none" stroke="#075e53" stroke-width=".7" marker-end="url(#arrow)"/>'
        a,b=xy(s['points'][0]),xy(s['points'][-1]);x,y=(a[0]+b[0])/2,(a[1]+b[1])/2
        # Very short segments are identified in the textual review to avoid crowded labels.
        if s['length_m']>5:
            svg+=f'<text x="{x-xmin+1:.3f}" y="{y-ymin-1:.3f}" font-size="2.3" fill="#075e53" stroke="white" stroke-width=".7" paint-order="stroke">{s["number"]}</text>'
    offsets=[(-1,6),(-8,0),(-6,6),(2,-5),(-2,6),(2,6),(3,3),(0,-5),(-2,6),(-3,-8),(-12,-3),(-15,4),(-7,11)]
    for e in events:
        x,y=xy(e['coordinate']);x-=xmin;y-=ymin
        dx,dy=offsets[int(e['id'][1:])];tx,ty=x+dx,y+dy
        label=e['id']+(' · A' if e['role']=='departure' else ' · B' if e['role']=='arrival' else '')
        svg+=f'<path d="M{x:.3f},{y:.3f} L{tx+2:.3f},{ty-1:.3f}" stroke="#a44d16" stroke-width=".25"/><circle cx="{x:.3f}" cy="{y:.3f}" r="1" fill="#a44d16"/><text x="{tx:.3f}" y="{ty:.3f}" font-size="2.7" font-weight="bold" fill="#873b0d" stroke="white" stroke-width=".8" paint-order="stroke">{label}</text>'
    svg+='</svg>';(OUT/'mapa-revisao-ab.svg').write_text(svg,encoding='utf-8')
    def field(id,label,kind='textarea'):
        if kind=='status': control=f'<select data-answer="{id}" id="{id}"><option value="pending">Ainda não conferido</option><option value="matches">Confere com o local</option><option value="correction">Precisa de correção</option><option value="unknown">Não foi possível verificar</option></select>'
        else: control=f'<textarea data-answer="{id}" id="{id}" rows="3"></textarea>'
        return f'<label for="{id}">{esc(label)}</label>'+control
    sectionhtml=''
    descriptions=['Saída do A até a junção entre 139 e 113','Continuação até o início cadastrado da rampa 130','Passagem pela rampa 130','Após a rampa até a junção de acesso ao B','Acesso final à entrada do B']
    for sec,title in zip(sections,descriptions):
        sectionhtml+=f'<tr><td>{sec["id"]}</td><td>{title}</td><td>{", ".join(map(str,sec["segment_numbers"]))}</td><td>{sec["estimated_length_m"]:.1f} m</td></tr>'
    cards=''
    for e in events:
        start=e['role']=='departure';end=e['role']=='arrival';id=e['id']
        title='Saída do Bloco A' if start else 'Chegada ao Bloco B' if end else f'Segmento {e["incoming_segment"]} → {e["outgoing_segment"]}'
        mapped=', '.join(a['name'] or a['id'] for a in e['mapped_alerts']) or 'Sem alerta vinculado'
        question='Qual é a posição exata de partida, como reconhecer esse ponto sem visão e para onde a pessoa deve estar voltada?' if start else 'Como reconhecer a entrada do B sem visão? Onde exatamente o trajeto deve terminar?' if end else 'Vindo pelo segmento anterior, o que a pessoa percebe neste ponto e qual ação a conduz ao segmento seguinte?'
        draft='No ponto de partida do Bloco A, posicione-se [posição e alinhamento confirmados]. Siga pelo piso tátil até [primeira referência confirmada].' if start else 'Ao reconhecer [referência confirmada da entrada], você chegou ao Bloco B. Confirme a chegada quando estiver [posição final confirmada].' if end else 'Ao reconhecer [referência confirmada], [ação confirmada para continuar pelo percurso].'
        cards+=f'<article><h3>{id} · {title}</h3><p><b>No mapa:</b> {esc(mapped)}. Posição acumulada aproximada: {e["position_m_estimated"]:.1f} m desde a origem. Isso serve à revisão, não ao disparo automático de instruções.</p><p>{question}</p><p class="draft"><b>Texto a completar, não usar em caminhada:</b> {esc(draft)}</p>'+field(id+'-status','Resultado da conferência','status')+field(id+'-reference','Referência reconhecível sem visão e condições observadas')+field(id+'-action','Posição / ação correta e texto sugerido')+field(id+'-evidence','Como foi conferido? Data, observação no local e identificação de eventual foto, sem anexar dados pessoais')+'</article>'
    page=f'''<!doctype html><html lang="pt-BR"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Revisão do primeiro trajeto A → B</title><style>
body{{font:19px/1.55 system-ui;color:#153d39;background:#f5f5ef;max-width:1040px;margin:32px auto;padding:0 20px}}h1,h2,h3{{line-height:1.25}}article,.box{{background:white;border:1px solid #bacbc5;border-radius:10px;padding:20px;margin:20px 0;break-inside:avoid}}label{{display:block;font-weight:650;margin-top:18px}}textarea,select,input,button{{font:inherit;max-width:100%;box-sizing:border-box}}textarea,select{{width:100%;padding:10px;border:1px solid #53736b;border-radius:5px}}button{{min-height:48px;padding:10px 18px;border:2px solid #075e53;background:white;color:#075e53;border-radius:6px;cursor:pointer;margin:4px}}button.primary{{background:#075e53;color:white}}:focus-visible{{outline:3px solid #205ce1;outline-offset:3px}}table{{width:100%;border-collapse:collapse;background:white}}td,th{{padding:10px;border:1px solid #b6c4bf;text-align:left}}.table{{overflow:auto}}.draft{{border-left:4px solid #b5671e;padding-left:14px}}svg{{width:100%;max-height:650px;background:#fff}}.note{{color:#67401f}}details{{margin:20px 0}}@media print{{body{{background:white;font-size:12pt;margin:0;max-width:none}}.tools{{display:none}}textarea{{min-height:70px}}h2{{break-after:avoid}}article{{break-inside:avoid}}svg{{max-height:350px}}}}
</style><h1>Primeiro trajeto: Bloco A → Bloco B</h1><p><b>Ficha de revisão · alternativa 1 · revisão {rev}</b></p><div class="box"><p>Escolha para o piloto: o caminho mais curto entre os candidatos calculados, aproximadamente <b>{route["distance_m"]:.0f} m</b>. Isso não o classifica como o mais acessível. Há uma rampa cadastrada, no segmento 130. O estado dos 14 segmentos consta como “Não avaliado”.</p><p>O mapa já conecta as entradas à rede tátil. Agora precisamos confirmar referências reconhecíveis, o alinhamento inicial e o texto das orientações. A marcação de junções no mapa não comprova, por si só, que o alerta tátil está instalado e reconhecível no local.</p><p class="note"><b>Rascunho editorial.</b> Preencher ou salvar esta ficha não libera trajetos no aplicativo. Não foram geradas instruções executáveis nem novos áudios.</p></div>
<h2>Como revisar</h2><ol><li>Confira o ponto de saída e o alinhamento inicial.</li><li>Percorra o caminho com acompanhamento apropriado, registrando referências, decisões, interrupções e condições.</li><li>Preencha os pontos abaixo e a rampa; pode deixar dúvidas em aberto.</li><li>Salve as respostas em arquivo e traga o arquivo a este chat para consolidarmos o roteiro.</li></ol><p>Os pontos P00… são itens de revisão, não checkpoints obrigatórios. Os trechos T1…T5 são uma proposta de organização, que poderá mudar depois da conferência. Não é necessário medir tudo em metros.</p>
<div class="tools box"><button class="primary" id="save">Salvar respostas em arquivo</button><button id="local">Guardar neste navegador</button><button id="print">Imprimir ficha</button><label for="restore">Reabrir respostas salvas</label><input id="restore" type="file" accept="application/json,.json"><p id="feedback" role="status">Preenchimento local, sem envio pela internet. Exporte um arquivo antes de fechar.</p></div>
<h2>Dados da revisão</h2>{field('reviewer','Responsável pela revisão (nome ou identificação da equipe)')}{field('review-date','Data e condições da visita')}
<h2>Descrição geral proposta</h2><p class="draft">“Este trajeto liga a entrada do Bloco A à entrada do Bloco B pela rede tátil cadastrada. A extensão estimada pelo desenho é de aproximadamente 142 metros. O percurso inclui uma rampa. Antes de começar, confira a posição de partida e a orientação inicial.”</p><p>Confirmar a continuidade e as condições antes de adotar esse texto. Não há tempo estimado.</p>
<h2>Trechos propostos</h2><div class="table"><table><thead><tr><th>Trecho</th><th>Descrição para revisão</th><th>Segmentos do mapa</th><th>Extensão estimada</th></tr></thead><tbody>{sectionhtml}</tbody></table></div><p>Distâncias calculadas das polilinhas pelo compilador local. Não são medidas de campo; arredondamentos podem causar pequena diferença na soma.</p>
<h2>Mapa de conferência</h2>{svg}<p>Verde: percurso; cinza: contexto da rede tátil; setas: sentido A → B; números verdes: segmentos; códigos marrons: pontos abaixo. Use os identificadores no editor para conferir detalhes.</p>
<h2>Pontos para conferir</h2>{cards}
<article><h2>Rampa do segmento 130</h2><p>O cadastro indica rampa e piso tátil direcional; o estado consta como “Não avaliado”. Não foram inferidos inclinação medida, corrimão ou segurança.</p>{field('ramp-status','Resultado da conferência da rampa','status')}{field('ramp-direction','No sentido A → B, a pessoa sobe ou desce? Há mudanças ao longo da rampa?')}{field('ramp-conditions','Como reconhecer início e fim? O piso tátil é contínuo? Há obstáculos, danos, corrimão ou outra referência utilizável?')}{field('ramp-wording','Que orientação curta descreve corretamente essa passagem?')}</article>
<article><h2>Revisão do trajeto completo</h2>{field('continuity','Há alguma interrupção, travessia, obstáculo, portão, horário ou condição que exija mudar o percurso?')}{field('grouping','A divisão em cinco trechos faz sentido? Quais referências deveriam marcar o fim de cada trecho?')}{field('overall','Correções e dúvidas que ainda precisam ser resolvidas')}</article>
<details><summary>Rastreabilidade técnica</summary><p>Fonte: data/project.sqlite3, lida em transação somente leitura; revisão {rev}. Percurso {route["id"]}. Sequência: {" → ".join(map(str,route["segment_numbers"]))}. Alertas vinculados por junction_node_id. Nenhuma conexão foi criada por proximidade nesta ficha.</p><p>Identificador do roteiro: {fingerprint}</p><a href="roteiro-ab-rascunho.json">Baixar dados do rascunho e identificadores completos</a></details>
<script>const meta={json.dumps({'format':'campus-route-review-answers','schema_version':1,'source_revision':rev,'route_id':route['id'],'route_fingerprint':fingerprint},ensure_ascii=False)};
const key='campus-review-'+meta.route_fingerprint;const fields=[...document.querySelectorAll('[data-answer]')];const msg=t=>document.getElementById('feedback').textContent=t;
function payload(){{return {{...meta,saved_at:new Date().toISOString(),navigation_approved:false,answers:Object.fromEntries(fields.map(e=>[e.dataset.answer,e.value]))}}}}
function apply(data){{if(data.format!==meta.format||data.schema_version!==1||data.source_revision!==meta.source_revision||data.route_fingerprint!==meta.route_fingerprint||!data.answers||typeof data.answers!=='object'||Array.isArray(data.answers))throw Error('Arquivo pertence a outro roteiro/revisão ou tem formato inválido.');for(const e of fields){{const v=data.answers[e.dataset.answer];if(v!==undefined&&(typeof v!=='string'||(e.tagName==='SELECT'&&![...e.options].some(o=>o.value===v))))throw Error('Resposta inválida.');}}for(const e of fields)e.value=data.answers[e.dataset.answer]??(e.tagName==='SELECT'?'pending':'');}}
document.getElementById('save').onclick=()=>{{const blob=new Blob([JSON.stringify(payload(),null,2)],{{type:'application/json'}});const url=URL.createObjectURL(blob);const a=document.createElement('a');a.href=url;a.download='respostas-revisao-A-B-r'+meta.source_revision+'.json';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);msg('Arquivo de respostas preparado. Nenhuma aprovação de navegação foi alterada.');}};
document.getElementById('local').onclick=()=>{{try{{localStorage.setItem(key,JSON.stringify(payload()));msg('Respostas guardadas neste navegador. Exporte também um arquivo para compartilhar ou ter uma cópia.');}}catch{{msg('Este navegador não permitiu guardar. Use Salvar respostas em arquivo.');}}}};
document.getElementById('print').onclick=()=>window.print();document.getElementById('restore').onchange=async e=>{{try{{const f=e.target.files[0];if(!f)return;if(f.size>2*1024*1024)throw Error('Arquivo grande demais.');const data=JSON.parse(await f.text());apply(data);msg('Respostas reabertas. Revise antes de salvar.');}}catch(error){{msg('Não foi possível reabrir: '+error.message);}}finally{{e.target.value='';}}}};
try{{const saved=localStorage.getItem(key);if(saved){{apply(JSON.parse(saved));msg('Respostas recuperadas deste navegador.');}}}}catch{{msg('Sem recuperação local. Você pode reabrir um arquivo salvo.');}}
</script></html>'''
    (OUT/'index.html').write_text(page,encoding='utf-8')
    print(json.dumps({'revision':rev,'route':route['id'],'distance_m':route['distance_m'],'sections':len(sections),'review_points':len(events),'output':str(OUT/'index.html')},ensure_ascii=False))
if __name__=='__main__':main()
