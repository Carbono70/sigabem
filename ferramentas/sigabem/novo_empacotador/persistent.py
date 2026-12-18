"""Pinned manual review references inside the existing versioned TOML include."""
from __future__ import annotations
import copy
import re
import tomllib
from .config import ConfigurationError

KIND='manual_review_source'


def validate_source(entry):
    fields={'kind','id','enabled','source_review_key','source_review_sha256','reason'}
    if not isinstance(entry,dict) or set(entry)!=fields or entry['kind']!=KIND:
        raise ConfigurationError('Fonte manual: campos obrigatórios kind/id/enabled/source_review_key/source_review_sha256/reason')
    if not isinstance(entry['id'],str) or not entry['id'].strip() or type(entry['enabled']) is not bool or not isinstance(entry['reason'],str) or not entry['reason'].strip():raise ConfigurationError('Identidade/ativação/motivo da fonte manual inválidos')
    if not isinstance(entry['source_review_key'],str) or not re.fullmatch(r'[a-f0-9]{64}-r[1-9][0-9]*',entry['source_review_key']):raise ConfigurationError('Escolha uma revisão manual exata, sem referência à última versão')
    if not isinstance(entry['source_review_sha256'],str) or not re.fullmatch('[a-f0-9]{64}',entry['source_review_sha256']):raise ConfigurationError('Hash da revisão manual obrigatório')


def sources(adjustments,enabled_only=True):
    return [copy.deepcopy(e) for e in (adjustments or {}).get('entries',[]) if e.get('kind')==KIND and (not enabled_only or e['enabled'])]


def update_entry(text,entry,setter):
    """Replace only the chosen flat [[entries]] block, retaining comments/rules."""
    lines=text.splitlines(keepends=True)
    starts=[i for i,line in enumerate(lines) if line.strip()=='[[entries]]']
    for pos,start in enumerate(starts):
        end=starts[pos+1] if pos+1<len(starts) else len(lines)
        block=''.join(lines[start:end]);parsed=tomllib.loads(block)['entries'][0]
        if parsed.get('id')!=entry['id']:continue
        if parsed.get('kind')!=KIND:raise ConfigurationError('ID da fonte já usado por outro tipo de ajuste')
        for key,value in entry.items():block=setter(block,'entries',key,value)
        return ''.join(lines[:start])+block+''.join(lines[end:])
    import json
    return text.rstrip()+'''\n\n[[entries]]
# kind: "specific_rule" altera o cálculo; "manual_review_source" reaplica revisão
# manual após selecionar trajetos. Não altera fatos/prosa do Mapa nem aprova o pacote.
# id: identidade estável desta fonte. enabled: true ativa; false preserva desativada.
# source_review_key: 64 hex minúsculos + "-rN", N inteiro >=1; nunca "latest".
# source_review_sha256: 64 hex minúsculos, verificados antes e durante a geração.
# reason: justificativa do vínculo. Incompatibilidades geram relatório, sem fallback.
'''+''.join(k+' = '+json.dumps(v,ensure_ascii=False)+'\n' for k,v in entry.items())
