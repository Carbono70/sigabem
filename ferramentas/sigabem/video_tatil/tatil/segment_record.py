"""Additive segment record, independently reviewed; never updates route props."""
import copy
import importlib.util
import uuid
import json
from pathlib import Path
from pyproj import Geod
from mission_exchange import require,now,encode,digest


def validate(record):
    path=Path(__file__).resolve().parents[2]/'tactile_record.py'
    spec=importlib.util.spec_from_file_location('editor_tactile_record',path)
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    module.validate(record,ValueError)


def value(v,source,reference,unit=None):
    return dict(value=v,source=source if v is not None else 'unknown',reference=reference,uncertainty=None,**({'unit':unit} if unit else {}))


def draft(store,key):
    e=store.detail('execution',key);m=store.detail('mission',e['evidence']['mission_id'])
    s=next(s for s in m['segments'] if s['id']==e['evidence']['segment_id']);a=e['evidence'].get('answers',{})
    coordinates=s['geometry']['coordinates'];length=Geod(ellps='WGS84').line_length(*zip(*coordinates))
    observed=dict(field_answers=copy.deepcopy(a),coverage=e['evidence'].get('coverage','unknown'),spans=[],occurrences=[],counts_by_type={})
    observed['color_reported']=value(a.get('color') or a.get('tile_color'),'reported','Resposta original da execução')
    observed['conditions']=value({k:a[k] for k in ('condition','wetness','obstacles') if k in a},'reported','Respostas originais; não equivalem a diagnóstico automático')
    observed['analyses']=copy.deepcopy(e.get('analyses',[]))
    reports=Path(__file__).resolve().parents[2]/'output/pdf'
    for path in sorted(reports.glob('vistorias-*/dados/interpretacao.json'),reverse=True):
        review=next((x for x in json.loads(path.read_text(encoding='utf-8')) if x.get('execution_id')==key),None)
        if review:
            observed['visual_review']=dict(reference=path.relative_to(reports).as_posix(),interpretation=review['interpretation'],coordinator_approval=review.get('coordinator_approval',False),method=review.get('method'))
            observed['tile_dimension_reported']=value(review['tile_cm']/100 if review.get('tile_cm') else None,'reported',review['tile_source'],'m')
            break
    # No summing overlapping detector runs and no fabricated positions from time.
    if e.get('reviews') and e['reviews'][-1].get('counts'):
        observed['counts_by_type']={k:value(v,'reported','Contagem conferida no parecer '+e['reviews'][-1]['id'],'count') for k,v in e['reviews'][-1]['counts'].items()}
    endpoints={p:dict(node_id=s['attributes'].get('node'+p),curb_marker_ids=[],alert_set_ids=[]) for p in ('A','B')}
    start,end=('A','B') if e['evidence']['direction']=='A-B' else ('B','A')
    for endpoint,field in ((start,'start_alert'),(end,'end_alert')):
        endpoints[endpoint]['alert_arrangement']=value(a.get(field),'reported','Presença declarada; arranjo e peças exigem conferência das fotos')
    record=dict(type='tactile_segment_record',schema='gragoata.tactile-segment/1',segment_id=s['id'],project_id=e['project_id'],record_version=1,previous_record_id=None,base_project_revision=m['map_revision'],base_segment_revision=s['rev'],created_at=now(),author=e['reviews'][-1]['coordinator'] if e.get('reviews') else 'Revisão pendente',evidence=[dict(id=e['id'],reference='Execução '+e['id'],evidence_hash=e['evidence_hash'])]+[dict(id=f['id'],reference=f['file'],sha256=f['sha256']) for f in e['media']],observed=observed,adopted={},lengths=dict(map=value(length,'map','Geometria A/B da base da missão; WGS84','m'),field=value(None,'unknown','Sem medida conferida entre os extremos adotados','m'),automatic=value(None,'unknown','Sem estimativa conciliada com os extremos adotados','m')),endpoints=endpoints,alert_sets=[],junction_angles=[],execution_id=e['id'])
    validate(record);return record


def plan(bridge,store,key,record):
    e,m,r=store.approved_payload(key);validate(record)
    require(record['execution_id']==e['id'] and record['segment_id']==e['evidence']['segment_id'] and record['project_id']==e['project_id'],'Ficha não corresponde à execução.')
    # The complete original execution remains in the source, independent of
    # curated fields; a user-edited draft cannot replace the captured evidence.
    record=copy.deepcopy(record);record['original_execution']=e['evidence'];record['media']=e['media'];record['review_id']=r['id'];record['evidence_hash']=e['evidence_hash'];record['sensor_hash']=e.get('sensor_hash')
    state=bridge.request('/api/state?all=1');entities={x['id']:x for x in state['entities']}
    require(state['project']['id']==e['project_id'],'Projeto diferente.')
    segment=entities.get(record['segment_id']);require(segment and not segment['deleted'] and segment['rev']==record['base_segment_revision'],'Segmento mudou; reconcilie a ficha com a base atual.')
    ident=str(uuid.uuid5(uuid.NAMESPACE_URL,'tactile-segment-record:'+digest(encode(record))))
    operation_id=str(uuid.uuid5(uuid.NAMESPACE_URL,'tactile-segment-record-operation:'+ident))
    previous=entities.get(ident)
    if previous:
        require(not previous['deleted'],'Ficha desfeita no Mapa. Não reaplicar silenciosamente.')
        return dict(already_integrated=True,record_id=ident,operation_id=operation_id,map_revision=state['project']['revision'])
    require(record['base_project_revision']==state['project']['revision'],'Revisão do projeto mudou. Atualize a revisão-base da ficha somente após conferir o mapa atual.')
    versions=[x for x in entities.values() if not x['deleted'] and x['data'].get('type')=='tactile_segment_record' and x['data'].get('segment_id')==record['segment_id']]
    latest=max(versions,key=lambda x:x['data']['record_version']) if versions else None
    require(record['record_version']==(latest['data']['record_version']+1 if latest else 1) and record['previous_record_id']==(latest['id'] if latest else None),'Cadeia de versões mudou. Confira a última ficha no Editor.')
    operation=dict(id=operation_id,actor=r['coordinator'],session='vistoria-tatil-ficha',description='Adicionar ficha tátil do segmento '+e['segment_number'],expected_project_revision=state['project']['revision'],changes=[dict(id=ident,kind='source',layer_id=None,expected_rev=0,data=record)])
    return dict(already_integrated=False,operation=operation,fingerprint=digest(encode(operation)),record_id=ident,map_revision=state['project']['revision'],route_changed=False)


def integrate(bridge,store,key,req):
    with store.lock:
        p=plan(bridge,store,key,req.get('record',{}))
        require(req.get('confirm') is True,'Confirme a ficha exibida.')
        if p['already_integrated']:return p
        require(req.get('fingerprint')==p['fingerprint'],'Prévia mudou; confira novamente.')
        state=bridge.request('/api/state');require(state['project']['revision']==p['map_revision'],'Mapa mudou; refaça a prévia.')
        # Runtime capability is explicit; an old Editor must not accept an
        # unvalidated source merely because its generic API accepts dictionaries.
        require('gragoata.tactile-segment/1' in state.get('capabilities',[]),'O Editor em execução ainda não anuncia suporte à ficha v1. Carregue a versão atual em momento seguro.')
        token=state['token'];backup=bridge.request('/api/backup',{},token)
        e=store.detail('execution',key)
        import base64,mimetypes
        for media in e['media']:
            raw=(store.media/media['sha256']).read_bytes();require(digest(raw)==media['sha256'],'Mídia danificada.')
            bridge.request('/api/media',dict(base64=base64.b64encode(raw).decode(),name=media['file'].split('/')[-1],mime=mimetypes.guess_type(media['file'])[0] or 'application/octet-stream'),token)
        if e.get('sensor_hash'):
            raw=(store.media/e['sensor_hash']).read_bytes();require(digest(raw)==e['sensor_hash'],'Sensores danificados.')
            bridge.request('/api/media',dict(base64=base64.b64encode(raw).decode(),name='sensores.json',mime='application/json'),token)
        result=bridge.request('/api/operations',p['operation'],token)
        receipt=dict(record_id=p['record_id'],operation_id=result['operation_id'],map_revision=result['revision'],backup_id=backup['id'],integrated_at=now(),route_changed=False)
        with store.db() as db:
            current=store.get(db,key,'execution');current.setdefault('record_integrations',[]).append(receipt);store.put(db,'execution',current)
        return receipt
