"""Final-ZIP UI/offline test runner, separate from audio production."""
import json,re,subprocess,uuid,time
from pathlib import Path
from .config import ConfigurationError
from .consumer_testing import file_sha
from .consumer_targets import environment,target

WORKER=Path(__file__).with_name('release_browser_probe.cjs')

def run(root,archive_path,archive_sha256,navigation,consumer_target='homologation',cancel_event=None):
    selected=target(consumer_target);env=environment(consumer_target)
    if not env['ready']:raise ConfigurationError('Homologação indisponível: '+'; '.join(env['issues']))
    if not navigation['passed'] or not navigation['complete']:raise ConfigurationError('Conclua a navegação pelo motor antes do teste de interface')
    folder=(Path(root)/'release_evidence'/uuid.uuid4().hex).resolve();folder.mkdir(parents=True)
    worker_sha=file_sha(WORKER)
    budget=max(300,min(3600,len(navigation['routes'])*15))
    job={'base':selected['base'],'route_preferences_supported':tuple(map(int,env['consumer']['version'].split('.')))>=(0,18,0),'archive_path':str(Path(archive_path).resolve()),'archive_sha256':archive_sha256,
        'output_dir':str(folder),'playwright_module':env['runtime']['playwright'],'browser_path':env['runtime']['browser'],
        'budget_ms':budget*1000,'routes':navigation['routes'],'max_transitions':sum(len(r.get('final_session',{}).get('transitionRequirements',[])) for r in navigation['routes'])+1}
    job_path=folder/'job.json';job_path.write_text(json.dumps(job,ensure_ascii=False),encoding='utf-8')
    try:
        process=subprocess.Popen([env['runtime']['node'],str(WORKER),str(job_path)],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        deadline=time.monotonic()+budget+30;cancelled_at=None
        while process.poll() is None:
            if cancel_event is not None and cancel_event.is_set():
                if cancelled_at is None:(folder/'cancel').touch();cancelled_at=time.monotonic()
                if time.monotonic()-cancelled_at>20:process.terminate();process.wait(timeout=10);raise ConfigurationError('Teste final cancelado')
            if time.monotonic()>deadline:process.terminate();process.wait(timeout=10);raise ConfigurationError('Teste de interface excedeu seu limite; cobertura não certificada')
            time.sleep(.25)
        if cancel_event is not None and cancel_event.is_set():raise ConfigurationError('Teste final cancelado')
        if process.returncode:raise ConfigurationError('O teste de interface não emitiu resultado completo')
        result_path=folder/'result.json'
        if result_path.stat().st_size>16*1024*1024:raise ConfigurationError('Relatório de interface acima do limite')
        result=json.loads(result_path.read_text(encoding='utf-8'))
    except (OSError,ValueError,subprocess.TimeoutExpired) as error:raise ConfigurationError('Teste de interface interrompido; nenhum aceite emitido') from error
    required={'final_zip_import','screen_reader_selected','route_preferences_selected','service_worker_ready'}
    planned=navigation['routes']
    if (not isinstance(result,dict) or result.get('format')!='sigabem.release-browser-check/1' or result.get('archive_sha256')!=archive_sha256
        or result.get('status') not in ('passed','failed') or not isinstance(result.get('routes'),list)
        or not isinstance(result.get('checks'),list) or not isinstance(result.get('screenshots'),list)):
        raise ConfigurationError('Relatório de interface não pertence aos bytes testados')
    if result['status']=='passed':
        if (len(result['routes'])!=len(planned) or any(not c.get('passed') for c in result['checks']) or required!={c.get('code') for c in result['checks']}
            or result.get('external_requests') or result.get('browser_errors') or result.get('recordings_played') is not False):
            raise ConfigurationError('Cobertura de interface incompleta')
        for row,expected in zip(result['routes'],planned):
            wanted=[(c['section_id'],c['instruction_id'],c['confirmed_index']) for c in expected['checks'] if c['code']=='checkpoint_and_resume']
            actual=[(c['section_id'],c['instruction_id'],c['confirmed_index']) for c in row.get('sections',[])]
            if row.get('route_id')!=expected['route_id'] or row.get('passed') is not True or actual!=wanted:raise ConfigurationError('Trajetos/trechos não cobertos integralmente na interface')
        if not {'desktop.png','mobile.png'}.issubset({s.get('name') for s in result['screenshots']}):raise ConfigurationError('Capturas de interface incompletas')
    for shot in result['screenshots']:
        name=shot.get('name','')
        if not re.fullmatch(r'(?:desktop|mobile|failure-\d+)\.png',name) or file_sha(folder/name)!=shot.get('sha256'):raise ConfigurationError('Captura de evidência divergente')
    after=environment(consumer_target)
    if not after['ready'] or after['consumer']!=env['consumer'] or file_sha(WORKER)!=worker_sha:raise ConfigurationError('O aplicativo ou o motor mudaram durante a execução')
    return {'environment':env,'worker_sha256':worker_sha,'evidence_directory':folder.name,'result':result,
        'meaning':'Importação do ZIP final e navegação simulada pela interface offline em perfil descartável; não reproduz áudios nem certifica condições de campo.'}
