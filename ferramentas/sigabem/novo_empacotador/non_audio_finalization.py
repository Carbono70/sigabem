"""Executable non-audio gates; no synthesis, recording or operational activation."""
import copy,re
from .config import ConfigurationError,digest
from .package_review import decisions_for,handled
from .manifest_validation import validate_manifest

FORMAT='sigabem.non-audio-finalization/1'
PLACEHOLDER=re.compile(r'\bXX\b|\bBloco X\b|\bN metros\b|\bmais de N\b')


def prepare(preparation,adaptation,inspection,review=None):
    body=preparation['preparation'];adapt=adaptation['adaptation']
    if (adaptation['sha256']!=digest(adapt) or adaptation['key']!=body['adaptation_key'] or adaptation['sha256']!=body['adaptation_sha256']
        or adapt['candidate_sha256']!=inspection['report']['candidate_sha256'] or adapt['narrative_sha256']!=inspection['report']['narrative_sha256']):
        raise ConfigurationError('Finalização exige preparação, adaptação e inspeção das mesmas fontes')
    inv,decisions=decisions_for(preparation,inspection,review);items=inv['items']
    template=copy.deepcopy(body['manifest_draft']);gates=[]
    def gate(name,title,passed,evidence):gates.append({'id':name,'title':title,'passed':bool(passed),'evidence':evidence})
    texts=[*template['instructions'],*template['navigation_texts']['entries']]
    missing=[t['id'] for t in texts if not isinstance(t.get('text'),str) or not t['text'].strip() or PLACEHOLDER.search(t['text'])]
    gate('text_content','Textos completos, sem marcadores',not missing,{'unresolved_ids':missing})
    editorial=body.get('editorial_summary')
    gate('editorial','Revisão editorial do conteúdo exato',editorial and editorial['editorial_complete'],{'editorial_review_key':body.get('editorial_review_key'),'summary':editorial})
    for kind,title,metadata_ok in (
        ('map_information','Informações do mapa',body.get('missing_information_report',{}).get('configured') and not body.get('missing_information_report',{}).get('parameters_without_policy')),
        ('access_suitability','Adequação dos acessos',body.get('access_suitability_report',{}).get('configured')),
        ('inspection','Ocorrências da inspeção',True),('route_field_review','Conferência de campo dos trajetos',bool(template['routes']))):
        subset=[i for i in items if i['kind']==kind];pending=[i['id'] for i in subset if not handled(i,decisions.get(i['id']))]
        gate(kind,title,metadata_ok and not pending,{'total':len(subset),'pending_ids':pending,'configuration_complete':bool(metadata_ok)})
    localities=adapt.get('locality_projection',{})
    gate('localities','Localidades e vínculos nativos',localities.get('status')=='ready',{'status':localities.get('status'),'issues':localities.get('issues',[])})
    choices=body.get('access_choice_plan',{})
    gate('access_comparison','Comparação completa dos acessos',choices.get('configured') and choices.get('groups') and not choices.get('pairs_without_locality_context') and all(g['comparison_complete'] for g in choices['groups']),
         {'configured':choices.get('configured',False),'groups':len(choices.get('groups',[]))})
    transitions=template.get('guidance_transitions',{}).get('entries',[])
    unresolved=[t['id'] for t in transitions if t.get('physical_passage_confirmed') is not True or t.get('connection_review_status')!='confirmed' or not t.get('native_evidence_source')]
    gate('physical_transitions','Evidências nativas das transições',not unresolved,{'total':len(transitions),'unresolved_ids':unresolved})
    transition_issues=[b['issue'] for b in body['blockers'] if b['code']=='guidance_projection_issue' and b.get('issue',{}).get('code')!='guidance_operational_activation_required']
    gate('transition_projection','Ancoragens e projeção das transições',not transition_issues,{'issues':transition_issues})
    assets=body['asset_requirements']
    gate('cover_assets','Capa vinculada e conferida',not assets['cover_reference_present'] or assets['bytes_verified'] and not assets['issues'],{'issues':assets['issues'],'asset_set_key':body.get('asset_set_key')})
    # A human approved all three editorial checks including factual context.
    # The derived template can carry that textual attestation; physical passage
    # remains independently gated above. No map facts are invented or changed.
    proposed=[];entries={e['id']:e for e in template['navigation_texts']['entries']}
    decision_index={t['id']:t.get('editorial_review',{}).get('decision') for t in template['instructions']}
    for binding in adapt['proposed_navigation_bindings']:
        entry=entries.get(binding['text_id'])
        if entry and entry.get('review_status')=='approved' and entry.get('evidence_refs'):
            entry['fact_check_status']='confirmed'
            proposed.append({k:binding[k] for k in ('route_id','purpose','text_id')})
    binding_ok=len(proposed)==len(adapt['proposed_navigation_bindings'])
    gate('phase_content','Fases textuais revisadas e rastreáveis',binding_ok,{'expected':len(adapt['proposed_navigation_bindings']),'ready':len(proposed)})
    for transition in transitions:
        decision=decision_index.get(transition['instruction_id'])
        if not decision or decision['status']!='approved' or not decision['checks'].get('factual_context'):
            unresolved.append(transition['id'])
    gate('transition_content','Instruções das transições revisadas',not unresolved,{'unresolved_ids':sorted(set(unresolved))})
    validation=validate_manifest(template);stages=validation.get('stages',{})
    gate('consumer_structure','Estrutura não relacionada à voz aceita pelo consumidor',stages.get('compatibility_without_voice_ok') and stages.get('structural_check_ran') and not stages.get('structural_errors'),
         {'structural_errors':stages.get('structural_errors',[]),'compatibility_without_voice_ok':stages.get('compatibility_without_voice_ok',False),'validator_files':validation['validator_files']})
    covered_codes={'source_review_pending','editorial_and_field_approval_required','real_media_and_recordings_required',
        'operational_import_and_execution_tests_required','final_manifest_validation_required','voice_metadata_and_verified_recordings_required',
        'event_text_unresolved','phase_text_unresolved','checkpoint_reference_unresolved','editorial_items_pending',
        'map_information_requires_action','access_suitability_requires_action','access_suitability_policy_not_configured',
        'access_choice_policy_not_configured','access_choice_context_missing','access_choice_comparison_incomplete',
        'access_choice_consumer_contract_not_ready','guidance_projection_issue','poi_name_missing','locality_projection_issue',
        'locality_navigation_projection_requires_validation'}|{i['code'] for i in assets['issues']}
    unknown=[b for b in body['blockers'] if b['code'] not in covered_codes]
    gate('known_requirements','Todos os bloqueios da preparação têm tratamento explícito',not unknown,{'unmapped_blockers':unknown})
    ready=all(g['passed'] for g in gates)
    value={'format':FORMAT,'preparation_key':preparation['key'],'preparation_sha256':preparation['sha256'],'adaptation_sha256':adaptation['sha256'],
        'review_key':review['key'] if review else None,'review_sha256':review['sha256'] if review else None,'inventory_sha256':digest(inv),
        'gates':gates,'ready_for_audio':ready,'pending_non_audio_gates':[g['id'] for g in gates if not g['passed']],
        'manifest_template':template,'manifest_template_sha256':digest(template),'proposed_phase_bindings':proposed,
        'pending_transition_activation':[t['id'] for t in transitions],
        'consumer_validation':validation,'recordings_created':False,'operational_export_available':False,'approval_granted':False,
        'remaining_audio_work':['Síntese/biblioteca/reuso compatível e controles de qualidade/escuta.','Vincular recursos produzidos aos textos, instruções e transições; concluir as associações dependentes de gravação.'],
        'remaining_after_audio':['Validar e homologar os bytes exatos do ZIP completo.','Aceite humano do artefato final e publicação confirmada no repositório.'],
        'meaning':'Gates executáveis de conteúdo, fontes e revisão não relacionados à produção de áudio. Pronto para áudio não equivale a pacote aprovado ou publicado.'}
    return {'key':digest(value),'sha256':digest(value),'finalization':value}
