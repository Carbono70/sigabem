"""Audit only the native access observations used by distributed routes."""
import copy
from collections import Counter
from access_profile import validate
from .config import ConfigurationError, digest

POLICIES=('report_only','require_review','require_resolution')
COMMENTS=(
    'accesses.unknown_suitability_policy: report_only registra a avaliação desconhecida;',
    'require_review exige avaliação ou aceite justificado; require_resolution exige esclarecer o dado antes da aprovação.',
    'Adequação ao apoio visual vem do acesso no Editor; disponibilidade e acessibilidade motora não comprovam adequação.',
    'Não remove trajetos nem transforma desconhecido em inadequado. Avaliação explicitamente inadequada exige revisão própria.')


def validate_settings(settings):
    if not isinstance(settings,dict):raise ConfigurationError('accesses: informe uma tabela')
    from .access_choices import validate_settings as validate_choice
    validate_choice(settings)
    if 'unknown_suitability_policy' in settings and settings['unknown_suitability_policy'] not in POLICIES:
        raise ConfigurationError('accesses.unknown_suitability_policy: report_only, require_review ou require_resolution')


def audit(snapshot,candidate):
    if digest(snapshot)!=candidate['package']['map']['source_snapshot_sha256']:
        raise ConfigurationError('Revisão dos acessos exige o snapshot exato do candidato')
    document=candidate['package']['configuration']['effective']['configuration']
    settings=document.get('accesses',{});validate_settings(settings)
    policy=settings.get('unknown_suitability_policy');profile=document['support_profile']
    points={p['id']:p for p in snapshot['pois']};usage={};entries=[];findings=[]
    for pair in candidate['package']['pairs']:
        for route in pair['routes']:
            for role in ('origin','destination'):
                identifier=route[role+'_id']
                usage.setdefault(identifier,[]).append({'route_id':route['id'],'pair_id':pair['id'],'role':role,
                    'locality_id':pair['request'].get(role+'_locality_id')})
    for identifier in sorted(usage):
        point=points.get(identifier);status='unknown';observation=None;invalid=False
        if point is None:invalid=True
        else:
            metadata=point.get('source_metadata',{})
            value=metadata.get('access_suitability') if isinstance(metadata,dict) else None
            if isinstance(metadata,dict) and 'access_suitability' in metadata:
                try:
                    validate(value);observation=copy.deepcopy(value.get(profile));status=observation['status'] if observation else 'unknown'
                except (ValueError,TypeError):invalid=True
        entry={'poi_id':identifier,'name':point.get('name',identifier) if point else identifier,'support_profile':profile,
               'status':status,'observation':observation,'source_sha256':digest(point) if point else None,
               'usage':usage[identifier],'source':'frozen_map_access','invalid':invalid}
        entries.append(entry)
        if invalid:code,level='access_suitability_invalid','require_resolution'
        elif status=='unsuitable':code,level='access_explicitly_unsuitable','require_review'
        elif status=='unknown':code,level='access_suitability_unknown',policy or 'require_review'
        else:continue
        finding={'code':code,'poi_id':identifier,'name':entry['name'],'support_profile':profile,
                 'status':status,'policy':level,'policy_configured':policy is not None,'observation':observation,
                 'usage':copy.deepcopy(usage[identifier]),'source_sha256':entry['source_sha256']}
        finding['id']='access-review-'+digest(finding)[:24];findings.append(finding)
    return {'format':'sigabem.access-suitability-review/1','candidate_sha256':digest(candidate),
        'snapshot_sha256':digest(snapshot),'configuration_sha256':candidate['package']['configuration']['sha256'],
        'configured':policy is not None,'policy':policy,'entries':entries,'findings':findings,
        'counts':dict(Counter(f['policy'] for f in findings)),'map_modified':False,'routes_removed':False,'approval_granted':False,
        'limitations':['Avaliação da porta não certifica o percurso nem o interior da localidade.',
            'Desconhecido não significa inadequado; acessibilidade motora e disponibilidade são dados separados.',
            'Este relatório aplica unknown_suitability_policy; não implementa accesses.choice_policy.']}
