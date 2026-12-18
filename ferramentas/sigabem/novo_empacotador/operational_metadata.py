"""Exact producer metadata for the operational adapter, without building a ZIP."""
from .config import digest
from .contract import validate_candidate


def contract_plan(candidate):
    validate_candidate(candidate)
    ranking = {'contract_version': 'producer-route-ranking-v1', 'schema_version': 1,
        'candidate_sha256': digest(candidate),
        'configuration_sha256': candidate['package']['configuration']['sha256'],
        'entries': [{'route_id': route['id'], 'pair_id': pair['id'], 'rank': i+1,
                     'equivalent_m': route['score']['equivalent_m'], 'recommended': route['is_recommended']}
                    for pair in candidate['package']['pairs'] for i, route in enumerate(pair['routes'])]}
    body = {'format': 'sigabem.operational-contract-plan/1', 'candidate_sha256': digest(candidate),
        'target': 'homologation', 'operational': False, 'approval_granted': False,
        'min_app_version': '0.20.0',
        'required_features': ['producer-route-ranking-v1', 'navigation-phase-timing-v1'],
        'producer_route_ranking': ranking,
        'navigation_phase_timing': {'contract_version': 'navigation-phase-timing-v1',
            'schema_version': 1, 'arrival_guidance': 'after_final_confirmation'},
        'requirements': ['Adaptar entidades e partição sem perder fontes ou eventos.',
            'Resolver e revisar fases textuais, referências e transições.',
            'Completar os ativos reais e o construtor do pacote operacional.',
            'Validar importação, execução, escuta, homologação e aprovação dos bytes finais.'],
        'meaning': 'Plano de metadados para o adaptador; não é manifesto importável nem aprovação.'}
    return {'key': digest(body), **body}
