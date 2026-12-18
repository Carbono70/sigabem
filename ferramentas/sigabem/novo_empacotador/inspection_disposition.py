"""Explain saved inspection assessments without removing findings or approvals."""
import copy
from collections import Counter
from .config import ConfigurationError,digest
from .assessment import normalize

FORMAT='sigabem.inspection-disposition/1'
POLICIES=('report_only','require_review','require_resolution')


def evaluate(record,assessment=None):
    report=record['report']
    if record['sha256']!=digest(report) or record['key']!=digest({'narrative_key':record['narrative_key'],'report':report}):
        raise ConfigurationError('Relatório de inspeção difere da fonte congelada')
    findings=report['findings'];ids=[row['id'] for row in findings]
    if len(ids)!=len(set(ids)) or any(row.get('level') not in POLICIES for row in findings):
        raise ConfigurationError('Ocorrências duplicadas ou política de tratamento desconhecida')
    decisions={}
    if assessment is not None:
        review=assessment['review']
        if (assessment['sha256']!=digest(review) or review['report_key']!=record['key']
            or review['report_sha256']!=record['sha256']):
            raise ConfigurationError('Avaliação pertence a outra inspeção ou outros dados')
        for decision in review['assessments']:
            normalized=normalize(report,{k:decision[k] for k in ('finding_id','status','note','evidence')})
            if normalized['finding_id'] in decisions:raise ConfigurationError('Avaliação repetida para a mesma ocorrência')
            decisions[normalized['finding_id']]=decision
    rows=[]
    for finding in findings:
        decision=decisions.get(finding['id']);status=decision['status'] if decision else None;policy=finding['level']
        if policy=='require_resolution':effect='resolution_required'
        elif policy=='report_only':effect='informational'
        elif status=='accepted_exception':effect='exception_recorded'
        elif status=='reviewed':effect='review_recorded'
        else:effect='review_pending'
        rows.append({'finding_id':finding['id'],'finding_sha256':digest(finding),'title':finding['title'],
            'policy':policy,'effect':effect,'assessment_status':status,'manual_change_requested':status=='needs_change',
            'assessment':copy.deepcopy(decision),'source':copy.deepcopy(finding['source']),'target':copy.deepcopy(finding['target'])})
    counts=Counter(row['effect'] for row in rows)
    remaining=sum(row['effect'] in ('resolution_required','review_pending') or row['manual_change_requested'] for row in rows)
    body={'format':FORMAT,'report_key':record['key'],'report_sha256':record['sha256'],
        'assessment_key':assessment['key'] if assessment else None,'assessment_sha256':assessment['sha256'] if assessment else None,
        'assessment_revision':assessment['revision'] if assessment else None,'candidate_sha256':report['candidate_sha256'],
        'action_plan_sha256':report['action_plan_sha256'],'narrative_sha256':report['narrative_sha256'],
        'findings':rows,'summary':{'occurrences':len(rows),'by_effect':dict(counts),
            'resolution_required':counts['resolution_required'],'reviews_pending':counts['review_pending'],
            'reviews_recorded':counts['review_recorded'],'exceptions_recorded':counts['exception_recorded'],
            'informational':counts['informational'],'manual_changes_requested':sum(r['manual_change_requested'] for r in rows),
            'work_remaining_occurrences':remaining,'review_round_complete':remaining==0},
        'findings_removed':False,'sources_modified':False,'physical_approval_granted':False,
        'package_ready':False,'approval_granted':False,'publication_performed':False,
        'limitations':['Aplica-se somente às ocorrências desta inspeção e à versão salva escolhida.',
            'Revisão ou exceção não preenche texto, dado do mapa nem corrige a fonte.',
            'Exigir resolução permanece pendente até corrigir a fonte e gerar nova inspeção; avaliações não são transferidas.',
            'Informações do mapa, adequação de acessos e outros relatórios separados continuam com suas verificações próprias.',
            'Concluir esta rodada de revisão não homologa nem aprova o pacote ou o percurso físico.'],
        'meaning':'Efeito das avaliações salvas sobre o trabalho de revisão desta inspeção; não é gate de liberação do pacote.'}
    return {'key':digest(body),'sha256':digest(body),'disposition':body}
