"""Read-only verification of final archive bytes by the consumer's real importer."""
import hashlib,json,subprocess
from pathlib import Path
from .config import ConfigurationError
from .manifest_validation import NODE,APP

BRIDGE=Path(__file__).with_name('archive_import_validator.mjs')
MAX_BYTES=50*1024*1024
TIMEOUT=180


def validate_archive(data,*,navigation=False,app=APP):
    if not isinstance(data,bytes) or not 0<len(data)<=MAX_BYTES:raise ConfigurationError('Envie ZIP de 1 byte a 50 MiB')
    try:run=subprocess.run([str(NODE),'--experimental-transform-types','--disable-warning=ExperimentalWarning',str(BRIDGE),str(app.parent),*(['navigation'] if navigation else [])],input=data,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=TIMEOUT)
    except (OSError,subprocess.TimeoutExpired) as error:raise ConfigurationError('Não foi possível concluir o importador local em 180 segundos') from error
    if run.returncode:raise ConfigurationError('O importador local falhou antes de emitir um resultado verificável')
    try:result=json.loads(run.stdout)
    except (ValueError,UnicodeError) as error:raise ConfigurationError('Resposta inválida do importador local') from error
    if (not isinstance(result,dict) or result.get('format')!='sigabem.archive-import-check/1' or type(result.get('accepted')) is not bool
        or result.get('archive_sha256')!=hashlib.sha256(data).hexdigest() or result.get('archive_bytes')!=len(data)
        or not isinstance(result.get('errors'),list) or any(not isinstance(e,str) for e in result['errors'])
        or result['accepted']!=(not result['errors']) or result['accepted']!=(isinstance(result.get('manifest'),dict))):
        raise ConfigurationError('O importador não comprovou a leitura dos bytes exatos')
    if result.get('bridge_sha256')!=hashlib.sha256(BRIDGE.read_bytes()).hexdigest():raise ConfigurationError('A ponte do importador mudou')
    paths=set()
    for row in result.get('validator_files',[]):
        path=(app.parent/row['path']).resolve()
        if not path.is_relative_to(app.parent.resolve()) or row['path'] in paths or hashlib.sha256(path.read_bytes()).hexdigest()!=row['sha256']:
            raise ConfigurationError('As fontes do importador mudaram')
        paths.add(row['path'])
    if not {'package/importer.ts','package/schema.ts','package/zip-reader.ts'}.issubset(paths):raise ConfigurationError('Inventário incompleto do importador')
    if navigation and result['accepted']:
        trace=result.get('navigation')
        if ('navigation.ts' not in paths or not isinstance(trace,dict) or trace.get('format')!='sigabem.archive-navigation-check/1'
            or not isinstance(trace.get('routes'),list) or type(trace.get('complete')) is not bool or type(trace.get('passed')) is not bool
            or [r.get('route_id') for r in trace['routes']]!=[r['id'] for r in result['manifest']['routes']]
            or trace['passed']!=(bool(trace['routes']) and all(r.get('status')=='passed' for r in trace['routes']))):
            raise ConfigurationError('Cobertura de navegação inconsistente')
    dependency_root=(app.parents[2]/'node_modules/fflate').resolve()
    if not result.get('dependencies'):raise ConfigurationError('Dependência de descompactação não identificada')
    for row in result['dependencies']:
        path=(dependency_root/row['path']).resolve()
        if row['name']!='fflate' or not path.is_relative_to(dependency_root) or hashlib.sha256(path.read_bytes()).hexdigest()!=row['sha256']:
            raise ConfigurationError('A dependência de descompactação mudou')
    return result
