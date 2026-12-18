"""Apply declared missing-data policies to the native segments actually used."""
import math
import unicodedata
from collections import Counter
from .config import digest

FIELDS={'tactile_paving':'piso_tatil','floor_material':'piso','floor_condition':'estado','tactile_condition':'tactile_condition','obstacles':'obstacles','stairs':'escada','ramp':'rampa','slope_grade':'slope_grade','slope_direction':'slope_direction','ramp_slope_direction':'slope_direction','vehicle_crossing':'vehicle_crossing','flood_prone':'flood_prone','accessibility':'acessivel','step_count':'step_count','warning_tactile_paving':'warning_tactile_paving'}
POLICIES=('report_only','require_review','require_resolution')


def unknown(value):
    if value is None:return True
    if isinstance(value,str):
        folded=''.join(c for c in unicodedata.normalize('NFKD',value.strip().casefold()) if not unicodedata.combining(c))
        return folded in ('','unknown','nao informado','nao informada','nao avaliado','nao avaliada','desconhecido','desconhecida')
    return False


def audit(snapshot,candidate):
    guidance=candidate['package']['configuration']['effective']['configuration'].get('guidance',{})
    settings=guidance.get('missing_information',{}) if isinstance(guidance,dict) else {}
    usage={};findings=[];not_configured=[]
    for pair in candidate['package']['pairs']:
        for route in pair['routes']:
            for sid in route['segment_ids']:usage.setdefault(sid,[]).append(route['id'])
    segments={s['id']:s for s in snapshot['segments']}
    def add(sid,parameter,field,value,policy,code='map_information_missing'):
        row={'code':code,'segment_id':sid,'parameter':parameter,'field':field,'value':value,'policy':policy,'source':'frozen_map_snapshot','snapshot_sha256':snapshot_hash}
        row['id']='map-information-'+digest(row)[:24];findings.append(row)
    snapshot_hash=digest(snapshot)
    if not isinstance(settings,dict):settings={};findings.append({'id':'invalid-policy-table','code':'invalid_missing_information_table','policy':'require_resolution'})
    for key,value in settings.items():
        if key not in {*FIELDS,'default_action'} or not isinstance(value,str) or value not in POLICIES:
            findings.append({'id':'invalid-policy-'+digest([key,value])[:24],'code':'invalid_missing_information_policy','parameter':key,'value':value,'policy':'require_resolution'})
    for parameter,field in FIELDS.items():
        policy=settings.get(parameter,settings.get('default_action'))
        if policy not in POLICIES:not_configured.append(parameter);continue
        for sid in sorted(usage):
            s=segments[sid];value=s.get(field);missing=unknown(value);source_field=field
            if parameter in ('tactile_paving','stairs','ramp','flood_prone','accessibility'):missing=type(value) is not bool
            elif parameter=='floor_condition':
                value=s.get('floor_condition',s.get('estado'));missing=unknown(value)
                source_field='floor_condition' if 'floor_condition' in s else 'estado'
            elif parameter=='floor_material':missing=not isinstance(value,str) or unknown(value)
            elif parameter=='tactile_condition':
                if s.get('piso_tatil') is not True:continue
            elif parameter=='obstacles':
                missing=not (isinstance(value,list) and bool(value))
            elif parameter=='step_count':
                if s.get('escada') is not True:continue
                missing=type(value) is not int or value<1
            elif parameter in ('slope_direction','ramp_slope_direction'):
                if parameter=='ramp_slope_direction':
                    if s.get('rampa') is not True:continue
                else:
                    grade=s.get('slope_grade')
                    inclined=(type(grade) in (int,float) and math.isfinite(grade) and grade!=0) or (isinstance(grade,str) and not unknown(grade) and grade.strip().casefold() not in ('0','flat','plano','plana','level','nivelado','nivelada'))
                    if s.get('rampa') is not False or not inclined:continue
                missing=value not in ('forward','reverse')
            elif parameter=='vehicle_crossing':
                if s.get('rua') is True or s.get('piso_tatil') is not False:continue
                missing=type(value) is not bool
            elif parameter=='warning_tactile_paving':
                if s.get('rampa') is not True and s.get('escada') is not True:continue
                for end in ('a','b'):
                    endpoint=field+'_'+end
                    if type(s.get(endpoint)) is not bool:add(sid,parameter,endpoint,s.get(endpoint),policy)
                continue
            if missing:add(sid,parameter,source_field,value,policy)
    return {'format':'sigabem.missing-map-information/1','snapshot_sha256':snapshot_hash,'configuration_sha256':candidate['package']['configuration']['sha256'],
        'configured':bool(settings),'parameters_without_policy':not_configured,'used_segment_count':len(usage),'segment_usage':usage,'findings':findings,
        'counts':dict(Counter(f['policy'] for f in findings)),'map_modified':False,
        'limitations':['Campos não configurados não são tratados como verificados.','Inventário vazio de obstáculos não prova ausência física.','Alerta A/B não usa o indicador genérico legado; ocorrências pontuais e limites físicos de subdivisões exigem análise própria.']}
