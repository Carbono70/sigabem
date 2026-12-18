"""Additive, immutable self-declared collector identity; never rewrites evidence."""
import copy
import re

def require(condition,message):
    if not condition:raise ValueError(message)

LOCAL=re.compile(r"[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]{1,64}")
LABEL=re.compile(r'[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?')

def valid_email(value):
    if not isinstance(value,str) or not value.isascii() or not 3<=len(value)<=254 or value.count('@')!=1:return False
    local,domain=value.split('@');labels=domain.split('.')
    return bool(LOCAL.fullmatch(local) and not local.startswith('.') and not local.endswith('.') and '..' not in local and len(domain)<=253 and len(labels)>=2 and all(LABEL.fullmatch(label) for label in labels))

def validate_profile(evidence):
    if 'operator_profile' not in evidence:return None
    p=evidence['operator_profile']
    require(isinstance(p,dict) and set(p)<={'email','name'} and valid_email(p.get('email')),'Perfil do operador inválido: informe email válido.')
    if 'name' in p:
        name=p['name'];require(isinstance(name,str) and 0<len(name)<=100 and bool(name.strip()) and not any(ord(c)<32 or ord(c)==127 for c in name),'Nome do operador inválido.')
    return p

def collector_summary(evidence):
    p=validate_profile(evidence)
    return dict(profile=copy.deepcopy(p),provided=p is not None,
                label=((p.get('name')+' · ') if p.get('name') else '')+p['email'] if p else 'Não informado (retorno legado)',
                identity_type='self_declared_email' if p else 'not_provided',technical_operator_id=evidence.get('operator_id'))
