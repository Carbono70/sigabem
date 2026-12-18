import copy,io,json,unittest,zipfile
import core,map_information as info

def source():
    raw={'id':'metadata','kind':'source','rev':2,'data':{'type':'map_metadata','schema_version':1,'name':'Mapa do Campus do Gragoatá','location':'Campus do Gragoatá, Niterói — RJ','description_mode':'template','description_template':'Mapa (versão{date_ddmmaa}.{map_revision})','description':''}}
    resolved=copy.deepcopy(raw);resolved['data'].update(description='Mapa (versão151126.2466)',map_revision=2466,date_ddmmaa='151126')
    return {'sha256':'synthetic','snapshot':{'revision':2466,'locality_context':{'records':[raw]},'map_metadata':resolved}}

class MapInformationTests(unittest.TestCase):
    def test_resolved_export_has_priority_and_raw_record_is_preserved(self):
        s=source();before=copy.deepcopy(s);p=core.new_project('Novo projeto');p['source']=s;info.apply(p)
        self.assertEqual(p['name'],'Mapa do Campus do Gragoatá');self.assertEqual(p['description'],'Mapa (versão151126.2466)');self.assertEqual(s,before)
    def test_custom_package_fields_survive_and_explicit_apply_restores_source_values(self):
        p=core.new_project('Meu projeto');p.update(source=source(),location='Local personalizado',description='Texto personalizado');info.apply(p)
        self.assertEqual(p['name'],'Meu projeto');self.assertEqual(p['location'],'Local personalizado');self.assertEqual(p['description'],'Texto personalizado')
        info.apply(p,force=True);self.assertEqual(p['name'],'Mapa do Campus do Gragoatá')
    def test_later_import_updates_previous_default_but_preserves_manual_edit(self):
        p=core.new_project();p['source']=source();info.apply(p);p['location']='Meu local'
        p['source']['snapshot']['map_metadata']['data']['description']='Nova revisão';info.apply(p)
        self.assertEqual(p['description'],'Nova revisão');self.assertEqual(p['location'],'Meu local')
    def test_missing_metadata_leaves_legacy_fields_untouched(self):
        p=core.new_project('Legado');before=copy.deepcopy(p);self.assertIsNone(info.apply(p));self.assertEqual(p,before)
    def test_raw_custom_fallback_and_missing_projection_or_wrong_revision_rejected(self):
        s=source();s['snapshot'].pop('map_metadata')
        with self.assertRaisesRegex(ValueError,'Reexporte'):info.read(s)
        d=s['snapshot']['locality_context']['records'][0]['data'];d.update(description_mode='custom',description='Descrição literal');self.assertEqual(info.read(s)['fields']['description'],'Descrição literal')
        s=source();s['snapshot']['map_metadata']['data']['map_revision']=1
        with self.assertRaisesRegex(ValueError,'revisão'):info.read(s)
    def test_geojson_and_portable_keep_raw_and_resolved_metadata_separate(self):
        s=source();raw=s['snapshot']['locality_context']['records'][0];projection=s['snapshot']['map_metadata']
        records=[{'id':id,'kind':'node','data':{'coordinate':pt}} for id,pt in [('a',[0,0]),('b',[.001,0])]]
        records+=[raw,{'id':'ab','kind':'feature','layer_id':'rotas','rev':1,'data':{'nodeA':'a','nodeB':'b','piso_tatil':True,'geometry':{'type':'LineString','coordinates':[[0,0],[.001,0]]}}}]
        records+=[{'id':'poi-'+id,'kind':'feature','layer_id':'poi','data':{'name':id,'navigation_node_id':id,'geometry':{'type':'Point','coordinates':pt}}} for id,pt in [('a',[0,0]),('b',[.001,0])]]
        project={'id':'synthetic','name':'Internal name','revision':2466};geo={'type':'FeatureCollection','features':[],'gragoata':{'coordinate_system':'EPSG:4326','project':project,'records':records,'map_metadata':projection}}
        archive=io.BytesIO()
        with zipfile.ZipFile(archive,'w') as z:z.writestr('manifest.json',json.dumps({'format':'gragoata-portable','project':project,'map_metadata':projection}));z.writestr('records.json',json.dumps(records))
        for data,name in [(json.dumps(geo).encode(),'map.geojson'),(archive.getvalue(),'map.zip')]:
            imported=core.import_source(data,name);self.assertEqual(info.read(imported)['fields']['description'],'Mapa (versão151126.2466)')
            actual=next(r for r in imported['snapshot']['locality_context']['records'] if r['id']=='metadata');self.assertEqual(actual,raw)

if __name__=='__main__':unittest.main()
