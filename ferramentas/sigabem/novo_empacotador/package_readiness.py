"""Honest completion gates for a specific frozen preparation, never approval."""
from .config import digest


def report(record):
    body=record['preparation'];manifest=body['manifest_draft'];stages=[]
    def add(identifier,title,status,detail):stages.append({'id':identifier,'title':title,'status':status,'detail':detail})
    missing=[{'kind':kind,'id':row['id']} for kind,values in (('instruction',manifest['instructions']),('navigation_text',manifest['navigation_texts']['entries'])) for row in values if not isinstance(row.get('text'),str) or not row['text'].strip()]
    add('identity','Identidade e fontes','complete','Identidade e versões de origem conferidas pela leitura da preparação.')
    add('content','Textos necessários','pending' if missing else 'complete',f'{len(missing)} item(ns) sem texto. Completude textual não comprova qualidade ou fatos.')
    editorial=body.get('editorial_summary');complete=bool(editorial and editorial['editorial_complete'])
    add('editorial','Revisão editorial','complete' if complete else 'pending','Revisão do conteúdo exato concluída; aprovação física e do pacote continuam separadas.' if complete else 'Registre linguagem, sequência e contexto factual para todos os itens aplicáveis.')
    missing_data=body.get('missing_information_report')
    data_complete=bool(missing_data and missing_data['configured'] and not missing_data['parameters_without_policy'] and not any(f['policy']!='report_only' for f in missing_data['findings']))
    add('map_information','Informações do mapa','complete' if data_complete else 'pending','Políticas aplicadas aos segmentos usados; informações desconhecidas continuam registradas.' if data_complete else 'Confira as políticas não configuradas e as informações ausentes que exigem revisão ou resolução.')
    if 'access_suitability_report' in body:
        access=body['access_suitability_report']
        access_complete=access['configured'] and not any(f['policy']!='report_only' for f in access['findings'])
        add('access_suitability','Adequação das portas ao apoio visual','complete' if access_complete else 'pending',
            'Política aplicada às portas usadas. Ausências report_only permanecem registradas; isso não aprova o acesso ou o percurso.' if access_complete else 'Confira a política, as avaliações desconhecidas e as portas explicitamente inadequadas. Não inferir adequação pela acessibilidade motora.')
    if 'access_choice_plan' in body:
        choices=body['access_choice_plan']
        choices_complete=choices['configured'] and bool(choices['groups']) and not choices['pairs_without_locality_context'] and all(g['comparison_complete'] for g in choices['groups'])
        add('access_comparison','Comparação entre acessos','complete' if choices_complete else 'pending',
            'Comparação fixada para os pares dirigidos de localidades; não concede aprovação física.' if choices_complete else 'Configure a política e calcule as combinações de portas que ainda faltam comparar.')
        contract=manifest.get('producer_access_choices')
        add('access_choice_consumer','Escolha de acessos no aplicativo','complete' if contract else 'blocked',
            'Contrato para o SigaBem de homologação >= 0.21.0 incluído; importação e execução dos bytes finais ainda exigem homologação.' if contract else 'Comparação ou contexto nativo insuficientes para incluir o contrato no aplicativo; preparações históricas permanecem preservadas.')
    transitions=manifest.get('guidance_transitions',{}).get('entries',[])
    physical=sum(e.get('physical_passage_confirmed') is True and e.get('connection_review_status')=='confirmed' for e in transitions)
    add('transitions','Transições e passagem física','not_applicable' if not transitions else 'pending',f'{physical} de {len(transitions)} transição(ões) com confirmação física preservada. Ainda exigem validação operacional.' if transitions else 'Nenhum evento de transição gerado; demais pendências do mapa e percurso continuam aplicáveis.')
    assets=body['asset_requirements'];asset_ok=not assets['cover_reference_present'] or assets['bytes_verified'] and not assets['issues']
    add('media','Capa referenciada','complete' if asset_ok else 'pending','Referência ausente ou cópia compatível conferida; ausência de capa não é aprovação visual.' if asset_ok else 'Copie os bytes e resolva as pendências de formato/descrição da capa.')
    add('recordings','Gravações operacionais','blocked','Biblioteca e produção operacional ainda não entregues; o bloqueio da plataforma permanece registrado.')
    add('archive','ZIP operacional','blocked','O manifesto em rascunho e o dossiê de inspeção não substituem o arquivo operacional validado.')
    add('homologation','Homologação do arquivo final','pending','Testes da prévia e do consumidor de inspeção não homologam um ZIP operacional inexistente.')
    add('publication','Aprovação e publicação','blocked','Exigem aprovação humana vinculada ao hash dos bytes finais e conferência do recebimento.')
    return {'format':'sigabem.package-readiness/1','preparation_key':record['key'],'preparation_sha256':record['sha256'],'identity':body['identity'],
        'stages':stages,'missing_text_items':missing,'source_blockers':body['blockers'],'editorial_summary':editorial,'missing_information_report':missing_data,
        'package_ready':False,'implementation_complete':False,'approval_granted':False,'publication_performed':False,
        'source_sha256':digest(body),'meaning':'Diagnóstico do estado real da preparação; sem aprovação, exportação operacional ou percentual artificial de conclusão.'}
