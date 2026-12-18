"""Presentation derived from one immutable export snapshot; never writes a revision."""
import copy
from datetime import datetime, timezone, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

TEMPLATE='Mapa do Campus do Gragoatá (versão{date_ddmmaa}.{map_revision}) da Universidade Federal Fluminense em Niterói, RJ'

def resolved(state, at=None):
    rows=[e for e in state['entities'] if not e.get('deleted') and e['kind']=='source' and e['data'].get('type')=='map_metadata']
    if not rows:return None
    result=copy.deepcopy(rows[0]);d=result['data']
    try:zone=ZoneInfo('America/Sao_Paulo')
    except ZoneInfoNotFoundError:zone=timezone(timedelta(hours=-3),'America/Sao_Paulo')
    instant=(at or datetime.now(timezone.utc)).astimezone(zone)
    date=instant.strftime('%d%m%y');revision=state['project']['revision']
    if d.get('description_mode','custom')=='template':
        d['description']=d.get('description_template',TEMPLATE).replace('{date_ddmmaa}',date).replace('{map_revision}',str(revision))
    d.setdefault('location',d.get('locality',''))
    d.update(date_ddmmaa=date,map_revision=revision,timezone='America/Sao_Paulo',description_resolved_at=instant.isoformat())
    return result
