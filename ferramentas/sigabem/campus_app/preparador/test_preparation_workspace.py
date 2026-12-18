import copy,json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import core,server,project_model as pm,preparation_workspace as library,preparation_rules as rules
from test_project_workflow import project,through_scripts,audio,MODEL

class WorkspaceLibraryTests(unittest.TestCase):
    def test_new_audio_defaults_and_saved_profile_preserve_explicit_choice(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);server.Workspace(root);lib=library.Library(root)
            fresh=lib.fresh('gragoata-uff')
            self.assertEqual((fresh['distribution_audio_quality'],fresh['audio_reuse']),('A3','sentences-v1'))
            fresh.update(distribution_audio_quality='A2',audio_reuse='whole-text')
            saved=lib.profile(fresh,'Explicit audio choice')
            restored=lib.fresh('gragoata-uff',profile_id=saved['id'])
            self.assertEqual((restored['distribution_audio_quality'],restored['audio_reuse']),('A2','whole-text'))
            self.assertEqual(restored['audio'],{})
    def test_registry_groups_active_and_legacy_without_rewriting_originals(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);w=server.Workspace(root);p=project();w.write(p);old=copy.deepcopy(p);old.pop('preparation');old['id']=core.uid();core.save_json(root/'projects'/(old['id']+'.json'),old)
            before={f.name:f.read_bytes() for f in (root/'projects').glob('*.json')};data=library.Library(root).list()
            self.assertEqual(data['projects'][0]['name'],'Gragoatá - UFF');self.assertEqual(len(data['preparations']),2)
            self.assertTrue(next(x for x in data['preparations'] if x['id']==old['id'])['archived'])
            self.assertEqual(before,{f.name:f.read_bytes() for f in (root/'projects').glob('*.json')})
    def test_checkpoint_is_immutable_deduplicated_and_tampering_is_detected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);server.Workspace(root);lib=library.Library(root);p=project();row=lib.checkpoint(p,'Primeira');self.assertEqual(lib.checkpoint(p)['id'],row['id']);self.assertEqual(len(lib.read()['versions']),1)
            p['description']='Outra';self.assertNotEqual(lib.checkpoint(p)['id'],row['id']);self.assertNotEqual(lib.version(row['id'])['description'],p['description'])
            f=root/'preparation-versions'/(row['id']+'.json');f.write_bytes(b'changed')
            with self.assertRaisesRegex(ValueError,'alterada'):lib.version(row['id'])
    def test_fork_preserves_donor_and_requires_new_release_review(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);server.Workspace(root);p=project();p['visual_workflow']['approvals']['release']={'fingerprint':'old'};before=copy.deepcopy(p)
            clone=library.Library(root).fork(p);self.assertEqual(p,before);self.assertNotEqual(clone['id'],p['id']);self.assertNotIn('release',clone['visual_workflow']['approvals']);self.assertEqual(clone['source'],p['source'])
    def test_profile_reuses_preferences_but_not_map_routes_audio_or_approvals(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);server.Workspace(root);p=project();p['editorial_profile']={'close_decisions_m':2};lib=library.Library(root);row=lib.profile(p,'Recomendado');fresh=lib.fresh('gragoata-uff',profile_id=row['id'])
            self.assertEqual(fresh['editorial_profile']['close_decisions_m'],p['editorial_profile']['close_decisions_m']);self.assertIsNone(fresh['source']);self.assertEqual(fresh['routes'],[]);self.assertEqual(fresh['audio'],{});self.assertEqual(fresh['visual_workflow']['approvals'],{})
    def test_archive_is_reversible_and_preserves_preparation_bytes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);w=server.Workspace(root);p=project();w.write(p);file=root/'projects'/(p['id']+'.json');before=file.read_bytes();lib=library.Library(root);lib.archive(p['id'],True);self.assertTrue(lib.list()['preparations'][0]['archived']);lib.archive(p['id'],False);self.assertEqual(file.read_bytes(),before)
    def test_different_revision_can_reuse_unchanged_dependencies_but_not_changed_segment(self):
        p=project();through_scripts(p);target=copy.deepcopy(p);target['source']['sha256']='b'*64;target['source']['snapshot']['revision']+=1
        self.assertEqual(library.compare(target,p)['routes']['status'],'compatible')
        target['source']['snapshot']['segments'][0]['geometry']['coordinates'][0][0]+=.01
        self.assertEqual(library.compare(target,p)['routes']['status'],'incompatible');self.assertEqual(library.compare(target,p)['rules']['status'],'compatible')
    def test_selection_comparison_reports_missing_ids(self):
        p=project();p['selected_locality_ids']+=['missing'];target=copy.deepcopy(p);target['source']['sha256']='b'*64
        report=library.compare(target,p)['selection'];self.assertEqual(report['status'],'partial');self.assertEqual(report['missing'],['missing'])
    def test_audio_reuse_checks_current_spec_and_actual_recording_hash(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);p=project();through_scripts(p);audio(p,root);target=copy.deepcopy(p);target['audio']={}
            with patch('voice.model_info',return_value=MODEL):result=library.apply_components(target,p,['audio'],root)
            self.assertGreater(len(result['audio']),0);self.assertEqual(target['audio'],{})
            for file in (root/'audio').glob('*.wav'):file.write_bytes(b'changed')
            with patch('voice.model_info',return_value=MODEL):result=library.apply_components(target,p,['audio'],root)
            self.assertEqual(result['audio'],{})
    def test_rule_validation_and_application_do_not_execute_code(self):
        p=project();through_scripts(p);r=p['routes'][0];rule={'id':'test','name':'Aviso','condition':'always','target':'sections','text':'Texto adicional.','enabled':True,'priority':20};p['preparation_rules']=[rule]
        self.assertEqual(rules.append(p,r,'sections','Base.'),'Base. Texto adicional.');self.assertEqual(rules.append(p,r,'overview','Base.'),'Base.')
        rule['condition']='python';self.assertRaises(ValueError,rules.validate,[rule])

if __name__=='__main__':unittest.main()
