import unittest
import core
from route_network import route_options,segment_warning

class NetworkTests(unittest.TestCase):
    def test_priority_and_missing_links(self):
        edges={'t':{'piso_tatil':True},'gap':{'piso_tatil':False},'stairs':{'escada':True},'blocked':{'piso_tatil':True,'acessivel':False}}
        g={'a':[('b','stairs',1),('b','gap',20),('b','t',100),('b','blocked',2)],'b':[]}
        tier,paths=route_options(g,edges,'a','b',3)
        self.assertEqual((tier,paths[0]['edges']),('continuous',['t']))
        g['a']=[x for x in g['a'] if x[1]!='t']
        tier,paths=route_options(g,edges,'a','b',3)
        self.assertEqual((tier,paths[0]['edges']),('discontinuous',['gap']))
        g['a']=[x for x in g['a'] if x[1]!='gap']
        self.assertEqual(route_options(g,edges,'a','b',3)[0],'barriers')
        self.assertEqual(route_options(g,edges,'a','missing',3),('disconnected',[]))

    def test_project_single_step_preference_is_scoped(self):
        from route_network import F_E_STEP_ID,preferred_step_ids
        edges={F_E_STEP_ID:{'id':F_E_STEP_ID,'escada':True,'acessivel':False,'piso_tatil':False},'gap':{'id':'gap','piso_tatil':False},'other':{'id':'other','escada':True}}
        g={'a':[('b',F_E_STEP_ID,1),('b','gap',33),('b','other',0.5)],'b':[]}
        self.assertEqual(route_options(g,edges,'a','b',1)[1][0]['edges'],['gap'])
        pref=preferred_step_ids({'guidance_configuration':{'prefer_f_e_single_step':True}})
        self.assertEqual(route_options(g,edges,'a','b',1,preferred_steps=pref)[1][0]['edges'],[F_E_STEP_ID])
        self.assertEqual(route_options(g,edges,'a','b',1,preferred_steps=['other'])[1][0]['edges'],['gap'])
        self.assertEqual(route_options(g,edges,'a','b',1,preferred_steps=pref,allow_metric=False)[1],[])
        self.assertEqual(preferred_step_ids({}),())
        self.assertIn('um degrau',segment_warning({'escada':True,'step_count':1}))
        self.assertNotIn('contém escada',segment_warning({'escada':True,'step_count':1}))

    def test_known_gap_unknown_extent_and_accessibility(self):
        self.assertIn('10 metros',segment_warning({'piso_tatil':False,'length_m':10.059}))
        internal=segment_warning({'piso_tatil':True,'tatil_interrupcoes':True,'length_m':100})
        self.assertNotIn('100',internal)
        self.assertIn('extensão não foi informada',internal)
        self.assertIn('não foi informada',segment_warning({}))
        self.assertIn('não acessível',segment_warning({'acessivel':False}))
        self.assertNotIn('siga reto',segment_warning({'piso_tatil':False,'length_m':10}))

if __name__=='__main__':unittest.main()
