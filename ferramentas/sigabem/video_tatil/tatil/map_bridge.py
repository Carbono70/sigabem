"""Local map adapter through its journalled API; never edits SQLite directly."""
import base64
import copy
import json
import urllib.error
import urllib.request
import uuid
from mission_exchange import encode, require, digest, now


class MapBridge:
    def __init__(self,url='http://127.0.0.1:8765'):
        # Fixed loopback service. Not a user-controlled URL or a remote uploader.
        require(url.startswith('http://127.0.0.1:'),'Use o serviço local do Mapa.')
        self.url=url
    def request(self,path,data=None,token=None):
        headers={}
        if token:headers['X-Local-Token']=token
        if data is not None:headers['Content-Type']='application/json'
        req=urllib.request.Request(self.url+path,data=encode(data) if data is not None else None,headers=headers)
        try:
            with urllib.request.urlopen(req,timeout=60) as r:return json.loads(r.read())
        except urllib.error.HTTPError as exc:
            try:message=json.loads(exc.read()).get('error',str(exc))
            except ValueError:message=str(exc)
            raise RuntimeError('Mapa: '+message) from None
        except urllib.error.URLError:
            raise RuntimeError('Abra o Mapa de Acessibilidade local (porta 8765) e tente novamente.') from None
    def export(self):return encode(self.request('/api/export/geojson'))
    def plan(self,store,key):
        e,m,r=store.approved_payload(key);state=self.request('/api/state?all=1')
        require(state['project']['id']==e['project_id'],'O Mapa aberto pertence a outro projeto.')
        record_id=str(uuid.uuid5(uuid.NAMESPACE_URL,'tactile-review:'+r['id']))
        operation_id=str(uuid.uuid5(uuid.NAMESPACE_URL,'tactile-integration:'+r['id']))
        entities={x['id']:x for x in state['entities']};previous=entities.get(record_id)
        if previous and not previous['deleted']:
            require(previous['data'].get('review_id')==r['id'] and previous['data'].get('evidence_hash')==e['evidence_hash'],'Colisão de registro no Mapa.')
            return dict(already_integrated=True,operation_id=operation_id,map_revision=state['project']['revision'],review_id=r['id'])
        require(previous is None,'A integração foi desfeita no Mapa. Faça uma nova execução/revisão; não reaplique silenciosamente.')
        require(not e['integration'],'Integração anterior não está mais ativa no Mapa. Revise a alteração no Mapa.')
        sid=e['evidence']['segment_id'];segment=entities.get(sid)
        require(segment is not None and not segment['deleted'] and segment['kind']=='feature' and segment['data'].get('type')=='route','Segmento removido ou dividido; é necessária nova missão a partir do mapa atual.')
        require(segment['rev']==e['evidence']['segment_rev'],'O segmento mudou após a emissão da missão. Importe uma nova base e faça a reconciliação por nova missão; nenhuma alteração foi aplicada.')
        props=copy.deepcopy(segment['data']);changes=copy.deepcopy(r['changes'])
        require(not (changes.get('piso_tatil',props.get('piso_tatil')) and props.get('rua')),'Rua não pode receber piso tátil; revise a classificação no Mapa.')
        if 'tactile_block_count' in changes:require(changes.get('piso_tatil',props.get('piso_tatil')) is True,'Quantidade de placas exige piso tátil confirmado.')
        props.update(changes)
        props['tactile_inspection']=dict(execution_id=e['id'],review_id=r['id'],source_id=record_id,reviewed_at=r['created_at'],coordinator=r['coordinator'],counts=r['counts'])
        source=dict(type='tactile_inspection',execution_id=e['id'],review_id=r['id'],evidence_hash=e['evidence_hash'],mission_id=m['id'],segment_id=sid,
                    mission_revision=m['revision'],origin_segment_revision=e['evidence']['segment_rev'],evidence=e['evidence'],assessment=e['assessment'],review=r,media=e['media'])
        op=dict(id=operation_id,actor=r['coordinator'],session='vistoria-tatil',description='Integrar vistoria tátil: segmento '+e['segment_number'],expected_project_revision=state['project']['revision'],
                changes=[dict(id=record_id,kind='source',layer_id=None,expected_rev=0,data=source),dict(id=sid,expected_rev=segment['rev'],data=props)])
        fingerprint=digest(encode(op))
        return dict(already_integrated=False,operation=op,fingerprint=fingerprint,review_id=r['id'],project_id=e['project_id'],map_revision=state['project']['revision'],
                    segment_number=e['segment_number'],segment_revision=segment['rev'],validated=segment['data'].get('status')=='validado',
                    changes=[dict(field=k,before=segment['data'].get(k),after=v) for k,v in changes.items()],evidence_id=record_id,media_count=len(e['media']))
    def preview(self,store,key):
        result=self.plan(store,key);result.pop('operation',None);return result
    def integrate(self,store,key,req):
        # Hold module lock until receipt is stored so approval cannot change mid-flight.
        with store.lock:
            plan=self.plan(store,key);e,m,r=store.approved_payload(key)
            if plan['already_integrated']:
                receipt=dict(operation_id=plan['operation_id'],map_revision=plan['map_revision'],integrated_at=now(),recovered=True)
                return store.record_integration(key,r['id'],receipt)
            require(req.get('fingerprint')==plan['fingerprint'],'A prévia mudou. Recarregue e confira antes de integrar.')
            require(req.get('confirm') is True,'Confirme a integração da prévia aprovada.')
            require(not plan['validated'] or req.get('ack_validated') is True,'O segmento já é validado; confirme a criação de nova revisão.')
            state=self.request('/api/state');token=state['token']
            require(state['project']['revision']==plan['map_revision'],'O Mapa mudou. Atualize a prévia.')
            backup=self.request('/api/backup',{},token)
            for f in e['media']:
                raw=(store.media/f['sha256']).read_bytes();require(digest(raw)==f['sha256'],'Mídia local danificada.')
                import mimetypes
                self.request('/api/media',dict(base64=base64.b64encode(raw).decode('ascii'),name=f['file'].split('/')[-1],mime=mimetypes.guess_type(f['file'])[0] or 'application/octet-stream'),token)
            if e.get('sensor_hash'):
                raw=(store.media/e['sensor_hash']).read_bytes()
                require(digest(raw)==e['sensor_hash'],'Arquivo de sensores local danificado.')
                self.request('/api/media',dict(base64=base64.b64encode(raw).decode('ascii'),name='sensores.json',mime='application/json'),token)
                plan['operation']['changes'][0]['data']['sensor_hash']=e['sensor_hash']
            plan['operation']['ack_validated']=req.get('ack_validated') is True
            result=self.request('/api/operations',plan['operation'],token)
            receipt=dict(operation_id=result['operation_id'],map_revision=result['revision'],backup_id=backup['id'],integrated_at=now())
            return store.record_integration(key,r['id'],receipt)
