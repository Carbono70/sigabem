import copy,unittest
import core,editorial
from route_network import feature_alternative,route_options

def project():
    p=core.new_project('Synthetic route actions');scale=1/111195
    nodes={k:[-43.13+x*scale/.921,-22.9+y*scale] for k,x,y in [('a',0,0),('j',10,0),('t',20,0),('n',10,-31.3),('end',10,-36)]}
    segments=[]
    for id,a,b,metric in [('17a','a','j',False),('17b','j','t',False),('434','j','n',True),('436','n','end',True)]:
        segments.append({'id':id,'number':int(id) if id.isnumeric() else 17,'nodeA':a,'nodeB':b,'geometry':{'type':'LineString','coordinates':[nodes[a],nodes[b]]},'piso_tatil':not metric,'acessivel':not metric,'piso':'Pedra' if metric else 'Concreto'})
    p['source']={'sha256':'synthetic','snapshot':{'project_id':'synthetic','revision':1,'nodes':nodes,'node_metadata':{'j':{'connection_semantics':{'topology_role':'graph_connection','physical_reference':'none_declared','instruction_policy':'route_dependent'}}},'segments':segments,'pois':[{'id':id,'name':name,'source_node_id':node} for id,name,node in [('A','Origem','a'),('T','Continuação','t'),('N','Entrada N','end')]]}}
    p['selected_poi_ids']=['A','T','N'];return p

class RouteActionsTests(unittest.TestCase):
    def test_topological_branch_silent_when_continuing_straight(self):
        p=project();r=core.add_route(p,'A','T',['17a','17b'],'Continuar')
        self.assertEqual(len(r['sections']),1)
        self.assertNotIn('bifurcação',r['sections'][0]['text']);self.assertNotIn('nó',r['sections'][0]['text'])
        action=r['editorial']['route_actions'][0];self.assertEqual(action['topology']['degree'],3)
        self.assertIsNone(action['physical_reference']);self.assertFalse(action['maneuver'])
    def test_unknown_interruption_metadata_does_not_invent_rejoining(self):
        p=project();p['source']['snapshot']['segments'][0]['tatil_interrupcoes']=False
        r=core.add_route(p,'A','T',['17a','17b'],'Continuar')
        self.assertEqual(len(r['sections']),1)
        self.assertFalse(r['editorial']['route_actions'][0]['mode_change'])
        self.assertNotIn('reencontro',r['instructions']['17b']['text'])
        self.assertNotIn('tatil_interrupcoes',p['source']['snapshot']['segments'][1])
    def test_required_split_stays_pending_without_landmark(self):
        import section_partition
        p=project();r=core.add_route(p,'A','N',['17a','434','436'],'N')
        self.assertIsNone(r['sections'][0]['end_reference'])
        self.assertIn('17a',r['editorial']['mandatory_ends'])
        plan=section_partition.preview(p)
        self.assertEqual([s['segment_ids'] for s in plan['routes'][0]['sections']],[['17a'],['434','436']])
        with self.assertRaisesRegex(ValueError,'referências de chegada pendentes'):section_partition.approve(p,plan)

    def test_departure_turn_and_mode_change_are_route_dependent(self):
        p=project();r=core.add_route(p,'A','N',['17a','434','436'],'N')
        self.assertIn('Vire à direita',r['instructions']['434']['text']);self.assertIn('Deixe a referência tátil',r['instructions']['434']['text'])
        self.assertEqual([s['segment_ids'] for s in r['sections']],[['17a'],['434','436']])
        self.assertTrue(r['editorial']['route_actions'][0]['mode_change'])
    def test_collinear_metric_segments_have_one_summed_step(self):
        p=project();r=core.add_route(p,'A','N',['17a','434','436'],'N');section=r['sections'][-1]
        length=sum(x['length_m'] for x in r['path'][-2:]);self.assertAlmostEqual(section['distance_m'],length,places=2)
        self.assertIn(str(round(length))+' metros',section['text'])
        self.assertNotIn('434',section['text']);self.assertNotIn('436',section['text'])
        self.assertEqual(section['guidance_method'],'metric_guidance');self.assertFalse(r['instructions']['434']['confirmable']);self.assertTrue(r['instructions']['436']['confirmable'])
        self.assertFalse(p['source']['snapshot']['segments'][-1]['acessivel'])
    def test_condition_change_splits_even_collinear_metric_path(self):
        p=project();p['source']['snapshot']['segments'][-1]['piso']='Concreto'
        r=core.add_route(p,'A','N',['17a','434','436'],'N');self.assertEqual(len(r['sections']),3)
    def test_vehicle_alert_interrupts_group_before_zone(self):
        p=project();p['source']['snapshot']['segments'][-1]['vehicle_risk']='present'
        r=core.add_route(p,'A','N',['17a','434','436'],'N')
        self.assertEqual(r['sections'][-1]['segment_ids'],['436'])
        self.assertTrue(r['instructions']['436']['text'].startswith('Atenção: o próximo trecho'))
    def test_known_physical_reference_does_not_force_straight_route_action(self):
        p=project();p['source']['snapshot']['node_metadata']['j']={'connection_semantics':{'physical_reference':'confirmed'},'reference_description':'marco físico de ensaio'}
        r=core.add_route(p,'A','T',['17a','17b'],'Continuar');self.assertEqual(len(r['sections']),1)
        self.assertEqual(r['editorial']['route_actions'][0]['physical_reference'],'marco físico de ensaio')
    def test_existing_reviewed_text_and_audio_are_preserved_until_explicit_regeneration(self):
        p=project();r=core.add_route(p,'A','N',['17a','434','436'],'N');before=copy.deepcopy(r)
        p['audio']={'existing':{'reviewed':True}};self.assertFalse(editorial.suggest(p,r));self.assertEqual(r,before)
        self.assertTrue(p['audio']['existing']['reviewed'])

class RequiredVariantsTests(unittest.TestCase):
    def network(self):
        edges={'r':{'rampa':True,'piso_tatil':True},'s':{'escada':True,'piso_tatil':True,'acessivel':False},'plain':{'piso_tatil':True}}
        return {'a':[('b','r',100),('b','s',5),('b','plain',1)],'b':[]},edges
    def test_ramp_and_stairs_are_both_found_despite_shorter_plain_path(self):
        g,e=self.network();self.assertEqual(route_options(g,e,'a','b',1)[1][0]['edges'],['plain'])
        self.assertEqual(feature_alternative(g,e,'a','b','rampa')['edges'],['r'])
        self.assertEqual(feature_alternative(g,e,'a','b','escada')['edges'],['s'])
    def test_feature_detour_that_returns_to_same_node_is_not_an_alternative(self):
        g={'a':[('b','plain',1),('x','s',1)],'x':[('a','s',1)],'b':[]};e={'plain':{'piso_tatil':True},'s':{'escada':True}}
        self.assertIsNone(feature_alternative(g,e,'a','b','escada'))
    def test_tactile_only_preference_does_not_erase_physical_stair_restriction(self):
        g,e=self.network();path=feature_alternative(g,e,'a','b','escada',allow_metric=False)
        self.assertEqual(path['edges'],['s']);self.assertFalse(e['s']['acessivel'])
    def test_bcg_core_and_bulk_keep_both_variants_even_when_limit_is_one(self):
        import test_interconnection
        p=test_interconnection.project();p['source']['snapshot']['project_id']='synthetic';p['alternatives_per_pair']=1;p['selected_poi_ids']=['a','c']
        p['source']['snapshot']['pois'][2]['source_id']='final/GRG-FINAL-POI-GRA-NO-017'
        for s in p['source']['snapshot']['segments']:s.update(escada=True,acessivel=False)
        n=p['source']['snapshot']['nodes'];n['d']=[.0001,.0001]
        p['source']['snapshot']['segments'] +=[{'id':a+b,'nodeA':a,'nodeB':b,'rampa':True,'piso_tatil':True,'geometry':{'type':'LineString','coordinates':[n[a],n[b]]}} for a,b in [('a','d'),('d','c')]]
        choices=core.candidates(p,'a','c');self.assertEqual({c['access_variant'] for c in choices},{'ramp','stairs'})
        core.add_all_routes(p)
        self.assertEqual({r['access_variant'] for r in p['routes'] if r['origin']=='a'},{'ramp','stairs'})
        self.assertTrue(all(not r['ready'] for r in p['routes']))

if __name__=='__main__':unittest.main()
