"""Register exact externally completed ZIP bytes against the non-audio sources.

This is transport/consumer validation only. It neither produces recordings nor
collects them from any library and cannot approve or publish an artifact.
"""
import copy,hashlib,os,tempfile
from pathlib import Path
from .config import ConfigurationError,digest
from .archive_import import validate_archive,MAX_BYTES

AUDIO_CAPABILITIES={'recorded-audio-v1','voice-info-v1','mp3-audio-v1','recorded-audio-playlists-v1'}


def non_recording_projection(manifest):
    value=copy.deepcopy(manifest)
    value.pop('voice_info',None);value.pop('audio_playlists',None);value['audio']=[]
    for name in ('instructions','sections'):
        for row in value[name]:row.pop('audio_id',None)
    for row in value['routes']:
        for key in ('overview_audio_id','farewell_audio_id'):row.pop(key,None)
    for row in value['navigation_texts']['entries']:row.pop('audio_id',None)
    features=value['compatibility']['required_features']
    if len(features)!=len(set(features)):raise ConfigurationError('Capacidades duplicadas no manifesto final')
    value['compatibility']['required_features']=sorted(set(features)-AUDIO_CAPABILITIES)
    return value


def expected_content(plan,identity):
    template=copy.deepcopy(plan['manifest_template'])
    template['publication_status']=identity['purpose']
    for route in template['routes']:
        if identity['purpose']=='guidance':route.update(status='approved',eligible=True)
        else:route.update(status='draft',eligible=False,interface_test=True)
    template['navigation_texts']['bindings']=copy.deepcopy(plan['proposed_phase_bindings'])
    instructions={i['id']:i for i in template['instructions']}
    for event in template.get('guidance_transitions',{}).get('entries',[]):
        decision=instructions[event['instruction_id']]['editorial_review']['decision']
        event.update(review_status='reviewed',fact_check_status='verified',reviewed_by=decision['actor'],reviewed_at=decision['created_at'])
    return template


def check_content(plan,identity,manifest):
    if not plan['ready_for_audio']:raise ConfigurationError('A preparação ainda tem requisitos não relacionados ao áudio pendentes')
    if non_recording_projection(manifest)!=non_recording_projection(expected_content(plan,identity)):
        raise ConfigurationError('O ZIP altera conteúdo, fontes, geometria, revisão ou associações aprovadas da preparação')


def freeze(root,data):
    if not isinstance(data,bytes) or not 0<len(data)<=MAX_BYTES:raise ConfigurationError('ZIP fora do limite local')
    checksum=hashlib.sha256(data).hexdigest();folder=(Path(root)/'release_blobs').resolve()
    if not folder.is_relative_to(Path(root).resolve()):raise ConfigurationError('Biblioteca de arquivos finais fora do workspace')
    folder.mkdir(exist_ok=True);target=(folder/(checksum+'.zip')).resolve()
    if not target.is_relative_to(folder):raise ConfigurationError('Caminho inválido para o artefato')
    if target.exists():
        if target.read_bytes()!=data:raise ConfigurationError('O arquivo final existente difere do hash')
        return checksum
    temporary=None
    try:
        with tempfile.NamedTemporaryFile(dir=folder,delete=False,prefix='.'+checksum,suffix='.tmp') as stream:
            temporary=Path(stream.name);stream.write(data);stream.flush();os.fsync(stream.fileno())
        try:os.link(temporary,target)
        except FileExistsError:
            if target.read_bytes()!=data:raise ConfigurationError('Conflito nos bytes finais')
    finally:
        if temporary is not None:temporary.unlink(missing_ok=True)
    return checksum


def read_bytes(root,checksum,size):
    if not isinstance(checksum,str) or len(checksum)!=64 or any(c not in '0123456789abcdef' for c in checksum):raise ConfigurationError('Hash do arquivo final inválido')
    folder=(Path(root)/'release_blobs').resolve();path=(folder/(checksum+'.zip')).resolve()
    if not folder.is_relative_to(Path(root).resolve()) or not path.is_relative_to(folder):raise ConfigurationError('Artefato fora da biblioteca')
    with path.open('rb') as stream:data=stream.read(MAX_BYTES+1)
    if len(data)!=size or len(data)>MAX_BYTES or hashlib.sha256(data).hexdigest()!=checksum:raise ConfigurationError('Bytes do ZIP final divergentes')
    return data
