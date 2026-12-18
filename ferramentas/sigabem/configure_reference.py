"""Explicit reversible installation of Cartógrafo's municipal background reference.

The old image hash, extent, opacity and visibility stay in the layer unchanged.
--revert switches just the rendering mode back; it never restores the whole project.
"""
import argparse
from copy import deepcopy
import json
import os
from pathlib import Path
from server import Store, file_sha, uid, now, dumps

ROOT=Path(__file__).resolve().parent
MARKER='source-cartografo-georeferencing-v1'

def set_mode(store,mode,reason='Alterar referência dos fundos'):
    state=store.state(True);changes=[]
    for e in state['entities']:
        if e['id'] not in ('ortofoto','fotomosaico') or e['deleted']:continue
        if mode=='cartografo' and e['id']=='ortofoto' and not e['data'].get('cartografo_reference'):raise ValueError('Referência do Cartógrafo ainda não instalada.')
        if e['data'].get('georeferencing_mode','original')==mode:continue
        changes.append({**e,'expected_rev':e['rev'],'data':{**e['data'],'georeferencing_mode':mode}})
    if not changes:return {'unchanged':True,'mode':mode}
    checkpoint=store.backup('Antes de '+reason.lower())
    result=store.operate({'id':uid(),'session':'background-reference','actor':'Configuração local','description':reason,'expected_project_revision':state['project']['revision'],'changes':changes})
    return {'mode':mode,'checkpoint':checkpoint,'revision':result['revision'],'operation_id':result['operation_id']}

def install(store):
    state=store.state(True);existing={e['id']:e for e in state['entities']}
    if MARKER in existing:return {'already_installed':True,'note':'Use --enable ou --revert para alternar sem reinstalar.'}
    manifest=json.loads((ROOT/'audit/cartografo-reference-manifest.json').read_text(encoding='utf-8'))
    if manifest['count']!=2490 or len(manifest['tiles'])!=2490:raise ValueError('Conjunto municipal incompleto.')
    metadata=json.loads((ROOT/'audit/municipal-2019-service.json').read_text(encoding='utf-8'))
    if metadata['tileInfo']['spatialReference']['latestWkid']!=3857:raise ValueError('Projeção inesperada na origem.')
    tiles={}
    for t in manifest['tiles']:
        p=ROOT/'audit/cartografo-reference-tiles'/t['filename']
        if file_sha(p)!=t['sha256'] or p.stat().st_size!=t['bytes']:raise ValueError('Tile inconsistente: '+t['key'])
        tiles[t['key']]=t['sha256']
    for z,b in manifest['coverage'].items():
        for y in range(b[1],b[3]+1):
            for x in range(b[0],b[2]+1):
                if f'{z}/{x}/{y}' not in tiles:raise ValueError('Tile ausente na cobertura.')
    checkpoint=store.backup('Antes de instalar a referência geográfica do Cartógrafo')
    for t in manifest['tiles']:
        original=ROOT/'audit/cartografo-reference-tiles'/t['filename']
        if not (store.media/t['sha256']).exists():
            try:os.link(original,store.media/t['sha256'])
            except OSError:pass # save_media copies and verifies on other filesystems.
        media=store.save_media(original.read_bytes(),t['filename'],'image/png')
        assert media['hash']==t['sha256']
    profile={'type':'xyz','projection':'EPSG:3857','tileSize':256,'minZoom':18,'maxZoom':21,'bbox_epsg4326':manifest['bbox_epsg4326'],'tiles':tiles,
        'coverage':manifest['coverage'],'source_service':manifest['service'],'offline':True,'original_bytes_preserved':True}
    changes=[]
    for id in ('ortofoto','fotomosaico'):
        e=existing[id]
        if e['deleted']:raise ValueError('A camada foi removida: '+id)
        d=deepcopy(e['data']);d['georeferencing_mode']='cartografo'
        if id=='ortofoto':d['cartografo_reference']=profile
        changes.append({**e,'expected_rev':e['rev'],'data':d})
    report={'at':now(),'source':'Cartógrafo: municipalTilesForView / projectPoint','service':manifest['service'],'tiles':manifest['count'],'bytes':manifest['bytes'],
        'native_projection':'EPSG:3857','tile_levels':[18,19,20,21],'bbox_epsg4326':manifest['bbox_epsg4326'],
        'feature_coordinate_system':'EPSG:4326','metric_editing_projection':'EPSG:31983','geometry_migration':False,
        'photomosaic':'Existing local image and WGS84 bounds already match Cartógrafo; retained byte-for-byte.',
        'reversal':'Mais opções > Referência dos fundos > Anterior. Changes only layer rendering modes; keeps all subsequent geometry edits.',
        'manifest_sha256':file_sha(ROOT/'audit/cartografo-reference-manifest.json'),'checkpoint':checkpoint}
    changes.append({'id':MARKER,'kind':'source','expected_rev':0,'data':deepcopy(report)})
    result=store.operate({'id':uid(),'session':'background-reference','actor':'Configuração auditada','description':'Usar referência geográfica do Cartógrafo, com cópia municipal offline e modo anterior preservado','expected_project_revision':state['project']['revision'],'changes':changes})
    after={e['id']:e for e in store.state(True)['entities']}
    for id,e in existing.items():
        if id not in ('ortofoto','fotomosaico'):assert after[id]==e,id
        else:
            for k,v in e['data'].items():assert after[id]['data'][k]==v,(id,k)
    backup=store.backup('Referência do Cartógrafo instalada e mídias conferidas')
    report.update(revision=result['revision'],operation_id=result['operation_id'],verified_backup=backup,restore_test=store.restore_test(backup),existing_records_preserved=len(existing)-2)
    return report

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--data',type=Path,default=ROOT/'data');g=p.add_mutually_exclusive_group(required=True);g.add_argument('--install',action='store_true');g.add_argument('--revert',action='store_true');g.add_argument('--enable',action='store_true');p.add_argument('--report',type=Path,default=ROOT/'audit/georeference-installation.json');args=p.parse_args()
    store=Store(args.data)
    result=install(store) if args.install else set_mode(store,'original' if args.revert else 'cartografo','Voltar à referência anterior dos fundos' if args.revert else 'Reativar referência do Cartógrafo')
    if args.install and not result.get('already_installed'):args.report.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    print(dumps(result),flush=True)
