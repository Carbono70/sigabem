import copy
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from semantica import build, STARTS, DESTINATION, BUILDING


class SemanticExportTests(unittest.TestCase):
    def test_preserves_evidence_without_inventing_links(self):
        records = [(id, 'feature', 'poi-simbolos', 3,
                    dict(name=id, geometry=dict(type='Point', coordinates=[0, 0]),
                         navigation_node_id='node', navigation_link=dict(physical_verification='unknown')))
                   for id in STARTS + [DESTINATION]]
        records += [('node', 'node', None, 1, dict(coordinate=[0, 0])),
                    (BUILDING, 'feature', 'edificacoes-contornos', 1, dict(name='Bloco A')),
                    ('local', 'source', None, 1, dict(type='locality_record', name='Bloco A')),
                    ('repr', 'relation', None, 1, dict(type='locality_representation', **{'from': BUILDING, 'to': 'local'}, review_status='confirmed')),
                    ('serves', 'relation', None, 1, dict(type='access_service', **{'from': DESTINATION, 'to': 'local'}, review_status='confirmed', evidence={'source': 'user_confirmation'}))]
        before = copy.deepcopy(records)
        model = build(records, 10)
        self.assertEqual(records, before)
        self.assertEqual(model['source_revision'], 10)
        self.assertEqual(len(model['relations']), 2)
        self.assertEqual(model['entrances'][0]['properties']['navigation_link']['physical_verification'], 'unknown')
        self.assertEqual(model['issues'], [])

    def test_missing_entrance_stays_missing(self):
        model = build([], 1)
        self.assertEqual(model['entrances'], [])
        self.assertEqual(len(model['issues']), 3)
        self.assertEqual(model['relations'], [])


if __name__ == '__main__':
    unittest.main()
