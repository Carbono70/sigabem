"""Review native Editor evidence without editing or approving territorial facts."""
import copy
import math
from datetime import datetime
from .config import ConfigurationError,digest

FORMAT='sigabem.guidance-binding-review/1'


def text(value,limit=3000):return isinstance(value,str) and bool(value.strip()) and len(value)<=limit
def number(value,positive=False):return type(value) in (int,float) and math.isfinite(value) and (value>0 if positive else value>=0)
def dated(value):
    try:return text(value,100) and datetime.fromisoformat(value).tzinfo is not None
    except ValueError:return False


def assess(snapshot,adaptation,event,native):
    data=native['data'];issues=[]
    def require(ok,code):
        if not ok:issues.append(code)
    require(data.get('contract_version')=='sigabem.orientation-transition/1' and data.get('schema_version')==1,'native_contract_unsupported')
    require(text(data.get('name'),300) and data.get('transition_kind') in ('mode_change','logical_junction'),'native_identity_or_kind_invalid')
    require(type(native.get('rev')) is int and native['rev']>0,'native_revision_invalid')
    require(data.get('approval_scope') in (None,'physical_guidance'),'native_physical_scope_required')
    require(data.get('review_status')=='approved','native_approval_required')
    require(data.get('connection_review_status')=='confirmed' and data.get('physical_passage_confirmed') is True,'native_physical_confirmation_required')
    require(text(data.get('reviewed_by')) and dated(data.get('reviewed_at')),'native_reviewer_or_date_invalid')
    require(data.get('pending_notes')==[],'native_pending_notes_unresolved')
    require(data.get('from_mode')==event['from_method'] and data.get('to_mode')==event['to_method'],'native_modes_differ')
    distance=data.get('distance') if isinstance(data.get('distance'),dict) else {}
    require(number(distance.get('value_m'),True) and number(distance.get('uncertainty_m')) and distance.get('source') in ('map','field') and distance.get('review_status')=='reviewed','native_distance_unreviewed_or_invalid')
    require(data.get('reference_kind') in ('operational','physical_landmark','tactile_physical') and text(data.get('reference_description')),'native_landmark_missing')
    require(text(data.get('surface')) and data['surface'].strip().lower() not in ('unknown','não informado','não informada'),'native_surface_missing')
    evidence=data.get('evidence')
    require(isinstance(evidence,list) and 0<len(evidence)<=100 and all(text(v) for v in evidence),'native_evidence_missing')
    require(data.get('vehicle_risk') in ('unknown','present','absent'),'native_vehicle_risk_invalid')
    if event['vehicle_risk']!='unknown':require(data.get('vehicle_risk')==event['vehicle_risk'],'native_vehicle_risk_conflicts')
    if data.get('vehicle_risk')=='present':require(event['to_method']=='metric_guidance','native_vehicle_risk_conflicts')
    fields=adaptation['manifest_fields'];route=next(r for r in fields['routes'] if r['id']==event['route_id'])
    offset=event['source_refs']['path_offset'];path=route['oriented_path']
    rows={r['id']:r for r in snapshot.get('editor_records',[]) if not r.get('deleted') and r.get('kind')=='feature'}
    segments={s['id']:s for s in fields['segments']};anchors=data.get('anchors') if isinstance(data.get('anchors'),dict) else {}
    nodes=[]
    for side,index in (('from',offset-1),('to',offset)):
        anchor=anchors.get(side) if isinstance(anchors.get(side),dict) else {}
        if not 0<=index<len(path):issues.append('route_predecessor_missing');continue
        step=path[index];sid=step['segment_id'];segment=segments[sid];row=rows.get(sid)
        fraction=(1 if step['direction']=='forward' else 0) if side=='from' else (0 if step['direction']=='forward' else 1)
        require(anchor.get('segment_id')==sid and anchor.get('direction')==step['direction'] and type(anchor.get('fraction')) in (int,float) and anchor['fraction']==fraction,side+'_anchor_context_differs')
        valid=bool(row and type(row.get('rev')) is int and row['rev']>0 and type(anchor.get('segment_revision')) is int and anchor['segment_revision']==row['rev'] and anchor.get('geometry_sha256')==digest(row['data'].get('geometry')) and anchor.get('segment_sha256')==digest({k:row[k] for k in ('id','rev','data')}))
        require(valid,side+'_anchor_stale')
        require(sid in fields.get('segment_provenance',{}),side+'_segment_provenance_missing')
        nodes.append(segment.get('nodeA') if fraction==0 else segment.get('nodeB'))
    require(len(nodes)==2 and nodes[0] is not None and nodes[0]==nodes[1],'native_connection_not_same_graph_node')
    return {'native_id':native['id'],'native_revision':native.get('rev'),'native_sha256':digest(native),
        'eligible':not issues,'issues':issues,'record':copy.deepcopy(data)}


def options(snapshot,record):
    adaptation=record['adaptation'];projection=adaptation.get('guidance_projection')
    if not projection:raise ConfigurationError('Prepare uma adaptação atual com transições de orientação')
    native=projection['native_transition_sources']
    return [{'event':copy.deepcopy(event),'candidates':[assess(snapshot,adaptation,event,row) for row in native if row['id'] in event['native_transition_candidate_ids']]} for event in projection['contract']['entries']]


def materialize(snapshot,record,selections,revision,actor,reason,created_at,previous_key):
    if not text(actor,200) or not text(reason,2000) or not dated(created_at):raise ConfigurationError('Informe responsável, justificativa e data com fuso válidos')
    available={row['event']['id']:row for row in options(snapshot,record)}
    if not isinstance(selections,dict) or set(selections)-set(available):raise ConfigurationError('Seleção contém transição alheia à adaptação')
    entries=[];bindings=[]
    for eid,row in available.items():
        entry=copy.deepcopy(row['event']);native_id=selections.get(eid)
        if native_id is not None:
            selected=next((c for c in row['candidates'] if c['native_id']==native_id),None)
            if selected is None or not selected['eligible']:raise ConfigurationError('Registro do Editor não está apto ao vínculo: '+str(native_id))
            data=selected['record'];distance=data['distance']
            entry.update(distance={'meters':distance['value_m'],'method':'field_measurement' if distance['source']=='field' else 'map_geometry','source':'Editor '+native_id,'uncertainty_m':distance['uncertainty_m']},
                reference_kind='operational_point' if data['reference_kind']=='operational' else data['reference_kind'],landmark=data['reference_description'],surface=data['surface'],vehicle_risk=data['vehicle_risk'],evidence_refs=copy.deepcopy(data['evidence']),
                connection_review_status='confirmed',physical_passage_confirmed=True)
            # Physical evidence belongs to the Editor. Editorial/recording review
            # and operational activation remain separate, and are not fabricated.
            entry['native_evidence_source']={k:selected[k] for k in ('native_id','native_revision','native_sha256')}
            bindings.append({'event_id':eid,**entry['native_evidence_source']})
        entries.append(entry)
    contract=copy.deepcopy(record['adaptation']['guidance_projection']['contract']);contract['entries']=entries
    bound={b['event_id'] for b in bindings}
    issues=[copy.deepcopy(i) for i in record['adaptation']['guidance_projection']['issues'] if not (i.get('event_id') in bound and i['code'] in ('guidance_transition_physical_review_required','native_transition_binding_requires_review'))]
    issues.extend({'code':'guidance_operational_activation_required','event_id':eid} for eid in sorted(bound))
    return {'format':FORMAT,'method_version':'guidance-binding-review/1','adaptation_key':record['key'],'adaptation_sha256':record['sha256'],'snapshot_sha256':digest(snapshot),
        'revision':revision,'previous_key':previous_key,'actor':actor.strip(),'reason':reason.strip(),'created_at':created_at,'selections':copy.deepcopy(selections),'bindings':bindings,'proposed_contract':contract,'issues':issues,
        'operational':False,'approval_granted':False,'publication_performed':False,
        'meaning':'Revisão do vínculo a evidências já aprovadas no Editor; não aprova fatos novos, roteiro, áudio ou pacote.'}
