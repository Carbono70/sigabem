"""Structured pair edits round-trip as TOML, preserving immutable revisions."""
import json
import tomllib
import unittest
import test_workspace as fixture
from novo_empacotador.workspace import set_toml, Conflict
from novo_empacotador.config import ConfigurationError


class PairConfigurationTests(unittest.TestCase):
    setUp = fixture.WorkspaceTests.setUp
    tearDown = fixture.WorkspaceTests.tearDown

    def source(self):
        return self.w.import_configuration(fixture.CONFIG+'\n[selection]\nmode="explicit"\nlocality_ids=["A","B"]\n# all_directed = ambos os sentidos; explicit = só a lista.\npairs="all_directed"\n# IDs de localidades, não de portas.\nexplicit_pairs=[] # manter comentário\n')

    def test_web_revision_encodes_inline_pair_tables_and_preserves_original(self):
        old=self.source();pairs=[{'origin_id':'A','destination_id':'B'}]
        new=self.w.revise_configuration(old['key'],{'selection.pairs':'explicit','selection.explicit_pairs':pairs},'Selecionar um sentido')
        self.assertEqual(tomllib.loads(new['toml'])['selection']['explicit_pairs'],pairs)
        self.assertIn('# manter comentário',new['toml']);self.assertIn('# IDs de localidades',new['toml'])
        self.assertIn('# selection.pairs: texto enumerado. Valores válidos:',new['toml'])
        self.assertIn('# selection.explicit_pairs: lista de até 2000 registros',new['toml'])
        self.assertEqual(self.w.read('configurations',old['key']),old)
        self.assertEqual(new['revision'],2)

    def test_quoted_ids_and_table_keys_round_trip_as_data(self):
        values=[{'origin_id':'A"\\\n', 'destination_id':'Destino ç'}]
        rendered=set_toml('[selection]\n','selection','explicit_pairs',values)
        self.assertEqual(tomllib.loads(rendered)['selection']['explicit_pairs'],values)

    def test_multiline_pair_assignment_retains_explanatory_comments(self):
        text='[selection]\nexplicit_pairs = [\n# Sentido importante\n{origin_id="A", destination_id="B"},\n] # Comentário final\n'
        result=set_toml(text,'selection','explicit_pairs',[{'origin_id':'B','destination_id':'A'}])
        self.assertIn('# Sentido importante',result);self.assertIn('# Comentário final',result)
        self.assertEqual(tomllib.loads(result)['selection']['explicit_pairs'][0]['origin_id'],'B')

    def test_switching_to_all_directed_preserves_inactive_explicit_pairs(self):
        old=self.source();pairs=[{'origin_id':'A','destination_id':'B'}]
        active=self.w.revise_configuration(old['key'],{'selection.pairs':'explicit','selection.explicit_pairs':pairs},'Ativar')
        inactive=self.w.revise_configuration(active['key'],{'selection.pairs':'all_directed'},'Usar todos')
        self.assertEqual(inactive['document']['selection']['explicit_pairs'],pairs)

    def test_invalid_pair_edits_do_not_publish_a_revision(self):
        old=self.source()
        for pairs in ([],[{'origin_id':'A','destination_id':'A'}],[{'origin_id':'A','destination_id':'B'}]*2,[{'origin_id':'A'}]):
            with self.assertRaises(ConfigurationError):
                self.w.revise_configuration(old['key'],{'selection.pairs':'explicit','selection.explicit_pairs':pairs},'Inválido')
        self.assertEqual(len(self.w.catalogue()['configurations']),1)

    def test_stale_pair_editor_cannot_overwrite_new_revision(self):
        old=self.source();self.w.revise_configuration(old['key'],{'selection.pairs':'all_directed'},'Nova revisão')
        with self.assertRaises(Conflict):self.w.revise_configuration(old['key'],{'selection.explicit_pairs':[]},'Antiga')

    def test_unsupported_nested_values_are_rejected(self):
        for value in ([{'origin_id':None}],[{'origin_id':float('nan')}],[{2:'value'}]):
            with self.assertRaises(ConfigurationError):set_toml('[selection]\n','selection','explicit_pairs',value)
