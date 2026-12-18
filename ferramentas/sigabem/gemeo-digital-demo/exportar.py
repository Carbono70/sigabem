"""Snapshot somente leitura da base cartográfica para a demonstração 3D."""
import json
import math
import sqlite3
import argparse
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DB = ROOT.parent / 'data' / 'project.sqlite3'

def exportar(database=None, output=None):
    default_database=DB
    default_output=ROOT/'dist/campus.json'
    configuration=ROOT.parent/'hub/config.json'
    if configuration.is_file():
        sys.path.insert(0,str(ROOT.parent))
        from hub.server import Hub
        hub=Hub(configuration)
        default_database=hub.paths['editor']/'project.sqlite3'
        default_output=hub.paths['gemeo']/'campus.json'
    database=Path(database or default_database).resolve()
    output=Path(output or default_output).resolve()
    with sqlite3.connect(database.as_uri() + '?mode=ro', uri=True) as db:
        db.execute('BEGIN')
        project = db.execute('SELECT id,name,revision FROM project').fetchone()
        rows = db.execute('SELECT id,kind,layer_id,rev,data FROM entities WHERE deleted=0').fetchall()
    records = [(i,k,l,r,json.loads(d)) for i,k,l,r,d in rows]
    labels = {d.get('feature_id'): d.get('text') for _,k,l,_,d in records if k=='label' and l=='edificacoes-legendas'}
    features = []
    fields = ['name','short_name','building_id','height_m','levels','levels_source','representation_3d','geometry_source','geometry_review_status','review_status','reviewed','area_m2','object_type','number','piso','estado','status','observacoes','piso_tatil','tatil_direcional','tatil_interrupcoes','acessivel','rampa','escada','nodeA','nodeB','alert_kind','junction_node_id','inference_method']
    for i,k,l,r,d in records:
        if k!='feature' or not (l in ['edificacoes-contornos','limite','rotas'] or l.startswith('rotas-tatil-alerta-')): continue
        p = {key:d[key] for key in fields if key in d}
        p.update(layer=l,rev=r)
        if l=='edificacoes-contornos':
            p['name'] = labels.get(i) or d.get('name') or 'Contorno sem nome'
            # Nenhuma altura presumida é apresentada como medição.
            try: height = float(d.get('height_m') or 0)
            except (ValueError,TypeError): height = 0
            try: levels = float(d.get('levels') or 0)
            except (ValueError,TypeError): levels = 0
            p['display_height_m'] = height if height>0 else levels*3 if levels>0 else 9
            p['height_basis'] = 'registrada na base' if height>0 else 'ilustrativa: 3 m por pavimento cadastrado; altura não medida' if levels>0 else 'ilustrativa, não medida'
            multiplier = d.get('display_height_multiplier', 1)
            if isinstance(multiplier, (int, float)) and not isinstance(multiplier, bool) and math.isfinite(multiplier) and multiplier > 0 and multiplier != 1:
                p['display_height_multiplier'] = multiplier
                p['display_height_m'] *= multiplier
                p['height_basis'] = f"Altura de representação multiplicada por {multiplier:g}; altura exibida ilustrativa, não medida. Base: " + p['height_basis']
            if any(t in p['name'].lower() for t in ['piscina','campo de futebol','pista de atletismo','quadra']):
                p['display_height_m']=0.25
                p['height_basis']='superfície ilustrativa'
        features.append(dict(type='Feature',id=i,geometry=d['geometry'],properties=p))
    nodes = {i:d['coordinate'] for i,k,_,_,d in records if k=='node' and 'coordinate' in d}
    result = dict(type='FeatureCollection',metadata=dict(project_id=project[0],name=project[1],revision=project[2],exported_at=datetime.now(timezone.utc).isoformat(),crs='EPSG:4326',note='Snapshot local. Terreno plano; alturas e larguras de desenho ilustrativas. Conexões somente por nós explícitos.'),nodes=nodes,features=features)
    from semantica import build
    result['semantics'] = build(records, project[2])
    terrain_path = output.parent / 'terrain.json'
    if terrain_path.is_file():
        terrain = json.loads(terrain_path.read_text(encoding='utf-8'))
        if terrain.get('schema') != 'sigabem-terrain-v1':
            raise ValueError('Grade de terreno com esquema desconhecido.')
        result['terrain'] = terrain
        result['metadata']['note'] = 'Snapshot local com terreno derivado do LiDAR MDT 2019 do SIGeo; cotas da fonte, datum vertical não confirmado. Alturas e larguras de desenho ilustrativas. Conexões somente por nós explícitos.'
    output.parent.mkdir(parents=True,exist_ok=True)
    pending=output.with_suffix('.tmp')
    pending.write_text(json.dumps(result,ensure_ascii=False,separators=(',',':')),encoding='utf-8')
    pending.replace(output)
    print(f'Revisão {project[2]} · {len(features)} feições · {len(nodes)} nós')

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--database',type=Path)
    parser.add_argument('--output',type=Path)
    args=parser.parse_args()
    exportar(args.database,args.output)
