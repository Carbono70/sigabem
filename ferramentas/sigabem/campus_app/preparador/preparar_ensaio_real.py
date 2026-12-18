"""Build an isolated, consultation-only rehearsal from real source/audio; no approvals."""
import copy,json
from pathlib import Path
import core,localities,voice

ROOT=Path(__file__).resolve().parents[4]/'dados/empacotador'

def prepare(source_id,legacy_id,apply=False):
    read=lambda id:json.loads((ROOT/'projects'/(id+'.json')).read_text(encoding='utf-8'))
    source=read(source_id);legacy=read(legacy_id);p=copy.deepcopy(source)
    p.update(id=core.digest(core.encoded(['real-consultation-v1',source_id,legacy_id]))[:16],revision=1,
             name='Ensaio real consultável — r'+str(source['source']['snapshot']['revision']),
             description='Ensaio local do cadastro real de localidades. Trajetos apenas para consulta, sem liberação de caminhada. Textos novos permanecem rascunhos; condições em campo não certificadas.',
             package_id='gragoata-ensaio-real-r'+str(source['source']['snapshot']['revision']),version='1.0.0',
             distribution_format='wav',voice=copy.deepcopy(legacy['voice']),routes=[],audio={})
    cfg=p['locality_configuration'];served={s['access_id'] for s in cfg['access_services'] if s['review_status']=='confirmed' and s['mode']!='unknown'}
    withheld=[a for a in cfg['accesses'] if a['id'] not in served]
    cfg['accesses']=[a for a in cfg['accesses'] if a['id'] in served]
    cfg['access_services']=[s for s in cfg['access_services'] if s['access_id'] in served]
    allowed={a['poi_id'] for l in cfg['localities'] for a in localities.eligible(p,cfg,l['id'])}
    oldsegments={s['id']:s for s in legacy['source']['snapshot']['segments']};segments={s['id']:s for s in p['source']['snapshot']['segments']}
    rejected=[]
    for original in legacy['routes']:
        if original['origin'] not in allowed or original['destination'] not in allowed:continue
        changed=[sid for sid in original['segment_ids'] if oldsegments.get(sid)!=segments.get(sid)]
        if changed:rejected.append({'route_id':original['id'],'reason':'source_segment_changed','segments':changed});continue
        route=copy.deepcopy(original);route['ready']=False
        route['path']=core.route_path(p,route['origin'],route['destination'],route['segment_ids'])
        # Existing review remains historical only; ready=false exports no walking script.
        for field in ('origin','destination'):
            places=[l for l in cfg['localities'] if any(a['poi_id']==route[field] for a in localities.eligible(p,cfg,l['id']))]
            if len(places)==1:route[field+'_locality_id']=places[0]['id']
        aid=route['id']+'-overview';audio=legacy['audio'].get(aid)
        if not audio or not audio.get('reviewed'):rejected.append({'route_id':route['id'],'reason':'overview_audio_unreviewed_or_absent'});continue
        p['routes'].append(route);p['audio'][aid]=copy.deepcopy(audio)
    model=voice.model_info();validation=core.validate(p,ROOT/'audio',model)
    report={'source_project':source_id,'source_revision':p['source']['snapshot']['revision'],'source_sha256':p['source']['sha256'],
            'legacy_project':legacy_id,'legacy_project_revision':legacy['revision'],'project_id':p['id'],
            'routes':len(p['routes']),'walking_enabled':False,'new_audio':False,'new_approvals':False,
            'withheld_accesses':withheld,'rejected_routes':rejected,'validation':validation,
            'native_catalog_preserved_in_source_project':True,'draft_text_count':len(p['navigation_texts']['entries'])}
    p['rehearsal_provenance']=copy.deepcopy({k:v for k,v in report.items() if k!='validation'})
    if apply:
        core.require(not validation['errors'],'\n'.join(validation['errors']))
        target=ROOT/'projects'/(p['id']+'.json');core.require(not target.exists(),'Cópia de ensaio já existe; não sobrescrever.')
        localities.navigation_extension(p)
        result=core.export_package(p,ROOT,model)
        with target.open('xb') as f:f.write(core.encoded(p))
        report['export']=result
        core.save_json(ROOT/('real-rehearsal-r'+str(report['source_revision'])+'.report.json'),report)
    return report

if __name__=='__main__':
    import sys
    r=prepare(sys.argv[1],sys.argv[2],'--apply' in sys.argv)
    print(json.dumps(r,ensure_ascii=True))
