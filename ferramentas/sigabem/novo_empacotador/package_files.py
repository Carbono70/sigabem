"""Exact manifest/cover file plan and isolated non-recording ZIP assembly core.

This component does not collect, transform or assemble recordings. It exposes
no operational export endpoint; final preparation gates remain authoritative.
"""
import copy,hashlib,io,json,zipfile
from .config import ConfigurationError,canonical,digest
from .map_assets import dimensions

FORMAT='sigabem.package-files/1'
MAX_MANIFEST=32*1024*1024
MAX_PHOTO=2*1024*1024
MAX_ARCHIVE=50*1024*1024
MANIFEST='manifest.json'
PHOTO='assets/map-photo.jpg'


def sha(data):return hashlib.sha256(data).hexdigest()


def manifest_bytes(value):
    data=canonical(value).encode('utf-8')
    if len(data)>MAX_MANIFEST:raise ConfigurationError('Manifesto acima do limite local de 32 MiB')
    return data


def _photo(manifest,data):
    media=manifest.get('map_media')
    if media is None:
        if data is not None:raise ConfigurationError('Foto não referenciada pelo manifesto')
        return
    if not isinstance(media,dict) or set(media)!={'schema_version','photo'} or media['schema_version']!=1:
        raise ConfigurationError('Esta montagem aceita somente a capa nativa de map_media/1')
    descriptor=media['photo']
    if (not isinstance(descriptor,dict) or descriptor.get('path')!=PHOTO or descriptor.get('mime_type')!='image/jpeg'
        or descriptor.get('width')!=1600 or descriptor.get('height')!=900 or type(descriptor.get('bytes')) is not int
        or not 0<descriptor['bytes']<=MAX_PHOTO or not isinstance(descriptor.get('alt'),str)
        or not descriptor['alt'].strip() or len(descriptor['alt'])>2000):
        raise ConfigurationError('Descritor da capa incompatível com o formato do aplicativo')
    if not isinstance(data,bytes) or len(data)!=descriptor['bytes'] or sha(data)!=descriptor.get('sha256'):
        raise ConfigurationError('Bytes da capa ausentes ou diferentes do manifesto congelado')
    if dimensions(data,'image/jpeg')!=(1600,900):raise ConfigurationError('Dimensões físicas da capa divergentes')


def verify_assets(record,asset_record=None,photo_data=None):
    """Check frozen asset bindings without serializing the full manifest."""
    body=record['preparation']
    if record['sha256']!=digest(body):raise ConfigurationError('Preparação alterada antes da montagem')
    manifest=body['manifest_draft']
    bound=body.get('asset_set_key')
    if bound:
        if asset_record is None:raise ConfigurationError('Conjunto de ativos congelado ausente')
        assets=asset_record['assets']
        if (asset_record['key']!=bound or asset_record['sha256']!=body.get('asset_set_sha256')
            or asset_record['sha256']!=digest(assets) or assets['adaptation_key']!=body['adaptation_key']
            or assets['adaptation_sha256']!=body['adaptation_sha256']):
            raise ConfigurationError('Ativos não pertencem à preparação congelada')
        if assets.get('map_media')!=manifest.get('map_media'):
            raise ConfigurationError('Descritor da capa difere do conjunto de ativos vinculado')
    elif asset_record is not None or manifest.get('map_media') is not None or photo_data is not None:
        raise ConfigurationError('Esta preparação não vinculou os ativos apresentados')
    _photo(manifest,photo_data)
    requirements=body['asset_requirements']
    pending=[]
    if requirements['cover_reference_present'] and photo_data is None:
        pending.append({'code':'cover_not_ready_for_assembly','references':copy.deepcopy(requirements['required']),
            'issues':copy.deepcopy(requirements['issues'])})
    return pending


def collect(record,asset_record=None,photo_data=None):
    """Collect only bytes declared by this immutable preparation, not newer assets."""
    pending=verify_assets(record,asset_record,photo_data)
    files={MANIFEST:manifest_bytes(record['preparation']['manifest_draft'])}
    if photo_data is not None:files[PHOTO]=photo_data
    return files,pending


def inventory(record,asset_record=None,photo_data=None):
    files,pending=collect(record,asset_record,photo_data);body=record['preparation']
    entries=[{'path':name,'role':'manifest' if name==MANIFEST else 'map_photo','bytes':len(data),'sha256':sha(data)} for name,data in sorted(files.items())]
    value={'format':FORMAT,'preparation_key':record['key'],'preparation_sha256':record['sha256'],
        'identity':copy.deepcopy(body['identity']),'manifest_sha256':sha(files[MANIFEST]),
        'asset_set_key':body.get('asset_set_key'),'asset_set_sha256':body.get('asset_set_sha256'),
        'entries':entries,'verified_uncompressed_bytes':sum(row['bytes'] for row in entries),'pending_assets':pending,
        'non_recording_files_complete':not pending,'preparation_blockers':copy.deepcopy(body['blockers']),
        'archive_built':False,'operational_export_available':False,'recording_files_included':False,
        'approval_granted':False,'publication_performed':False,
        'meaning':'Inventário dos bytes do manifesto e da capa vinculados à preparação. O total exclui gravações, pendências e sobrecarga ZIP; não é previsão do tamanho final nem autorização de exportação.'}
    return {'key':digest(value),'sha256':digest(value),'files':value}


def _manifest_from_bytes(data):
    def unique(pairs):
        result={}
        for key,value in pairs:
            if key in result:raise ConfigurationError('Manifesto contém chave JSON duplicada')
            result[key]=value
        return result
    try:value=json.loads(data,object_pairs_hook=unique)
    except (ValueError,UnicodeError) as error:raise ConfigurationError('Manifesto JSON inválido') from error
    if not isinstance(value,dict):raise ConfigurationError('Manifesto deve ser objeto')
    try:encoded=manifest_bytes(value)
    except (TypeError,ValueError) as error:raise ConfigurationError('Manifesto contém valores inválidos') from error
    if encoded!=data:raise ConfigurationError('A montagem exige os bytes canônicos exatos do manifesto')
    return value


def assemble_non_recording_files(files,expected_manifest_sha256):
    """Internal transport core. No web export or acceptance of recording resources.

    Tested with fictitious manifests. Acceptance by this component does not make
    an unreviewed preparation eligible for operational export or publication.
    """
    if not isinstance(files,dict) or MANIFEST not in files or set(files)-{MANIFEST,PHOTO}:
        raise ConfigurationError('Conjunto de arquivos fora do escopo manifesto/capa')
    files=dict(files)
    if any(not isinstance(data,bytes) for data in files.values()):raise ConfigurationError('Arquivo deve conter bytes')
    if len(files[MANIFEST])>MAX_MANIFEST or sha(files[MANIFEST])!=expected_manifest_sha256:
        raise ConfigurationError('Manifesto difere dos bytes esperados')
    manifest=_manifest_from_bytes(files[MANIFEST])
    if manifest.get('audio') or manifest.get('audio_playlists'):
        raise ConfigurationError('O núcleo desta etapa não monta recursos de gravação')
    _photo(manifest,files.get(PHOTO))
    from .manifest_validation import validate_manifest
    validation=validate_manifest(manifest)
    if not validation['valid']:raise ConfigurationError('O validador do aplicativo rejeitou o manifesto; montagem interrompida')
    output=io.BytesIO()
    with zipfile.ZipFile(output,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=9) as archive:
        for name,data in sorted(files.items()):
            info=zipfile.ZipInfo(name,date_time=(1980,1,1,0,0,0));info.create_system=3
            info.external_attr=0o100600<<16;info.compress_type=zipfile.ZIP_DEFLATED
            archive.writestr(info,data,compresslevel=9)
    data=output.getvalue()
    if len(data)>MAX_ARCHIVE:raise ConfigurationError('Montagem acima do limite técnico local de 50 MiB')
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        if archive.namelist()!=sorted(files) or archive.testzip() is not None:
            raise ConfigurationError('Conferência do ZIP montado falhou')
        entries=[]
        for name,original in sorted(files.items()):
            restored=archive.read(name);info=archive.getinfo(name)
            if restored!=original:raise ConfigurationError('ZIP não preservou os bytes originais')
            entries.append({'path':name,'bytes':len(restored),'sha256':sha(restored),'compressed_bytes':info.compress_size,'crc32':f'{info.CRC:08x}'})
    receipt={'format':'sigabem.non-recording-assembly/1','archive_sha256':sha(data),'archive_bytes':len(data),
        'manifest_sha256':expected_manifest_sha256,'entries':entries,'validator_source_sha256':digest({'files':validation['validator_files'],'bridge':validation['bridge_sha256']}),
        'recording_files_included':False,'operational_export_available':False,'approval_granted':False,
        'meaning':'Conferência interna da montagem manifesto/capa; não libera uma preparação bloqueada nem implementa pacote operacional sem áudio.'}
    return receipt,data
