"""Explicit acceptance of exact final bytes, separate from production/publication."""
from .config import ConfigurationError,digest

CHECKS=('route_content','browser_interface','offline_operation','recording_quality','physical_conditions')

def compose(release,check,previous,status,checks,evidence,actor,reason,created_at):
    if status not in ('approved','revoked'):raise ConfigurationError('Decisão final deve ser approved ou revoked')
    for value in (actor,reason):
        if not isinstance(value,str) or not value.strip() or len(value)>2000:raise ConfigurationError('Informe responsável e justificativa válidos')
    if not isinstance(evidence,list) or not 1<=len(evidence)<=50 or any(not isinstance(e,str) or not e.strip() or len(e)>4000 for e in evidence):raise ConfigurationError('Informe referências de evidência da homologação')
    if not isinstance(checks,dict) or set(checks)!=set(CHECKS) or any(type(v) is not bool for v in checks.values()):raise ConfigurationError('Informe explicitamente todas as verificações finais')
    if check['check']['release_key']!=release['key'] or check['check']['release_sha256']!=release['sha256']:raise ConfigurationError('Conferência final pertence a outro artefato')
    if status=='approved' and (not check['check']['passed'] or not all(checks.values())):raise ConfigurationError('Aprovação exige testes automáticos e todas as conferências humanas')
    if previous and previous['approval']['release_key']!=release['key']:raise ConfigurationError('Histórico pertence a outro artefato')
    revision=previous['revision']+1 if previous else 1
    body={'format':'sigabem.release-approval/1','release_key':release['key'],'release_sha256':release['sha256'],
        'archive_sha256':release['release']['archive_sha256'],'check_key':check['key'],'check_sha256':check['sha256'],
        'revision':revision,'parent_sha256':previous['sha256'] if previous else None,'status':status,'checks':checks,
        'evidence':[e.strip() for e in evidence],'actor':actor.strip(),'reason':reason.strip(),'created_at':created_at,
        'publication_performed':False,'meaning':'Aceite humano do ZIP exato; não representa publicação no repositório.'}
    return {'key':release['key']+'-r'+str(revision),'revision':revision,'sha256':digest(body),'approval':body}
