import copy, io, json, tempfile, unittest, wave, zipfile, subprocess
from pathlib import Path
import core, editorial

class PreparationTests(unittest.TestCase):
    def test_stairs_fallback_explicit_connections(self):
        preferred=core.candidates(self.p,'A','B')
        self.assertFalse(preferred[0]['fallback'])
        for seg in self.p['source']['snapshot']['segments']:seg['escada']=True
        found=core.candidates(self.p,'A','B')
        self.assertTrue(found[0]['fallback']);self.assertIn('escada',found[0]['warning'])
        r=core.add_route(self.p,'A','B',found[0]['segment_ids'],'Teste escada')
        self.assertIn('Trajeto com escada',r['overview'])
        self.assertTrue(any('escada' in i['text'] for i in r['instructions'].values()))
        for seg in self.p['source']['snapshot']['segments']:seg['nodeA']=None;seg['nodeB']=None
        with self.assertRaises(ValueError):core.candidates(self.p,'A','B')

    def test_forward_fusion_preserves_decisions_and_references(self):
        self.assertEqual(editorial.fluent_parts(['Continue em frente.','Continue em frente. Siga até a Entrada do Bloco B.']),['Continue em frente. Siga até a Entrada do Bloco B.'])
        for barrier in ['Ao encontrar a bifurcação em T, siga em frente.','Acompanhe a curva à esquerda.','Suba a rampa.','Siga até a próxima bifurcação em Y.']:
            parts=['Continue em frente.',barrier,'Continue em frente.']
            self.assertEqual(editorial.fluent_parts(parts),parts)

    def setUp(self):
        self.raw=(core.BASE/'verification/fonte-editor.geojson').read_bytes()
        self.p=core.new_project('Teste técnico'); self.p['distribution_format']='wav'; self.p['description']='Somente teste automatizado.'
        self.p['source']=core.import_source(self.raw,'editor.geojson')
        self.p['selected_poi_ids']=['A','B']
        self.paths=core.candidates(self.p,'A','B')
        self.r=core.add_route(self.p,'A','B',self.paths[0]['segment_ids'],'Teste A-B')
        self.model={'fingerprint':'f'*64,'voice_info':{'id':'ana','name':'Ana','locale':'pt-BR','engine':'supertonic-2', 'model_revision':'test','model_sha256':'a'*64,'config_sha256':'b'*64,'license':'OpenRAIL-M','attribution':'Fixture de teste','source_url':'https://huggingface.co/Supertone/supertonic-2','use_restriction':'Teste'},'inventory':{},'license':'Fixture'}
    def test_explicit_test_release_keeps_listening_pending(self):
        t=core.texts(self.p)[0]
        self.p['audio'][t['id']]={'key':'test','sha256':'test','reviewed':False}
        before=copy.deepcopy(self.p)
        self.assertTrue(any('escuta' in e for e in core.validate(self.p)['errors']))
        report=core.validate(self.p,interface_test_without_listening=True)
        self.assertFalse(any('escuta' in e for e in report['errors']))
        self.assertTrue(any('escuta pendente' in e for e in report['warnings']))
        self.assertEqual(before,self.p)
        self.p['audio'].clear()
        self.assertTrue(any('áudio ausente' in e for e in core.validate(self.p,interface_test_without_listening=True)['errors']))

    def test_export_preserves_source_and_routes(self):
        before=core.digest(self.raw)
        self.assertEqual(self.p['source']['snapshot']['revision'],2237)
        self.assertEqual(len(self.paths),3)
        self.assertEqual([x['number'] for x in self.r['path']],[143,141,140,139,113,114,115,116,130,131,132,133,417,138])
        self.assertEqual(core.digest(self.raw),before)
    def test_reverse_is_directional(self):
        rev=core.route_path(self.p,'B','A',list(reversed(self.r['segment_ids'])))
        self.assertEqual([not x['forward'] for x in self.r['path']],[x['forward'] for x in reversed(rev)])
    def test_disconnected_and_repeated_rejected(self):
        for ids in [self.r['segment_ids'][1:],self.r['segment_ids']+[self.r['segment_ids'][0]]]:
            with self.assertRaises(ValueError): core.route_path(self.p,'A','B',ids)
    def test_no_nearest_anchor(self):
        next(x for x in self.p['source']['snapshot']['pois'] if x['id']=='A')['source_node_id']=None
        with self.assertRaises(ValueError): core.candidates(self.p,'A','B')
    def test_pronunciation_only_synthesis_non_cascading(self):
        v={'dictionary':[{'written':'campus','spoken':'câmpus','approved':True},{'written':'câmpus','spoken':'outro','approved':True}]}
        self.assertEqual(core.synthesis_text('Campus e campusinho.',v),'câmpus e campusinho.')
        v['dictionary'][0]['approved']=False
        self.assertEqual(core.synthesis_text('campus',v),'campus')
    def test_voice_and_cache(self):
        a=core.audio_spec(self.p,'Olá',self.model);self.p['voice']['speed']=1.2
        self.assertNotEqual(a,core.audio_spec(self.p,'Olá',self.model))
        self.p['voice']['id']='dii'
        with self.assertRaises(ValueError): core.voice_settings(self.p)
    def test_editorial_suggestion_partition_and_archive(self):
        self.assertGreater(len(self.r['sections']),1)
        self.assertEqual([sid for s in self.r['sections'] for sid in s['segment_ids']],self.r['segment_ids'])
        self.assertFalse(self.r['ready'])
        self.assertEqual(self.p['editorial_archive'][-1]['status'],'suggested')
        self.r['overview']='Texto manual'
        self.assertFalse(editorial.suggest(self.p,self.r))
        self.p['editorial_profile']={'farewell':'Fim de teste.'}
        editorial.suggest(self.p,self.r,replace=True)
        self.assertEqual(self.r['farewell'],'Fim de teste.')
        self.assertTrue(any(a['route']['overview']=='Texto manual' for a in self.p['editorial_archive']))
    def test_editorial_approval_and_contextual_reuse(self):
        self.r['sections'][0]['text']='[Pendente]'
        with self.assertRaises(ValueError):editorial.approve(self.p,self.r)
        for s in self.r['sections']:s['text']='Texto aprovado.'
        for i in self.r['instructions'].values():i['text']='Instrução aprovada.'
        entries=editorial.approve(self.p,self.r)
        self.assertEqual(self.r['editorial']['approved_hash'],editorial.review_hash(self.r))
        editorial.suggest(self.p,self.r,shared=entries,replace=True)
        self.assertTrue(all(s.get('reused_from') for s in self.r['sections']))
        self.assertTrue(all(not s['reviewed'] for s in self.r['sections']))
        self.p['source']['sha256']='different'
        editorial.suggest(self.p,self.r,shared=entries,replace=True)
        self.assertFalse(any(s.get('reused_from') for s in self.r['sections']))
    def test_batch_approval_partial_and_repeat(self):
        other=core.add_route(self.p,'B','A',list(reversed(self.r['segment_ids'])),'Volta')
        other['sections'][0]['text']='[Referência pendente]'
        untouched=copy.deepcopy(other)
        for section in self.r['sections']:section['text']='Texto completo.'
        for instruction in self.r['instructions'].values():instruction['text']='Instrução completa.'
        entries,report=editorial.approve_batch(self.p)
        self.assertEqual((report['approved'],report['pending']),(1,1))
        self.assertTrue(entries);self.assertEqual(self.p['routes'][1],untouched)
        count=len(self.p['editorial_archive'])
        entries,report=editorial.approve_batch(self.p,[self.r['id']])
        self.assertEqual(report['already_approved'],1);self.assertEqual(entries,[])
        self.assertEqual(len(self.p['editorial_archive']),count)
        for ids in [[],['missing']]:
            with self.assertRaises(ValueError):editorial.approve_batch(self.p,ids)
    def test_audio_batch_selection_stale_missing_and_repeat(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);self.complete(root)
            ids=list(self.p['audio'])
            for a in self.p['audio'].values():a['reviewed']=False
            report=core.review_audio_batch(self.p,root/'audio',self.model,[ids[0]])
            self.assertEqual(report['approved'],1)
            self.assertFalse(self.p['audio'][ids[1]]['reviewed'])
            del self.p['audio'][ids[1]]
            self.p['audio'][ids[2]]['key']='0'*64
            report=core.review_audio_batch(self.p,root/'audio',self.model)
            self.assertEqual(report['pending'],2);self.assertEqual(report['already_approved'],1)
            self.assertFalse(self.p['audio'][ids[2]]['reviewed'])
            with self.assertRaises(ValueError):core.review_audio_batch(self.p,root/'audio',self.model,[])
            a=self.p['audio'][ids[0]];(root/'audio'/(a['key']+'.wav')).write_bytes(b'bad')
            report=core.review_audio_batch(self.p,root/'audio',self.model,[ids[0]])
            self.assertEqual(report['pending'],1)
    def test_v2_movement_and_destination_checkpoints(self):
        ends={s['segment_ids'][-1] for s in self.r['sections']}
        for x in self.r['path']:
            ins=self.r['instructions'][x['id']]
            self.assertEqual(ins['confirmable'],x['id'] in ends)
            self.assertNotIn('[',ins['text'])
            if x['number'] in [114,115]:
                self.assertFalse(ins['confirmable']);self.assertNotIn('avise',ins['text']);self.assertNotIn('chegada',ins['text'])
        self.assertEqual(self.r['sections'][-1]['end_reference'],'Entrada do Bloco B')
        self.assertIn('Entrada do Bloco B',self.r['sections'][-1]['text'])
        self.assertTrue(all(s['end_reference']!='Entrada do Bloco B' for s in self.r['sections'][:-1]))
    def test_no_landmark_extends_past_segment_target(self):
        from unittest.mock import patch
        from compile_map import build_graph
        edges=copy.deepcopy(build_graph(self.p['source']['snapshot'])[2])
        for i,x in enumerate(self.r['path']):
            edge=edges[x['id']];points=[[i,0],[i+1,0]]
            edge['geometry']['coordinates']=points if x['forward'] else list(reversed(points));edge['rampa']=False
        self.p['source']['snapshot']['pois']=[p for p in self.p['source']['snapshot']['pois'] if p['id'] in ['A','B']]
        self.p['editorial_profile']={'max_segments':2}
        with patch('route_network.build_graph',return_value=({},None,edges,[])):
            editorial.suggest(self.p,self.r,replace=True)
        self.assertEqual(len(self.r['sections']),1)
        self.assertEqual(sum(i['confirmable'] for i in self.r['instructions'].values()),1)
        self.assertEqual(self.r['sections'][0]['segment_ids'],self.r['segment_ids'])
    def test_upgrade_preserves_custom_text_and_audio(self):
        self.r['editorial']['generator']='editorial-local-v1'
        sid=self.r['segment_ids'][0];self.r['instructions'][sid]['text']='Texto personalizado pelo coordenador.'
        tid=self.r['id']+'-overview';self.p['audio'][tid]={'reviewed':True,'spec':{'text':self.r['overview']}}
        before=copy.deepcopy(self.p['source']);report=editorial.upgrade_project(self.p)
        self.assertEqual(self.r['instructions'][sid]['text'],'Texto personalizado pelo coordenador.')
        self.assertTrue(report['routes'][0]['customized']);self.assertTrue(report['routes'][0]['pending'])
        self.assertEqual(self.p['source'],before);self.assertTrue(self.p['audio'][tid]['reviewed'])
        self.assertTrue(any(a['status']=='before_checkpoint_v2' for a in self.p['editorial_archive']))
    def test_all_18_corrected_routes_export_real_importer_with_fixture_audio(self):
        # Isolated integration test: synthesized WAV fixtures, never user audio approvals.
        project_file=core.BASE/'workspace/projects/676dacd8b3174d45.json'
        p=json.loads(project_file.read_text(encoding='utf-8'));editorial.upgrade_project(p)
        p['audio']={};p['version']='test-checkpoints-v2'
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);audio=root/'audio';audio.mkdir()
            for r in p['routes']:
                r['ready']=True
                for s in r['sections']:s['reviewed']=True
                for ins in r['instructions'].values():ins['reviewed']=True
            for t in core.texts(p):
                spec=core.audio_spec(p,t['text'],self.model);key=core.digest(core.encoded(spec));buf=io.BytesIO()
                with wave.open(buf,'wb') as w:w.setnchannels(1);w.setsampwidth(2);w.setframerate(24000);w.writeframes(b'\x01\x00'*240)
                data=buf.getvalue();(audio/(key+'.wav')).write_bytes(data)
                p['audio'][t['id']]={'key':key,'sha256':core.digest(data),'duration_seconds':.01,'spec':spec,'reviewed':True}
            p['distribution_format']='wav';result=core.export_package(p,root,self.model);self.assertTrue(result['app_validation']['ok'])
            nav=subprocess.run(['node',str(core.BASE/'verify-checkpoints.cjs'),str(root/'exports'/result['filename'])],capture_output=True,text=True,encoding='utf-8')
            self.assertEqual(nav.returncode,0,nav.stderr);self.assertTrue(json.loads(nav.stdout)['ok'])
            with zipfile.ZipFile(root/'exports'/result['filename']) as z:
                m=json.loads(z.read('manifest.json'))
                self.assertEqual(len(m['routes']),18)
                self.assertEqual(sum(i['confirmable'] for i in m['instructions']),sum(len(r['sections']) for r in p['routes']))
                self.assertTrue(any(not i['confirmable'] for i in m['instructions']))
                self.assertTrue(all(not r['eligible'] and r['status']=='draft' for r in m['routes']))
    def complete(self,root):
        self.r['ready']=True;self.r['overview']='Teste.';
        for section in self.r['sections']:section.update(text='Teste.',reviewed=True)
        for ins in self.r['instructions'].values():ins.update(text='Teste.',reviewed=True)
        for t in core.texts(self.p):
            spec=core.audio_spec(self.p,t['text'],self.model);key=core.digest(core.encoded(spec));buf=io.BytesIO()
            with wave.open(buf,'wb') as w:w.setnchannels(1);w.setsampwidth(2);w.setframerate(24000);w.writeframes(b'\x01\x00'*240)
            data=buf.getvalue();folder=root/'audio';folder.mkdir(exist_ok=True);(folder/(key+'.wav')).write_bytes(data)
            self.p['audio'][t['id']]={'key':key,'sha256':core.digest(data),'duration_seconds':.01,'spec':spec,'reviewed':True}
    def test_complete_zip_real_importer_and_immutable_version(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);self.complete(root)
            result=core.export_package(self.p,root,self.model)
            self.assertTrue(result['app_validation']['ok'])
            with zipfile.ZipFile(root/'exports'/result['filename']) as z:
                m=json.loads(z.read('manifest.json'));self.assertEqual(len(m['audio']),2)
                self.assertFalse(m['routes'][0]['eligible']);self.assertEqual(m['schema_version'],2)
                self.assertIn('integridade.json',z.namelist())
            with self.assertRaises(ValueError):core.export_package(self.p,root,self.model)
    def test_missing_stale_tampered_and_partition(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);self.complete(root)
            self.assertEqual(core.validate(self.p,root/'audio',self.model)['errors'],[])
            self.r['overview']='Mudou.'
            self.assertTrue(any('desatualizado' in x for x in core.validate(self.p,root/'audio',self.model)['errors']))
            self.r['overview']='Teste.';a=next(iter(self.p['audio'].values()));(root/'audio'/(a['key']+'.wav')).write_bytes(b'bad')
            self.assertTrue(any('integridade' in x for x in core.validate(self.p,root/'audio',self.model)['errors']))
            self.r['sections'][0]['segment_ids']=[]
            self.assertTrue(any('particionar' in x for x in core.validate(self.p,root/'audio',self.model)['errors']))
    def test_nonexistent_poi_blocked(self):
        self.r['origin']='other'
        self.assertTrue(any('origem e destino' in x for x in core.validate(self.p)['errors']))
    def test_general_pois_real_importer_and_minimum_version(self):
        for poi_id in ['D','H','poi-alem-h-123','d2b1ed19-78df-4c53-aeb3-c62cc35ddafd']:
            self.setUp()
            next(x for x in self.p['source']['snapshot']['pois'] if x['id']=='B')['id']=poi_id
            self.p['selected_poi_ids']=['A',poi_id];self.r['destination']=poi_id
            with tempfile.TemporaryDirectory() as d:
                root=Path(d);self.complete(root)
                result=core.export_package(self.p,root,self.model)
                self.assertTrue(result['app_validation']['ok'])
                with zipfile.ZipFile(root/'exports'/result['filename']) as z:
                    self.assertEqual(json.loads(z.read('manifest.json'))['compatibility']['min_app_version'],'0.8.0')
            self.p['compatibility']={'min_app_version':'0.10.0'}
            self.assertEqual(core.minimum_app_version(self.p),'0.10.0')
        self.setUp();self.assertEqual(core.minimum_app_version(self.p),'0.6.0')

    def test_arbitrary_poi_ids_and_selection(self):
        for new_id in ['D','Z','d2b1ed19-78df-4c53-aeb3-c62cc35ddafd','campus/entrada-norte']:
            p=copy.deepcopy(self.p)
            poi=next(x for x in p['source']['snapshot']['pois'] if x['id']=='B')
            poi['id']=new_id;poi['name']='Nome oficial preservado'
            p['selected_poi_ids']=['A',new_id];p['routes'][0]['destination']=new_id
            self.assertEqual(core.candidates(p,'A',new_id)[0]['segment_ids'],self.paths[0]['segment_ids'])
            self.assertFalse(any('origem e destino' in e or 'aplicativo atual' in e or 'contrato' in e for e in core.validate(p)['errors']))
            p['selected_poi_ids']=['A']
            self.assertTrue(any('ponto' in e or 'Selecione' in e for e in core.validate(p)['errors']))

    def test_bulk_all_directions_and_idempotence(self):
        self.p['routes']=[];self.p['selected_poi_ids']=['A','B','C']
        result=core.add_all_routes(self.p)
        self.assertEqual(result['pairs'],6);self.assertEqual(result['added'],18)
        pairs={(r['origin'],r['destination']) for r in self.p['routes']}
        self.assertEqual(len(pairs),6)
        original=copy.deepcopy(self.p['routes']);second=core.add_all_routes(self.p)
        self.assertEqual(second['added'],0);self.assertEqual(self.p['routes'],original)
        self.assertTrue(all(not r['ready'] for r in self.p['routes']))
    def test_bulk_respects_limit_and_preserves_existing_edits(self):
        self.r['overview']='Preservar revisão';self.p['alternatives_per_pair']=1
        result=core.add_all_routes(self.p)
        self.assertEqual(result['added'],1);self.assertEqual(len(self.p['routes']),2)
        self.assertEqual(self.r['overview'],'Preservar revisão')
        self.p['alternatives_per_pair']=2
        self.assertEqual(len(core.candidates(self.p,'A','B')),2)
        self.assertEqual(core.add_all_routes(self.p)['added'],2)
        self.assertEqual(len(self.p['routes']),4)
    def test_bulk_reports_missing_connections_and_fewer_paths(self):
        self.p['routes']=[];s=self.p['source']['snapshot']
        self.p['selected_poi_ids']=['A','B','C']
        next(x for x in s['pois'] if x['id']=='C')['source_node_id']=None
        keep=set(self.r['segment_ids']);s['segments']=[x for x in s['segments'] if x['id'] in keep]
        result=core.add_all_routes(self.p)
        self.assertEqual(result['added'],2);self.assertEqual(result['unavailable'],4)
        self.assertTrue(any('menos alternativas' in x['reason'] for x in result['details']))
    def test_bulk_limit_validation(self):
        for value in [0,-1,1.5,True,None,21]:
            self.p['alternatives_per_pair']=value
            with self.assertRaises(ValueError):core.add_all_routes(self.p)
    def test_all_pois_loaded_independent_of_source_flags(self):
        raw=json.loads(self.raw)
        source_ids={f['id'] for f in raw['features'] if f['properties']['_gragoata']['layer_id']=='poi-simbolos'}
        imported={p['source_id'] for p in self.p['source']['snapshot']['pois']}
        self.assertEqual(imported,source_ids)
        self.assertTrue(any(p['destination'] is False for p in self.p['source']['snapshot']['pois']))
        self.assertTrue(any(p['active'] is False for p in self.p['source']['snapshot']['pois']))
    def test_local_selection_not_source_flags_controls_preparation(self):
        a=next(x for x in self.p['source']['snapshot']['pois'] if x['id']=='A')
        a['active']=False;a['destination']=False
        self.assertTrue(core.candidates(self.p,'A','B'))
        self.assertTrue(core.route_path(self.p,'A','B',self.r['segment_ids']))
        self.p['selected_poi_ids']=['B']
        with self.assertRaisesRegex(ValueError,'Selecione'):core.candidates(self.p,'A','B')
        self.assertFalse(a['active']);self.assertFalse(a['destination'])
    def test_other_poi_can_be_selected_and_route_created(self):
        self.p['routes']=[]
        d=next(x for x in self.p['source']['snapshot']['pois'] if x['name']=='Entrada do Bloco D')
        self.p['selected_poi_ids']=['A',d['id']]
        candidates=core.candidates(self.p,'A',d['id'])
        self.assertTrue(candidates)
        core.add_route(self.p,'A',d['id'],candidates[0]['segment_ids'],'A-D')
        self.assertFalse(any('exportação' in e for e in core.validate(self.p)['errors']))
    def test_selection_cannot_remove_route_endpoints(self):
        with self.assertRaisesRegex(ValueError,'já usado'):core.check_selection(self.p,['A'])
        with self.assertRaisesRegex(ValueError,'inválida'):core.check_selection(self.p,['A','B','missing'])
    def test_diagnostics_keep_original_and_resolve_segment_number(self):
        report=core.source_diagnostics(self.p['source'])
        by_id={s['id']:s for s in self.p['source']['snapshot']['segments']}
        for item in report['items']:
            self.assertIn(item['original'],self.p['source']['issues'])
            self.assertEqual(item['number'],by_id[item['segment_id']]['number'])
            self.assertTrue(item['title']);self.assertTrue(item['explanation'])
            if item['original'].get('end'):self.assertIsNotNone(item['coordinate'])
    def test_real_importer_rejects_incompatible_missing_and_mismatched(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);self.complete(root);result=core.export_package(self.p,root,self.model)
            with zipfile.ZipFile(root/'exports'/result['filename']) as z: original={n:z.read(n) for n in z.namelist()}
            for kind in ['future-app','missing-audio','text-hash']:
                files=original.copy();m=json.loads(files['manifest.json'])
                if kind=='future-app':m['compatibility']['min_app_version']='99.0.0'
                if kind=='missing-audio':del files[m['audio'][0]['path']]
                if kind=='text-hash':m['audio'][0]['text']='Texto adulterado'
                files['manifest.json']=core.encoded(m);target=root/(kind+'.zip')
                with zipfile.ZipFile(target,'w') as z:
                    for name,data in files.items():z.writestr(name,data)
                check=subprocess.run(['node',str(core.BASE/'validate-app.cjs'),str(target)],capture_output=True)
                self.assertNotEqual(check.returncode,0,kind)

if __name__=='__main__':unittest.main(verbosity=2)
