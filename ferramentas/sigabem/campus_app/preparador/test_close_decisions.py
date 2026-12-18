import unittest
import core,editorial

class CloseDecisionsTests(unittest.TestCase):
    def route(self,gap,ramp=False,branch=False,rules=None):
        scale=1/111195
        xy=[(0,0),(10,0),(10,gap/2),(10,gap),(20,gap)]
        nodes={str(i):[x*scale,y*scale] for i,(x,y) in enumerate(xy)}
        segments=[{'id':str(i),'number':i,'nodeA':str(i),'nodeB':str(i+1),'geometry':{'type':'LineString','coordinates':[nodes[str(i)],nodes[str(i+1)]]},'piso_tatil':True,'rampa':ramp and i==0,'slope_direction':'forward'} for i in range(4)]
        if branch:
            nodes['branch']=[9*scale,gap*scale]
            segments.append({'id':'branch','nodeA':'3','nodeB':'branch','geometry':{'type':'LineString','coordinates':[nodes['3'],nodes['branch']]},'piso_tatil':True})
        p=core.new_project();p['source']={'sha256':'synthetic','snapshot':{'project_id':'synthetic','nodes':nodes,'segments':segments,'pois':[{'id':'A','name':'Origem','source_node_id':'0'},{'id':'B','name':'Destino','source_node_id':'4'}]}};p['selected_poi_ids']=['A','B']
        p['editorial_profile']=rules or {}
        return core.add_route(p,'A','B',['0','1','2','3'],'Teste')
    def test_close_sequence_across_geometric_division(self):
        r=self.route(.6,True,True);text=' '.join(s['text'] for s in r['sections'])
        self.assertIn('bem próximas, em sequência',text);self.assertIn('Logo ao final da rampa',text)
        self.assertIn('Logo em seguida',text);self.assertNotIn('bifurcação',text)
        self.assertLess(text.index('vire à esquerda'),text.index('vire à direita'))
        self.assertEqual([sid for s in r['sections'] for sid in s['segment_ids']],r['segment_ids'])
        self.assertAlmostEqual(r['editorial']['close_decisions'][0]['distance_m'],.6,places=3)
        self.assertTrue(r['instructions']['0']['confirmable']) # Final da rampa é uma referência cadastrada.
        self.assertFalse(r['instructions']['2']['confirmable']) # Uma divisão geométrica sozinha não cria chegada.
        self.assertTrue(r['instructions']['3']['confirmable'])
    def test_distant_decisions_not_marked_close(self):
        r=self.route(3);self.assertEqual(r['editorial']['close_decisions'],[])
        self.assertNotIn('bem próximas',' '.join(s['text'] for s in r['sections']))
    def test_configurable_threshold_and_phrases(self):
        r=self.route(3,rules={'close_decisions_m':4,'close_warning':'Decisões próximas.','next_connector':'Em seguida,'})
        self.assertEqual(len(r['editorial']['close_decisions']),1)
        text=' '.join(s['text'] for s in r['sections'])
        self.assertIn('Decisões próximas.',text)
        self.assertIn('Em seguida,',text)
        self.assertEqual(self.route(.6,rules={'close_decisions_m':0})['editorial']['close_decisions'],[])
        for value in [None,True,-1,11,float('nan')]:
            with self.assertRaises(ValueError):editorial.profile({'editorial_profile':{'close_decisions_m':value}})
    def test_arrival_remains_confirmable(self):
        r=self.route(.6);self.assertTrue(r['instructions']['3']['confirmable'])
        self.assertIn('Destino',r['sections'][-1]['text']);self.assertFalse(r['ready'])

if __name__=='__main__':unittest.main()
