"""Diagnostic of the exact draft using the consumer's actual pure validator.

No source mutation, recordings, ZIP production or approval. A valid structure is
not proof of byte integrity, physical accessibility or operational readiness.
"""
import json
import hashlib
import re
import subprocess
from pathlib import Path
from .config import ConfigurationError,canonical,digest

FORMAT='sigabem.manifest-diagnostic/1'
BASE=Path(__file__).resolve().parents[3]
NODE=BASE/'runtime/node/node.exe'
APP=BASE/'ferramentas/sigabem/campus_app/homologacao-novo-empacotador/src/lib/package'
BRIDGE=Path(__file__).with_name('manifest_validator.mjs')
MAX_MANIFEST=128*1024*1024
TIMEOUT=180


def validate_manifest(manifest, *, node=NODE, app=APP):
    """Use only locally installed code and send the manifest through stdin."""
    encoded=canonical(manifest).encode('utf-8')
    if len(encoded)>MAX_MANIFEST:raise ConfigurationError('Manifesto acima do limite local de 128 MiB')
    try:
        result=subprocess.run([str(node),'--disable-warning=ExperimentalWarning',str(BRIDGE),str(app)],
            input=encoded,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=TIMEOUT,check=False)
    except subprocess.TimeoutExpired as error:
        raise ConfigurationError('O validador do aplicativo excedeu 180 segundos; nenhum resultado foi certificado') from error
    except OSError as error:
        raise ConfigurationError('Validador local indisponível. Confira o Node instalado e a cópia de homologação') from error
    if result.returncode or len(result.stdout)>MAX_MANIFEST:
        raise ConfigurationError('O validador do aplicativo não concluiu a execução; nenhum resultado foi certificado')
    try:body=json.loads(result.stdout)
    except (ValueError,UnicodeError) as error:raise ConfigurationError('Resposta inválida do validador local') from error
    if (not isinstance(body,dict) or body.get('format')!='sigabem.manifest-validator-result/1'
        or type(body.get('valid')) is not bool or not isinstance(body.get('errors'),list)
        or any(not isinstance(e,str) for e in body['errors']) or body['valid']!= (not body['errors'])
        or not isinstance(body.get('inspection_errors'),list) or any(not isinstance(e,str) for e in body['inspection_errors'])
        or type(body.get('structure_check_ran')) is not bool or body['valid']!=(not body['inspection_errors'])
        or body.get('manifest_sha256')!=digest(manifest)
        or not isinstance(body.get('app_version'),str) or not re.fullmatch(r'\d+\.\d+\.\d+',body['app_version'])
        or not isinstance(body.get('validator_files'),list) or not body['validator_files']
        or not re.fullmatch('[a-f0-9]{64}',body.get('bridge_sha256',''))):
        raise ConfigurationError('O resultado não comprova a validação dos bytes exatos deste manifesto')
    for row in body['validator_files']:
        if (not isinstance(row,dict) or not isinstance(row.get('path'),str) or '..' in row['path'].split('/')
            or not row['path'].endswith('.ts') or not re.fullmatch('[a-f0-9]{64}',row.get('sha256',''))):
            raise ConfigurationError('Inventário do validador local inválido')
    stages=body.get('stages')
    if (not isinstance(stages,dict) or type(stages.get('accepted')) is not bool
        or stages['accepted']!=body['valid']
        or type(stages.get('compatibility_without_voice_ok')) is not bool
        or type(stages.get('structural_check_ran')) is not bool
        or stages['structural_check_ran']!=body['structure_check_ran']
        or any(not isinstance(stages.get(field),list) or any(not isinstance(e,str) for e in stages[field]) for field in ('compatibility_errors','structural_errors'))
        or stages['accepted']!=(not stages['compatibility_errors'] and not stages['structural_errors'])):
        raise ConfigurationError('Etapas do validador local inconsistentes')
    try:
        paths=set()
        for row in body['validator_files']:
            path=(Path(app)/row['path']).resolve()
            if not path.is_relative_to(Path(app).resolve()) or row['path'] in paths or hashlib.sha256(path.read_bytes()).hexdigest()!=row['sha256']:
                raise ConfigurationError('As fontes do validador mudaram; refaça a conferência')
            paths.add(row['path'])
        if not {'schema.ts','compatibility.ts'}.issubset(paths) or hashlib.sha256(BRIDGE.read_bytes()).hexdigest()!=body['bridge_sha256']:
            raise ConfigurationError('Procedência incompleta do validador local')
    except OSError as error:raise ConfigurationError('Não foi possível conferir as fontes exatas do validador') from error
    return body


def diagnose(record):
    body=record['preparation']
    if record['sha256']!=digest(body):raise ConfigurationError('Preparação difere do hash informado')
    manifest=body['manifest_draft']
    result=validate_manifest(manifest)
    findings=[]
    # Messages are those emitted by the consumer; attach concrete frozen objects
    # only when its path identifies an unambiguous array position.
    collections={'routes':'route','sections':'section','instructions':'instruction','pois':'poi','segments':'segment','audio':'audio'}
    for index,message in enumerate(result['inspection_errors']):
        finding={'number':index+1,'message':message,'target':None}
        match=re.search(r'\b(routes|sections|instructions|pois|segments|audio)\[(\d+)\]',message)
        if match:
            collection,position=match[1],int(match[2]);rows=manifest.get(collection,[])
            if isinstance(rows,list) and position<len(rows) and isinstance(rows[position],dict):
                row=rows[position];identifier=row.get('id')
                routes=manifest.get('routes',[])
                route_ids=[]
                for route in routes if isinstance(routes,list) else []:
                    if not isinstance(route,dict) or not isinstance(route.get('id'),str):continue
                    field={'instructions':'instruction_ids','sections':'section_ids','segments':'segment_ids'}.get(collection)
                    if (collection=='routes' and route['id']==identifier) or (field and isinstance(route.get(field),list) and identifier in route[field]):route_ids.append(route['id'])
                finding['target']={'kind':collections[collection],'collection':collection,'index':position,'id':identifier,
                    'source_sha256':digest(row),'route_ids':route_ids,'segment_ids':row.get('segment_ids',[]),
                    'source_event_id':row.get('source_event_id'),'source_section_id':row.get('source_section_id')}
        findings.append(finding)
    value={'format':FORMAT,'preparation_key':record['key'],'preparation_sha256':record['sha256'],
        'manifest_sha256':digest(manifest),'identity':body['identity'],'validator':result,
        'validator_source_sha256':digest({'files':result['validator_files'],'bridge_sha256':result['bridge_sha256']}),
        'status':'structure_valid' if result['valid'] else 'structure_invalid','findings':findings,'error_count':len(findings),
        'package_ready':False,'export_blocked':True,'approval_granted':False,'publication_performed':False,
        'checks_not_performed':['archive_byte_integrity','recording_content_quality','physical_accessibility','final_archive_homologation'],
        'meaning':'Conferência estrutural do manifesto em rascunho pelo validador do aplicativo; não aprova, não libera exportação e não testa um ZIP final.'}
    return {'key':digest(value),'sha256':digest(value),'diagnostic':value}
