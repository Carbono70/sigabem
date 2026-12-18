"""Read-only transport to the homologation consumer, never an operational bundle."""
import copy,hashlib,json
from .config import ConfigurationError,canonical,digest
from .contract import validate_candidate
from .actions import validate_action_plan
from .narrative import validate_narrative

FORMAT='sigabem.homologation-preview/1'
MAX_BYTES=32*1024*1024

def export_preview(candidate,plan,narrative,snapshot,source):
    validate_candidate(candidate);validate_action_plan(plan,candidate);validate_narrative(narrative,plan,candidate)
    if digest(snapshot)!=candidate['package']['map']['source_snapshot_sha256']:
        raise ConfigurationError('Exportação exige o snapshot integral do candidato')
    projection={k:copy.deepcopy(snapshot[k]) for k in ('project_id','revision','nodes','segments','pois','localities') if k in snapshot}
    projection.setdefault('localities',[])
    projection['view_only']=True
    artifacts=[]
    for role,value in (('candidate',candidate),('action_plan',plan),('narrative',narrative),('map_view',projection)):
        raw=canonical(value)
        artifacts.append({'role':role,'sha256':hashlib.sha256(raw.encode('utf-8')).hexdigest(),'json':raw})
    output={'format':FORMAT,'schema_version':1,'target':'homologation','operational':False,
            'audio_synthesized':False,'publication_performed':False,'source':copy.deepcopy(source),'artifacts':artifacts}
    if len(canonical(output).encode('utf-8'))>MAX_BYTES:raise ConfigurationError('Prévia acima do limite de 32 MiB; reduza a seleção de pares')
    return output

def decode_preview(value):
    if (not isinstance(value,dict) or value.get('format')!=FORMAT or value.get('schema_version')!=1
        or value.get('target')!='homologation' or any(value.get(k) is not False for k in ('operational','audio_synthesized','publication_performed'))):
        raise ConfigurationError('Transporte de homologação inválido')
    if len(canonical(value).encode('utf-8'))>MAX_BYTES:raise ConfigurationError('Prévia acima do limite de 32 MiB')
    artifacts=value.get('artifacts')
    if not isinstance(artifacts,list) or len(artifacts)!=4:raise ConfigurationError('Informe os quatro artefatos da prévia')
    result={};hashes={}
    for artifact in artifacts:
        role=artifact.get('role')
        if role not in {'candidate','action_plan','narrative','map_view'} or role in result or not isinstance(artifact.get('json'),str):raise ConfigurationError('Papel de artefato inválido ou duplicado')
        if hashlib.sha256(artifact['json'].encode('utf-8')).hexdigest()!=artifact.get('sha256'):raise ConfigurationError('Artefato difere do hash dos bytes originais')
        result[role]=json.loads(artifact['json'])
        hashes[role]=artifact['sha256']
    if result['action_plan'].get('candidate_sha256')!=hashes['candidate'] or result['narrative'].get('candidate_sha256')!=hashes['candidate'] or result['narrative'].get('action_plan_sha256')!=hashes['action_plan']:
        raise ConfigurationError('Artefatos não pertencem às mesmas fontes originais')
    validate_candidate(result['candidate']);validate_action_plan(result['action_plan'],result['candidate']);validate_narrative(result['narrative'],result['action_plan'],result['candidate'])
    provenance=result['candidate']['package']['map'];view=result['map_view']
    if view.get('view_only') is not True or view['project_id']!=provenance['id'] or view['revision']!=provenance['revision']:raise ConfigurationError('Projeção do mapa não corresponde ao candidato')
    return result
