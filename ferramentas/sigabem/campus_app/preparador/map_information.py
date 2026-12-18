"""Import presentation fields from the frozen map; preserve package customizations."""
import copy

def read(source):
    records=(source or {}).get('snapshot',{}).get('locality_context',{}).get('records',[])
    projection=(source or {}).get('snapshot',{}).get('map_metadata')
    rows=[projection] if projection is not None else [r for r in records if r.get('kind')=='source' and r.get('data',{}).get('type')=='map_metadata']
    if not rows:return None
    from core import require
    require(len(rows)==1,'A fonte possui mais de um cadastro de informações do mapa. Concilie no Editor.')
    row=rows[0];data=row['data']
    require(data.get('schema_version')==1,'Versão das informações do mapa incompatível.')
    require(projection is not None or data.get('description_mode')!='template','Reexporte o mapa pelo Editor para incluir a descrição com data e revisão resolvidas.')
    if projection is not None:require(data.get('map_revision')==source['snapshot']['revision'],'As informações do mapa não correspondem à revisão da fonte exportada.')
    fields={'name':data.get('name'),'location':data.get('location') or data.get('locality'),'description':data.get('description')}
    require(all(isinstance(v,str) and v.strip() for v in fields.values()),'Confira nome, local e descrição do mapa no Editor.')
    return {'record_id':row['id'],'record_revision':row.get('rev'),'source_sha256':source.get('sha256'),
            'map_revision':source['snapshot']['revision'],'fields':fields}

def apply(project,*,force=False):
    incoming=read(project.get('source'))
    if incoming is None:return None
    previous=project.get('map_information_import',{}).get('fields',{})
    defaults={'name':('','Novo projeto','Novo pacote'),'location':('','Campus do Gragoatá, Niterói — RJ'),'description':('',)}
    for key,value in incoming['fields'].items():
        current=project.get(key,'')
        if force or current in defaults[key] or current==previous.get(key):project[key]=value
    project['map_information_import']=copy.deepcopy(incoming)
    return incoming
