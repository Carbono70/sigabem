"""Local editorial placeholders, independent of connectivity and executable audio."""
import copy

def prepare(project,report):
    value=project.setdefault('internal_locality_texts',{'schema_version':1,'entries':[]})
    known={e['locality_id'] for e in value['entries']}
    ids={row[key] for row in report['pairs'] if row['status']=='shared_arrival' for key in ('origin','destination')}
    for locality_id in sorted(ids-known):
        value['entries'].append({'locality_id':locality_id,'arrival_text':'','departure_text':'','review_status':'draft'})
    return value

def update(project,entries):
    from core import require
    value=copy.deepcopy(project.get('internal_locality_texts',{'schema_version':1,'entries':[]}))
    known={e['locality_id']:e for e in value['entries']}
    require(isinstance(entries,list),'Textos internos inválidos.')
    for row in entries:
        require(isinstance(row,dict) and row.get('locality_id') in known,'Localidade interna não cadastrada.')
        item=known[row['locality_id']]
        for key in ('arrival_text','departure_text'):
            text=row.get(key);require(isinstance(text,str) and len(text)<=12000,'Texto interno inválido.')
            item[key]=text
        item['review_status']='draft'
    project['internal_locality_texts']=value
