"""Explicit local consumer targets; production reference never connects to Cloud."""
import json,re
from pathlib import Path
from .config import ConfigurationError,digest
from .consumer_testing import environment as homologation_environment,file_sha
from .manifest_validation import APP

ROOT=APP.parents[5]
REFERENCE=APP.parents[3]/'frontend-validation'
TARGETS={'homologation':{'name':'Homologação local','app':APP,'base':'http://127.0.0.1:8786'},
 'production_reference':{'name':'Referência local de produção','app':REFERENCE/'src/lib/package','base':'http://127.0.0.1:8787'}}

def target(key):
    if key not in TARGETS:raise ConfigurationError('Consumidor: homologation ou production_reference')
    return TARGETS[key]

def environment(key):
    selected=target(key)
    if key=='homologation':return homologation_environment()
    env=homologation_environment()
    # Runtime dependencies are shared; the reference build/service are separate.
    issues=[s for s in env['issues'] if not s.startswith('Homologação local indisponível')]
    try:
        import urllib.request
        build=json.loads((REFERENCE/'.lovable/pwa-output.json').read_text(encoding='utf-8'));public=(REFERENCE/build['publicDir']).resolve()
        if not public.is_relative_to(REFERENCE.resolve()) or not build['precacheCount']:raise ConfigurationError('Build da referência inválido')
        inventory={name:file_sha(public/name) for name in sorted(set(build['requiredFiles'])|{'sw.js'}) if (public/name).resolve().is_relative_to(public)}
        opener=urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open(selected['base']+'/api/reference-health',timeout=3) as response:health=json.load(response)
        if health.get('service')!='sigabem-production-reference-local' or health.get('build_sha256')!=digest(inventory) or health.get('local_only') is not True:raise ConfigurationError('Referência local divergente')
        env['consumer']={'base':selected['base'],'service':health['service'],'version':health['version'],'build_sha256':digest(inventory),'files':len(inventory),'source_kind':'local_production_reference'}
    except (OSError,ValueError,KeyError,TypeError) as error:issues.append('Referência de produção local indisponível: '+str(error)[:300])
    env.update(ready=not issues,issues=issues)
    return env
