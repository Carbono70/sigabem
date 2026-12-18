"""Reviewable schema-1 routing configuration migration, preserving raw source."""
import copy
import hashlib
import json
import math
import re
import tomllib
from .config import ConfigurationError,configure,migrate,digest

MAX_SOURCE=1024*1024
MOVED={'alternatives_per_pair':'distribution.max_routes_per_pair','allow_metric_guidance':'preparation.allow_metric_guidance'}
NEW_SECTIONS={'calculation','alternative_search','distribution','preparation','recommendation','migration'}


def literal(value,depth=0):
    if depth>64:raise ConfigurationError('Configuração excede 64 níveis de estrutura')
    if isinstance(value,list):return '['+', '.join(literal(v,depth+1) for v in value)+']'
    if isinstance(value,dict):return '{ '+', '.join(json.dumps(k,ensure_ascii=False)+' = '+literal(v,depth+1) for k,v in value.items())+' }'
    if type(value) not in (str,int,float,bool) or type(value) is float and not math.isfinite(value):raise ConfigurationError('Tipo não suportado na migração TOML; fonte original preservada')
    return json.dumps(value,ensure_ascii=False,allow_nan=False)


def serialize(document):
    lines=['# Migração revisável do esquema 1 para 2; não é aprovação de uso.',
        '# A fonte e seus comentários permanecem em migration.source_toml.',
        '# Cálculo, busca, distribuição e preparação são decisões separadas.','']
    def section(table,path=()):
        if len(path)>64:raise ConfigurationError('Configuração excede 64 níveis de estrutura')
        def key_name(key):return key if re.fullmatch(r'[A-Za-z0-9_-]+',key) else json.dumps(key,ensure_ascii=False)
        if path:lines.extend(['['+'.'.join(key_name(p) for p in path)+']'])
        for key,value in table.items():
            if isinstance(value,dict):continue
            if path==('calculation',) and key=='direction_policy':lines.append('# Valores: explicit_edges usa os sentidos nativos; project_bidirectional preserva a convenção bidirecional explícita do projeto antigo.')
            if path==('distribution',) and key=='max_routes_per_pair':lines.append('# Inteiro de 1 a 4; mantém o limite legado, sem truncar ou aumentar silenciosamente.')
            if path==('preparation',) and key=='allow_metric_guidance':lines.append('# true permite preparar orientação por medidas; false mantém essa orientação desativada. Não confirma passagem física.')
            lines.append(key_name(key)+' = '+literal(value))
        lines.append('')
        for key,value in table.items():
            if isinstance(value,dict):section(value,(*path,key))
    section(document)
    text='\n'.join(lines)
    if tomllib.loads(text)!=document:raise ConfigurationError('Serialização TOML não preservou os valores da migração')
    return text


def flattened(value,prefix=''):
    result={}
    for key,item in value.items():
        path=prefix+'.'+key if prefix else key
        if isinstance(item,dict):result.update(flattened(item,path))
        else:result[path]=copy.deepcopy(item)
    return result


def proposal(source_toml,adjustments_toml=None,target_id=None,target_revision=None):
    if not isinstance(source_toml,str) or not source_toml.strip() or len(source_toml.encode('utf-8'))>MAX_SOURCE:raise ConfigurationError('Informe TOML de origem de até 1 MiB')
    if adjustments_toml is not None and (not isinstance(adjustments_toml,str) or len(adjustments_toml.encode('utf-8'))>MAX_SOURCE):raise ConfigurationError('Ajustes excedem o limite de 1 MiB')
    body={'format':'sigabem.configuration-migration/1','method_version':'configuration-migration/1','source_toml':source_toml,'source_toml_sha256':hashlib.sha256(source_toml.encode('utf-8')).hexdigest(),
        'adjustments_toml':adjustments_toml,'target_id':target_id,'target_revision':target_revision,'status':'blocked','issues':[],'mappings':[],'introduced_values':[],
        'converted_toml':None,'configuration_sha256':None,'original_modified':False,'approval_granted':False,'imported':False,
        'meaning':'Proposta de conversão do TOML de cálculo esquema 1; não migra projetos inteiros nem rotinas de execução.'}
    try:
        original=tomllib.loads(source_toml.removeprefix('\ufeff'));body['source_schema_version']=original.get('schema_version')
        if original.get('schema_version')!=1 or type(original.get('schema_version')) is not int:raise ConfigurationError('Este fluxo aceita somente TOML de configuração esquema 1; esquema 2 usa importação normal')
        mixed=NEW_SECTIONS.intersection(original)
        if mixed:raise ConfigurationError('Fonte mistura seções novas e antigas; revisão explícita necessária: '+', '.join(sorted(mixed)))
        routes=original.get('routes',{})
        if not isinstance(routes,dict):raise ConfigurationError('routes deve ser uma tabela de configuração')
        converted=migrate(original)
        if target_id is not None:
            if not isinstance(target_id,str) or not target_id.strip() or len(target_id)>200:raise ConfigurationError('Identificador de destino: texto não vazio de até 200 caracteres')
            converted['id']=target_id
        if target_revision is not None:
            if type(target_revision) is not int or target_revision<1:raise ConfigurationError('Revisão de destino deve ser inteira positiva')
            converted['revision']=target_revision
        converted['migration'].update(source_toml=source_toml,source_toml_sha256=body['source_toml_sha256'],conversion_method=body['method_version'])
        body['identity_changes']=[{'field':key,'source':original.get(key),'target':converted[key]} for key in ('id','revision') if original.get(key)!=converted[key]]
        for key,value in routes.items():body['mappings'].append({'source':'routes.'+key,'destination':MOVED.get(key,'recommendation.'+key),'value':copy.deepcopy(value)})
        adjustments=tomllib.loads(adjustments_toml.removeprefix('\ufeff')) if adjustments_toml else None
        config=configure(converted,adjustments)
        initial=flattened(original);effective=flattened(config.document)
        # The source archive itself is evidence, rather than a newly chosen setting.
        for path,value in effective.items():
            if path.startswith('migration.') or path in initial or path in {r['destination'] for r in body['mappings']}:continue
            body['introduced_values'].append({'path':path,'value':copy.deepcopy(value),'meaning':'Introduzido pelo método de migração/configuração; conferir antes de usar.'})
        text=serialize(config.document)
        if configure(tomllib.loads(text),adjustments).sha256!=config.sha256:raise ConfigurationError('Configuração convertida não reproduz a identidade esperada')
        body.update(status='ready_for_review',converted_toml=text,configuration_sha256=config.sha256,identity={'id':config.document['id'],'revision':config.document['revision'],'project_id':config.document['project_id']},
            preserved_sections=sorted(k for k in original if isinstance(original[k],dict) and k!='routes'))
        body['review_notes']=['Conferir a convenção de sentidos e os novos limites de busca/distribuição.','Seções preservadas não têm seu comportamento certificado por esta conversão.','A revisão/importação da configuração não aprova mapa, percurso ou pacote.']
    except (ConfigurationError,ValueError,TypeError,RecursionError,OverflowError) as error:
        body['issues'].append({'code':'migration_requires_resolution','detail':str(error)[:2000]})
    return body
