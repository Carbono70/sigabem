import csv,json,html,io,os
from pathlib import Path
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet,ParagraphStyle
from reportlab.platypus import SimpleDocTemplate,Paragraph,Spacer,Table,TableStyle,Image,KeepTogether
from reportlab.lib.pagesizes import A4
from .video import atomic_json

KINDS=('direcional','alerta','indeterminado')


def read_review(directory):
    file=Path(directory)/'review.json'
    return json.loads(file.read_text(encoding='utf-8')) if file.exists() else {'revision':0,'blocks':{},'history':[]}


def effective(result,review):
    blocks=[]
    for block in result['blocks']:
        override=review.get('blocks',{}).get(block['id'],{})
        blocks.append({**block,'automatic_counts':block['counts'],'counts':override.get('counts',block['counts']),'reviewed':bool(override.get('reviewed',False)),'note':override.get('note','')})
    counts={k:sum(b['counts'][k] for b in blocks) for k in KINDS}
    return {**result,'blocks':blocks,'automatic_counts':result['counts'],'counts':counts,'review_revision':review['revision'],'reviewed_blocks':sum(b['reviewed'] for b in blocks),'directional_nominal_m':round(counts['direcional']*result['settings']['tile_cm']/100,2) if result['settings'].get('tile_cm') is not None else None}


def save_review(directory,result,payload):
    old=read_review(directory)
    if payload.get('revision')!=old['revision']:raise RuntimeError('A revisão mudou em outra janela. Recarregue antes de salvar.')
    incoming=payload.get('blocks')
    if not isinstance(incoming,dict):raise ValueError('Revisão inválida.')
    valid={b['id'] for b in result['blocks']};clean={}
    for key,item in incoming.items():
        if key not in valid or not isinstance(item,dict):raise ValueError('Trecho desconhecido.')
        counts=item.get('counts',{})
        if set(counts)!=set(KINDS) or any(type(n) is not int or n<0 or n>1000 for n in counts.values()):raise ValueError('Contagens devem ser inteiros entre 0 e 1000.')
        note=item.get('note','');reviewed=item.get('reviewed',False)
        if not isinstance(note,str) or len(note)>2000 or type(reviewed) is not bool:raise ValueError('Observação inválida.')
        clean[key]={'counts':counts,'note':note,'reviewed':reviewed}
    import datetime
    now=datetime.datetime.now(datetime.timezone.utc).isoformat()
    history=old['history']+[{'revision':old['revision'],'blocks':old['blocks'],'superseded_at':now}]
    new={'revision':old['revision']+1,'saved_at':now,'blocks':clean,'history':history}
    atomic_json(Path(directory)/'review.json',new)
    return new


def export_files(result,directory,review=None):
    directory=Path(directory);view=effective(result,review or read_review(directory));atomic_json(directory/'export.json',view)
    with (directory/'contagem.csv').open('w',encoding='utf-8-sig',newline='') as f:
        fields=['trecho','inicio_s','fim_s','direcional','alerta','indeterminado','revisado','observacao'];writer=csv.DictWriter(f,fields,delimiter=';');writer.writeheader()
        for b in view['blocks']:
            # Prefix formula-like notes so opening the CSV never evaluates user prose.
            note=b['note'];note="'"+note if note.lstrip().startswith(('=','+','-','@')) else note
            writer.writerow({'trecho':b['id'],'inicio_s':b['start_seconds'],'fim_s':b['end_seconds'],**b['counts'],'revisado':b['reviewed'],'observacao':note})
    return view


def render_pdf(result,directory):
    directory=Path(directory);view=export_files(result,directory);styles=getSampleStyleSheet()
    styles.add(ParagraphStyle(name='SmallLocal',fontName='Helvetica',fontSize=8,leading=11))
    styles['Normal'].fontSize=10;styles['Normal'].leading=14
    teal=colors.HexColor('#164e55');styles['Title'].textColor=teal;styles['Heading2'].textColor=teal
    def para(text,style='Normal'):return Paragraph(text,styles[style])
    story=[para('Contagem local de piso tátil','Title'),para(('Missão: <b>'+html.escape(view['settings']['mission_title']) if view['settings'].get('mission_title') else 'Segmento: <b>'+html.escape(view['settings']['segment'] or 'não informado'))+'</b>'),para(html.escape(view['video']['source_name']),'SmallLocal'),Spacer(1,14)]
    window=view.get('analysis_window')
    if window:story.append(para(f"Intervalo analisado: {window['start_ms']/1000:g} a {window['end_ms']/1000:g} segundos do vídeo original. Os tempos da tabela referem-se ao vídeo original, e a contagem abrange somente este intervalo.",'SmallLocal'))
    counts=view['counts'];story += [para(f"<b>{counts['direcional']}</b> direcionais · <b>{counts['alerta']}</b> alertas · <b>{counts['indeterminado']}</b> indeterminados"),para("Dimensão da placa pendente. Comprimento em metros não calculado." if view['directional_nominal_m'] is None else f"Extensão nominal dos direcionais: <b>{view['directional_nominal_m']:.2f} m</b>, com placas informadas de {view['settings']['tile_cm']:g} cm; sem juntas ou alertas."),Spacer(1,10)]
    story.append(para(f"Revisão humana: {view['reviewed_blocks']} de {len(view['blocks'])} trechos. Contagem automática preservada: {view['automatic_counts']['direcional']} direcionais, {view['automatic_counts']['alerta']} alertas, {view['automatic_counts']['indeterminado']} indeterminados."))
    story.append(para(f"Execução registrada: {view['processing_seconds']:.1f} s. Tokens em execução: 0. Chamadas de API: 0. Algoritmo: {html.escape(view['algorithm'])}.",'SmallLocal'))
    if view['settings'].get('calibration'):story.append(para('Pistas fornecidas: '+html.escape(view.get('calibration_summary',''))+'. Fotos e cores são auxiliares; não substituem a evidência do relevo.','SmallLocal'))
    for warning in view['warnings']:story.append(para('Atenção: '+html.escape(warning),'SmallLocal'))
    story += [Spacer(1,10),para('Contagem por trecho','Heading2')]
    rows=[[para(s,'SmallLocal') for s in ['Trecho','Tempo (s)','Direc.','Alerta','Indet.','Revisão']]]
    for b in view['blocks']:
        state='Conferido' if b['reviewed'] else ('Pendente' if b['review_required'] else 'Automático')
        row=[b['id'],f"{b['start_seconds']:.1f}-{b['end_seconds']:.1f}",str(b['counts']['direcional']),str(b['counts']['alerta']),str(b['counts']['indeterminado']),state]
        rows.append([para(html.escape(s),'SmallLocal') for s in row])
    table=Table(rows,colWidths=[62,105,65,65,65,133],repeatRows=1);table.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),colors.HexColor('#eaf3f2')),('VALIGN',(0,0),(-1,-1),'TOP'),('LINEBELOW',(0,0),(-1,-1),.3,colors.HexColor('#d3e1df')),('TOPPADDING',(0,0),(-1,-1),5),('BOTTOMPADDING',(0,0),(-1,-1),5)]));story.append(table)
    notes=[b for b in view['blocks'] if b['note']]
    if notes:story.append(para('Observações da revisão','Heading2'))
    for b in notes:story.append(para('<b>'+b['id']+'</b>: '+html.escape(b['note'])))
    story += [Spacer(1,10),para('Limites deste relatório','Heading2')]
    for line in view['limitations']:story.append(para(html.escape(line),'SmallLocal'))
    story.append(para('Cor, limpeza, juntas, vegetação e danos físicos não recebem diagnóstico automático nesta versão. Fotos e anotações da revisão podem orientar vistoria. Os resultados não são uma verificação de conformidade.','SmallLocal'))
    temp=directory/'relatorio.tmp.pdf';dest=directory/'relatorio.pdf'
    def footer(can,doc):
        can.setFont('Helvetica',8);can.setFillColor(teal);can.drawString(35,20,'Contador local de piso tátil · '+view['run_id']);can.drawRightString(A4[0]-35,20,str(doc.page))
    SimpleDocTemplate(str(temp),pagesize=A4,rightMargin=35,leftMargin=35,topMargin=35,bottomMargin=36,title='Contagem local de piso tátil').build(story,onFirstPage=footer,onLaterPages=footer)
    temp.replace(dest);return dest
