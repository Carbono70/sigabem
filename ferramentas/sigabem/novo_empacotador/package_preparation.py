"""Immutable local package identities and manifest drafts; no ZIP or publication."""
import copy
import re
from datetime import datetime
from .config import ConfigurationError, digest

FORMAT = 'sigabem.package-preparation/1'


def identity(package_id, package_version, purpose):
    if not isinstance(package_id, str) or not re.fullmatch(r'[a-z0-9][a-z0-9._-]{0,127}', package_id):
        raise ConfigurationError('package_id: use 1–128 letras minúsculas, números, ponto, hífen ou sublinhado; comece com letra ou número')
    if not isinstance(package_version, str) or not re.fullmatch(r'[0-9A-Za-z][0-9A-Za-z.+_-]{0,63}', package_version):
        raise ConfigurationError('package_version: use 1–64 letras, números, ponto, +, hífen ou sublinhado; comece com letra ou número')
    if purpose not in ('guidance', 'interface_test'):
        raise ConfigurationError('Finalidade: guidance ou interface_test')
    return {'package_id': package_id, 'package_version': package_version, 'purpose': purpose}


def asset_requirements(snapshot):
    """Resolve the map's exact cover reference, without choosing another photo."""
    records = {row['id']: row for row in snapshot.get('editor_records', []) if not row.get('deleted')}
    metadata = [row for row in records.values() if row.get('kind') == 'source' and row.get('data', {}).get('type') == 'map_metadata']
    covers = {row['data']['cover_photo_id'] for row in metadata if row['data'].get('cover_photo_id')}
    issues = []; required = []
    if len(covers) > 1: issues.append({'code': 'conflicting_cover_photo_sources', 'photo_ids': sorted(covers)})
    inventory = {row['hash']: row for row in snapshot.get('media_inventory', [])}
    for photo_id in sorted(covers):
        photo = records.get(photo_id)
        if not photo or photo.get('kind') != 'photo':
            issues.append({'code': 'cover_photo_missing', 'photo_id': photo_id}); continue
        sha = photo.get('data', {}).get('media_hash'); asset = inventory.get(sha)
        if not isinstance(sha, str) or not re.fullmatch(r'[a-f0-9]{64}', sha) or not asset:
            issues.append({'code': 'cover_media_inventory_missing', 'photo_id': photo_id}); continue
        required.append({'role': 'map_photo', 'photo_id': photo_id, 'source_sha256': digest(photo),
            'media_hash': sha, 'mime': asset.get('mime'), 'declared_bytes': asset.get('size'),
            'content_status': 'not_copied_or_byte_verified'})
        issues.append({'code': 'cover_bytes_not_frozen', 'photo_id': photo_id, 'media_hash': sha})
    # All originals remain referenced in the frozen snapshot; this inventory
    # neither invents a cover nor treats declared size/hash as byte verification.
    return {'cover_reference_present': bool(covers), 'required': required, 'issues': issues,
        'bytes_verified': False, 'meaning': 'Inventário de requisitos; não contém nem certifica arquivos binários.'}


def map_information(snapshot):
    rows = [r for r in snapshot.get('editor_records', []) if not r.get('deleted') and r.get('kind') == 'source' and r.get('data', {}).get('type') == 'map_metadata']
    result = {}; issues = []
    for field in ('description', 'location', 'institution', 'created_at'):
        values = [r['data'][field] for r in rows if field in r['data']]
        if not values: continue
        if any(not isinstance(value, str) for value in values) or len(set(values)) != 1:
            issues.append({'code': 'map_information_invalid_or_conflicting', 'field': field}); continue
        result[field] = values[0]
    return result, issues


def compose(adaptation_record, candidate, snapshot, values, created_at, *, method_version='package-preparation/7', asset_set=None, guidance_review=None, editorial_review=None):
    if method_version not in ('package-preparation/1','package-preparation/2','package-preparation/3','package-preparation/4','package-preparation/5','package-preparation/6','package-preparation/7','package-preparation/8','package-preparation/9'):
        raise ConfigurationError('Método de preparação não suportado')
    if method_version not in ('package-preparation/3','package-preparation/4','package-preparation/5','package-preparation/6','package-preparation/7','package-preparation/8','package-preparation/9') and guidance_review is not None:
        raise ConfigurationError('Preparação histórica não aceita nova revisão de transições')
    if method_version not in ('package-preparation/4','package-preparation/5','package-preparation/6','package-preparation/7','package-preparation/8','package-preparation/9') and editorial_review is not None:
        raise ConfigurationError('Preparação histórica não aceita nova revisão editorial')
    if method_version == 'package-preparation/1' and asset_set is not None:
        raise ConfigurationError('Preparação histórica não aceita vincular novos ativos')
    values = identity(**values)
    try:
        moment = datetime.fromisoformat(created_at)
        if moment.tzinfo is None: raise ValueError('timezone required')
    except (ValueError, TypeError) as error:
        raise ConfigurationError('Data de preparação exige fuso horário') from error
    adaptation = adaptation_record['adaptation']
    if (adaptation_record['sha256'] != digest(adaptation) or adaptation['candidate_sha256'] != digest(candidate)
        or adaptation['snapshot_sha256'] != digest(snapshot)):
        raise ConfigurationError('Preparação exige fontes exatas da adaptação')
    config = candidate['package']['configuration']['effective']['configuration']
    assets = asset_requirements(snapshot)
    if asset_set is not None:
        media = asset_set['assets']
        if asset_set['sha256'] != digest(media) or media['adaptation_key'] != adaptation_record['key'] or media['adaptation_sha256'] != adaptation_record['sha256'] or media['snapshot_sha256'] != digest(snapshot):
            raise ConfigurationError('Ativos não pertencem às fontes da preparação')
        verified = {row['photo_id'] for row in media['entries'] if row['bytes_verified']}
        issues = [row for row in assets['issues'] if not (row['code']=='cover_bytes_not_frozen' and row['photo_id'] in verified)] + copy.deepcopy(media['issues'])
        assets['issues'] = list({digest(row):row for row in issues}.values())
        assets['bytes_verified'] = media['all_referenced_bytes_verified']
        assets['frozen_entries'] = copy.deepcopy(media['entries'])
        assets['meaning'] = 'Ativos vinculados ao conjunto congelado; verificação dos bytes não concede aprovação.'
    blockers = [copy.deepcopy(row) for row in adaptation['blockers'] if row['code'] != 'package_identity_and_manifest_required'] + copy.deepcopy(assets['issues'])
    blockers.append({'code': 'final_manifest_validation_required'})
    blockers.append({'code': 'voice_metadata_and_verified_recordings_required'})
    map_info, map_issues = map_information(snapshot)
    blockers.extend(map_issues)
    map_name = snapshot.get('project_name')
    if not isinstance(map_name, str) or not map_name.strip() or len(map_name) > 200:
        blockers.append({'code': 'map_name_missing_or_too_long'})
    projection = adaptation.get('locality_projection')
    required = ['producer-route-ranking-v1', 'navigation-phase-timing-v1', 'navigation-texts-v1']
    if projection and projection['status'] == 'ready': required.extend(projection['required_features'])
    if adaptation['manifest_fields'].get('guidance_transitions'):
        required.append('guidance-transitions-v1')
    draft = {'format': 'campus-accessible-navigation', 'schema_version': 2,
        'package_id': values['package_id'], 'package_version': values['package_version'],
        'campus_id': snapshot['project_id'], 'source_revision': snapshot['revision'],
        'generated_at': created_at, 'publication_status': 'draft', 'map_name': map_name,
        'compatibility': {'app_id': 'sigabem', 'min_app_version': '0.20.0', 'required_features': sorted(set(required))},
        **copy.deepcopy(adaptation['manifest_fields']), 'audio': [],
        'source_info': {'sha256': digest(snapshot), 'candidate_sha256': digest(candidate),
            'configuration_sha256': adaptation['configuration_sha256'], 'adaptation_sha256': adaptation_record['sha256']}}
    if map_info: draft['map_info'] = map_info
    if asset_set is not None and asset_set['assets']['map_media'] is not None:
        draft['map_media'] = copy.deepcopy(asset_set['assets']['map_media'])
    if editorial_review is not None:
        from .editorial_review import project
        draft.update(project(adaptation_record,editorial_review))
        if not editorial_review['review']['summary']['editorial_complete']:
            blockers.append({'code':'editorial_items_pending','summary':copy.deepcopy(editorial_review['review']['summary'])})
    if guidance_review is not None:
        review=guidance_review['review']
        if guidance_review['sha256']!=digest(review) or review['adaptation_key']!=adaptation_record['key'] or review['adaptation_sha256']!=adaptation_record['sha256'] or review['snapshot_sha256']!=digest(snapshot):
            raise ConfigurationError('Revisão de transições pertence a outras fontes')
        draft['guidance_transitions']=copy.deepcopy(review['proposed_contract'])
        blockers=[row for row in blockers if row['code']!='guidance_projection_issue']
        blockers.extend({'code':'guidance_projection_issue','issue':copy.deepcopy(issue)} for issue in review['issues'])
    owner = {'map_id': snapshot['project_id'], 'configuration_id': config['id'], 'support_profile': config['support_profile']}
    body = {'format': FORMAT, 'method_version': method_version, 'identity': values,
        'owner': owner, 'adaptation_key': adaptation_record['key'], 'adaptation_sha256': adaptation_record['sha256'],
        'candidate_key': adaptation_record['candidate_key'], 'created_at': created_at,
        'manifest_draft': draft, 'asset_requirements': assets, 'blockers': blockers,
        'state': 'draft_blocked', 'export_blocked': True, 'operational': False,
        'approval_granted': False, 'publication_performed': False,
        'meaning': 'Identidade local vinculada a esta preparação. Não há ZIP, aprovação ou reserva no repositório.'}
    if method_version in ('package-preparation/2','package-preparation/3','package-preparation/4','package-preparation/5','package-preparation/6','package-preparation/7','package-preparation/8','package-preparation/9'):
        body.update(asset_set_key=asset_set['key'] if asset_set else None, asset_set_sha256=asset_set['sha256'] if asset_set else None)
    if method_version in ('package-preparation/3','package-preparation/4','package-preparation/5','package-preparation/6','package-preparation/7','package-preparation/8','package-preparation/9'):
        body.update(guidance_review_key=guidance_review['key'] if guidance_review else None,guidance_review_sha256=guidance_review['sha256'] if guidance_review else None)
    if method_version in ('package-preparation/4','package-preparation/5','package-preparation/6','package-preparation/7','package-preparation/8','package-preparation/9'):
        from .missing_information import audit
        missing=audit(snapshot,candidate)
        for finding in missing['findings']:
            if finding['policy']!='report_only':blockers.append({'code':'map_information_requires_action','finding':copy.deepcopy(finding)})
        body.update(editorial_review_key=editorial_review['key'] if editorial_review else None,editorial_review_sha256=editorial_review['sha256'] if editorial_review else None,
                    editorial_summary=copy.deepcopy(editorial_review['review']['summary']) if editorial_review else None,missing_information_report=missing)
    if method_version in ('package-preparation/5','package-preparation/6','package-preparation/7','package-preparation/8','package-preparation/9'):
        from .access_review import audit as audit_accesses
        access_report=audit_accesses(snapshot,candidate)
        body['access_suitability_report']=access_report
        if not access_report['configured']:
            blockers.append({'code':'access_suitability_policy_not_configured'})
        for finding in access_report['findings']:
            if finding['policy']!='report_only':
                blockers.append({'code':'access_suitability_requires_action','finding':copy.deepcopy(finding)})
    if method_version in ('package-preparation/6','package-preparation/7','package-preparation/8','package-preparation/9'):
        from .access_choices import compare
        choices=compare(snapshot,candidate)
        body['access_choice_plan']=choices
        if not choices['configured']:blockers.append({'code':'access_choice_policy_not_configured'})
        if choices['pairs_without_locality_context']:blockers.append({'code':'access_choice_context_missing','pair_ids':choices['pairs_without_locality_context']})
        for group in choices['groups']:
            if not group['comparison_complete']:blockers.append({'code':'access_choice_comparison_incomplete','group_id':group['id'],'issues':copy.deepcopy(group['issues'])})
        if method_version=='package-preparation/6':
            blockers.append({'code':'access_choice_consumer_integration_required'})
        else:
            from .access_choices import consumer_contract
            contract=consumer_contract(choices)
            if contract is None or not draft.get('locality_navigation'):
                blockers.append({'code':'access_choice_consumer_contract_not_ready'})
            else:
                draft['producer_access_choices']=contract
                draft['compatibility']['min_app_version']='0.21.0'
                draft['compatibility']['required_features']=sorted(set(draft['compatibility']['required_features']+['producer-access-choices-v1']))
    if method_version in ('package-preparation/8','package-preparation/9'):
        from .departure_projection import project as project_departure,FEATURE,MIN_APP_VERSION
        coverage=project_departure(adaptation_record)
        if coverage is not None:
            draft['departure_preparation_coverage']=coverage
            draft['compatibility']['required_features']=sorted(set(draft['compatibility']['required_features'])|{FEATURE})
            draft['compatibility']['min_app_version']=MIN_APP_VERSION
            if method_version=='package-preparation/8':
                blockers.append({'code':'departure_coverage_navigation_runtime_required'})
            else:
                blockers[:]=[b for b in blockers if b['code'] not in {'departure_handoff_consumer_validation_required','departure_coverage_navigation_runtime_required'}]
    return body
