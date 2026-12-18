"""Idempotent local migration: recover documented routes; preserve evidence and correction history."""
import json,shutil
from pathlib import Path
from tatil.server import AppState
from tatil.video import atomic_json
from tatil.reports import export_files

def main():
    project=Path(__file__).resolve().parents[2];root=project/'data/video-tatil'
    backup=project/'output/reorganizacao-missoes-20261110';backup.mkdir(exist_ok=True)
    state=AppState(root);catalog=state.filming.summary()
    plan=json.loads((project/'output/pdf/piloto-rede-tatil-20261107/plano-coleta.json').read_text(encoding='utf-8'))
    if not (backup/'catalog-before.json').exists():shutil.copy2(state.filming.file,backup/'catalog-before.json')
    known={c['block']:c for c in plan['closed_circuits'] if c['segments']}
    for m in catalog['missions']:
        block=m['title'].rsplit(' ',1)[-1];c=known.get(block)
        if c and not m.get('visits'):
            base=state.missions.detail('base',m['base_id'])
            state.filming.update_route(m['id'],dict(revision=m.get('revision',0),visits=[dict(segment_id=v['segment_id'],direction=v['direction']) for v in c['traversal']],source='Um piloto compacto · plano-coleta.json · r2323'),base)
    catalog=state.filming.summary()
    p=next(m for m in catalog['missions'] if m['title']=='Circulação do Bloco P')
    for e in catalog['executions']:
        if e['mission_id']!=p['id']:continue
        for a in e['analyses']:
            if a['run_id']!='58ef7c95995acfcd-237bc46b':continue
            if a.get('scope')!='whole_mission':
                a['previous_binding']={k:a[k] for k in ('segment_id','segment_revision')};a.update(segment_id=None,segment_revision=None,scope='whole_mission',scope_correction='Ricardo: vídeo do circuito P inteiro, não do segmento 225.')
            correction=state.runs/a['run_id']/'scope-correction.json'
            if not correction.exists():atomic_json(correction,dict(mission_id=p['id'],mission_title=p['title'],execution_id=e['id'],previous_segment='225',reason='Correção explícita do coordenador: circuito completo.',source_result_preserved=True))
            result,directory=state.load(a['run_id'])
            if (directory/'export.json').exists() and not (backup/'export-before.json').exists():shutil.copy2(directory/'export.json',backup/'export-before.json')
            export_files(result,directory)
        for media in e['media']:
            source=state.floor.folder(media['sha256'])/'source.json'
            if source.exists():
                if not (backup/'floor-source-before.json').exists():shutil.copy2(source,backup/'floor-source-before.json')
                content=json.loads(source.read_text(encoding='utf-8'));content.update(display_name=p['title'],mission_id=p['id'],execution_id=e['id']);atomic_json(source,content)
    atomic_json(state.filming.file,catalog)
    from tatil.route_analysis import build_report
    reports=[]
    for m in catalog['missions']:
        report=build_report(state,m['id']);atomic_json(backup/('bloco-'+m['title'].rsplit(' ',1)[-1]+'.json'),report)
        reports.append(dict(title=m['title'],segments=len(report['legs']),executions=len(report['executions'])))
    atomic_json(backup/'migration-summary.json',reports)
    print(json.dumps(reports,ensure_ascii=False));state.pool.shutdown(wait=True)

if __name__=='__main__':main()
