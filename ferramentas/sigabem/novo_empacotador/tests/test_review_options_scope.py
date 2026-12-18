import copy,sys,unittest
from pathlib import Path
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/'novo_empacotador/tests'))
from test_metric_continuity import fixture
from novo_empacotador import reviewing
from novo_empacotador.config import ConfigurationError

class TargetedReviewOptions(unittest.TestCase):
    def test_target_route_options_only_and_foreign_action_still_rejected(self):
        source,candidate,plan=fixture();route=plan['routes'][0];section=route['sections'][0]
        action=next(a for a in section['actions'] if a['kind']=='traverse')
        other=copy.deepcopy(route);other['route_id']='other-route'
        other['sections'][0]['actions'][0]['id']='foreign-action'
        plan['routes'].insert(0,other)
        change={'kind':'action_text','route_id':route['route_id'],'section_id':section['section_id'],
            'action_id':action['id'],'text':'Comando de teste.','presentation':'at_action'}
        before=copy.deepcopy(plan)
        with patch.object(reviewing,'review_options',wraps=reviewing.review_options) as options:
            self.assertEqual(reviewing.normalize_change(plan,change),change)
            self.assertEqual(options.call_args.args[0]['routes'],[route])
            with self.assertRaises(ConfigurationError):reviewing.normalize_change(plan,{**change,'action_id':'foreign-action'})
        self.assertEqual(plan,before)

if __name__=='__main__':unittest.main()
