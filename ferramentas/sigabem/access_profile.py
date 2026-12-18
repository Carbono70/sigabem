"""Explicit access observations by support profile; no mobility inference."""
from datetime import datetime


def validate(value, Problem=ValueError):
    def require(ok, message):
        if not ok: raise Problem(message)
    require(isinstance(value,dict) and set(value)<= {'visual'},'Adequação do acesso: somente perfil visual está implementado.')
    for record in value.values():
        require(isinstance(record,dict) and set(record)=={'status','note','reviewed_at'},'Avaliação do acesso exige status, note e reviewed_at.')
        require(record['status'] in ('suitable','unsuitable','unknown'),'Adequação do acesso: situação inválida.')
        require(isinstance(record['note'],str) and len(record['note'])<=2000,'Nota da adequação: texto de até 2000 caracteres.')
        require(record['status']=='unknown' or bool(record['note'].strip()),'Avaliação conhecida exige evidência ou justificativa.')
        try:
            require(isinstance(record['reviewed_at'],str) and len(record['reviewed_at'])<=40,'Data da avaliação inválida.')
            moment=datetime.fromisoformat(record['reviewed_at'])
            require(moment.tzinfo is not None,'Data da avaliação exige fuso horário.')
        except (TypeError,ValueError) as error:
            raise Problem('Data da avaliação inválida ou sem fuso horário.') from error
    return value
