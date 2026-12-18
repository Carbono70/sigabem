import copy
import json
from pathlib import Path
import sys
import tempfile
import threading
import time
import tomllib
import unittest
import urllib.request

sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from novo_empacotador.config import configure, digest, ConfigurationError
from novo_empacotador.model import graph_from_snapshot, Request
from novo_empacotador.pipeline import build_candidate
from novo_empacotador.scripting import Composer, TEMPLATES, select_native_texts, text_hash, prepare_editorial_draft, native_reference_candidates
from novo_empacotador.workspace import Workspace, set_toml
from novo_empacotador.server import make_server
from test_sectioning import chain, config_text


def editorial_config():
    doc=tomllib.loads(config_text())
    doc['navigation_texts']={'allow_general':True,'variant_policy':'prefer_profile_specific','missing_text_policy':'require_review'}
    expressions={k:[' / '.join('{'+v+'}' for v in sorted(values))+'.'] for k,values in TEMPLATES.items()}
    conditions=['vehicle','non_tactile','stairs','single_step_unmarked','single_step_marked','single_step_unknown_warning','ramp_entry_unmarked','ramp_exit_unmarked','tactile_resume','tactile_defect']
    doc['editorial']={'close_decisions_m':1.,'merge_forward':True,'farewell':['Até breve.'],
                     'confirmation_reminder':{'frequency':'every_checkpoint','variants':['Confirme sua chegada pelo botão.']},
                     'variation':{'mode':'seeded','seed':42,'avoid_consecutive_repetition':True},
                     'templates':expressions,
                     'rules':[{'id':c,'condition':c,'enabled':True,'targets':['sections','instructions'],
                               'placement':'before_actions','priority':100-i,
                               'variants':['Aviso sintético: '+c+'.','Outra forma sintética: '+c+'.']} for i,c in enumerate(conditions)]}
    return doc


def native_source(changes=None):
    source=chain(changes=changes)
    for s in source['segments']:
        s['geometry']={'type':'LineString','coordinates':[source['nodes'][s['nodeA']],source['nodes'][s['nodeB']]]}
    records=[{'id':s['id'],'kind':'feature','rev':1,'data':copy.deepcopy(s)} for s in source['segments']]
    for key in ('o','d'):
        records.append({'id':key,'kind':'feature','rev':1,'data':{'geometry':{'type':'Point','coordinates':[0,0]}}})
        records.append({'id':'loc-'+key,'kind':'source','rev':1,'data':{'type':'locality_record','locality_type':'place','name':'Local '+key}})
    source['editor_records']=records
    source['pois'][0]['locality_id']='loc-o';source['pois'][1]['locality_id']='loc-d'
    return source


def add_text(source,identifier='text-arrival',target='loc-d',purpose='arrival_guidance',profile='visual',**changes):
    record={'id':identifier,'revision':2,'target_id':target,'target_type':'access' if target in ('o','d') else 'locality',
            'target_revision':1,'purpose':purpose,'support_profile':profile,'language':'pt-BR',
            'text':'Orientação territorial sintética.','orientation_basis':'Aproximação ao acesso explicitamente indicado.',
            'review_status':'draft','fact_check_status':'unverified','conditions':[], 'source_refs':[],
            'evidence_refs':[],'review_notes':[],**changes}
    record['text_hash']=text_hash(record['text'])
    entity={'id':identifier,'rev':3,'kind':'source','data':{'type':'navigation_text','contract_version':'navigation-texts-v1','record':record}}
    source['editor_records'].append(entity)
    return record


def make_candidate(source,doc=None,reverse=False):
    config=configure(doc or editorial_config());graph=graph_from_snapshot(source,config)
    req=Request('d','o','n8','n0','loc-d','loc-o') if reverse else Request('o','d','n0','n8','loc-o','loc-d')
    return build_candidate(graph,config,[req])


def add_reference(source,offset=4,scope='physical_guidance'):
    entities={e['id']:e for e in source['editor_records']}
    def anchor(key,fraction):
        e=entities[key]
        return {'segment_id':key,'segment_revision':1,'direction':'forward','fraction':fraction,
                'geometry_sha256':digest(e['data'].get('geometry')),
                'segment_sha256':digest({k:e[k] for k in ('id','rev','data')})}
    data={'type':'orientation_transition','contract_version':'sigabem.orientation-transition/1','schema_version':1,
          'from_mode':'tactile_follow' if entities['e'+str(offset-1)]['data']['piso_tatil'] else 'metric_guidance',
          'to_mode':'tactile_follow' if entities['e'+str(offset)]['data']['piso_tatil'] else 'metric_guidance',
          'anchors':{'from':anchor('e'+str(offset-1),1),'to':anchor('e'+str(offset),0)},
          'reference_description':'A referência territorial sintética','review_status':'approved','approval_scope':scope,
          'reference_kind':'physical_landmark',
          'physical_passage_confirmed':True,'connection_review_status':'confirmed','evidence':['Synthetic field statement'],
          'surface':'Superfície sintética','pending_notes':[],
          'distance':{'value_m':1.,'uncertainty_m':.1,'source':'field','review_status':'reviewed'},
          'reviewed_by':'Synthetic reviewer','reviewed_at':'2026-11-19'}
    source['editor_records'].append({'id':'transition','rev':1,'kind':'source','data':data})
    return data


class NativeTextTests(unittest.TestCase):
    def select(self,source,settings=None):
        return select_native_texts(source,{'origin_id':'o','destination_id':'d','origin_locality_id':'loc-o','destination_locality_id':'loc-d'},settings or editorial_config()['navigation_texts'])
    def test_profile_specific_precedes_general_and_prose_unchanged(self):
        s=native_source();add_text(s,'general',profile='general');r=add_text(s,'visual',text='Texto exato, com acentuação: chegada à unidade.')
        out=self.select(s);chosen=[e for e in out['inventory'] if e['selected']]
        self.assertEqual([e['entity_id'] for e in chosen],['visual']);self.assertEqual(chosen[0]['record'],r)
        self.assertEqual((chosen[0]['entity_revision'],chosen[0]['text_revision']),(3,2))
    def test_wrong_access_other_profile_and_unclassified_are_ineligible(self):
        s=native_source();add_text(s,'wrong-door',applicable_access_id='o');add_text(s,'motor',profile='mobility');add_text(s,'unclassified',profile=None)
        self.assertFalse(any(e['selected'] for e in self.select(s)['inventory']))
    def test_general_fallback_can_be_disabled(self):
        s=native_source();add_text(s,profile='general')
        self.assertTrue(any(e['selected'] for e in self.select(s)['inventory']))
        cfg=editorial_config()['navigation_texts'];cfg['allow_general']=False
        self.assertFalse(any(e['selected'] for e in self.select(s,cfg)['inventory']))
    def test_ambiguous_specific_texts_need_explicit_resolution(self):
        s=native_source();add_text(s,'one');add_text(s,'two')
        slot=next(x for x in self.select(s)['slots'] if x['scope']=='locality' and x['purpose']=='arrival_guidance')
        self.assertEqual(slot['status'],'requires_explicit_resolution');self.assertEqual(set(slot['candidate_text_ids']),{'one','two'})
    def test_explicit_policy_keeps_general_and_specific_candidates(self):
        s=native_source();add_text(s,'one');add_text(s,'general',profile='general');cfg=editorial_config()['navigation_texts'];cfg['variant_policy']='explicit_resolution'
        slot=next(x for x in self.select(s,cfg)['slots'] if x['scope']=='locality' and x['purpose']=='arrival_guidance')
        self.assertEqual(slot['status'],'requires_explicit_resolution')
    def test_dependencies_hash_and_orientation_are_revalidated(self):
        for changes in ({'target_revision':2},{'orientation_basis':'not_specified'},{'fact_check_status':'conflicting'},
                        {'conditions':[{'entity_id':'e0','entity_revision':1,'field':'piso_tatil','expected':1}]},
                        {'source_refs':[{'map_revision':999}]}):
            with self.subTest(changes=changes):
                s=native_source();add_text(s,**changes);self.assertFalse(any(e['selected'] for e in self.select(s)['inventory']))
        s=native_source();r=add_text(s);r['text']='Unhashed change';self.assertFalse(any(e['selected'] for e in self.select(s)['inventory']))
    def test_locality_and_access_texts_do_not_override_each_other(self):
        s=native_source();add_text(s,'place');add_text(s,'door',target='d');add_text(s,'depart',target='loc-o',purpose='exit_guidance')
        self.assertEqual({e['entity_id'] for e in self.select(s)['inventory'] if e['selected']},{'place','door','depart'})


class ComposerTests(unittest.TestCase):
    def test_seeded_variants_reproducible_independent_of_other_routes(self):
        e=editorial_config()['editorial'];a=Composer(e,'route-a');first=[a.choose('same',['A','B']) for _ in range(8)]
        Composer(e,'other').choose('same',['A','B']);b=Composer(e,'route-a')
        self.assertEqual(first,[b.choose('same',['A','B']) for _ in range(8)])
        self.assertTrue(all(x['variant_index']!=y['variant_index'] for x,y in zip(first,first[1:])))
    def test_fixed_variants_always_first(self):
        e=editorial_config()['editorial'];e['variation']['mode']='fixed';c=Composer(e,'r')
        self.assertEqual([c.choose('x',['A','B'])['text'] for _ in range(3)],['A']*3)
    def test_expression_preserves_spatial_context_and_threshold(self):
        e=editorial_config()['editorial'];e['templates']['close_at_end']=['Logo ao final {reference_of}, {action}.'];c=Composer(e,'r')
        variables={'reference_of':'da rampa','action':'vire à esquerda'}
        ctx={'relation':'end','crosses_mandatory_checkpoint':False,'separation_m':.5}
        self.assertEqual(c.expression('close_at_end',variables,context=ctx)['text'],'Logo ao final da rampa, vire à esquerda.')
        for changes in ({'separation_m':1.},{'relation':'after'},{'crosses_mandatory_checkpoint':True}):
            with self.assertRaises(ConfigurationError):c.expression('close_at_end',variables,context={**ctx,**changes})
    def test_invalid_catalogue_variables_rejected_at_configure(self):
        doc=editorial_config();doc['editorial']['templates']['at_reference']=['{unknown}.']
        with self.assertRaises(ConfigurationError):configure(doc)
    def test_multiline_toml_variant_edit_preserves_comments_and_next_setting(self):
        text='[editorial.templates]\n# Original explanation\ncontinue_until = [\n "Siga # sem perder o texto.", # First variant\n # Explanation inside list\n "Prossiga.",\n]\nother = true\n'
        out=set_toml(text,'editorial.templates','continue_until',['Siga {reference_until}.'])
        parsed=tomllib.loads(out);self.assertEqual(parsed['editorial']['templates']['continue_until'],['Siga {reference_until}.'])
        self.assertTrue(parsed['editorial']['templates']['other']);self.assertIn('# First variant',out);self.assertIn('# Explanation inside list',out)


class EditorialDraftTests(unittest.TestCase):
    def test_explicitly_disabled_warning_is_not_silently_reenabled(self):
        source=native_source({3:{'vehicle_crossing':True}});doc=editorial_config()
        next(r for r in doc['editorial']['rules'] if r['condition']=='vehicle')['enabled']=False
        out=prepare_editorial_draft(make_candidate(source,doc),source)
        self.assertTrue(any(e['condition']=='vehicle' for e in out['routes'][0]['condition_events']))
        self.assertFalse(any(c['event']['condition']=='vehicle' for s in out['routes'][0]['sections'] for c in s['clips']))
    def test_only_distributed_routes_no_synthesis_or_approval(self):
        s=native_source({3:{'vehicle_crossing':True,'vehicle_crossing_type':'street','piso_tatil':False}});add_text(s)
        c=make_candidate(s);before=copy.deepcopy(c);out=prepare_editorial_draft(c,s)
        self.assertEqual(c,before);self.assertEqual(out,prepare_editorial_draft(c,s))
        self.assertEqual({r['route_id'] for r in out['routes']},{r['route_id'] for r in c['preparation_plan']})
        self.assertFalse(out['audio_synthesized']);self.assertEqual(out['approval']['field'],'not_evaluated')
        middle=out['routes'][0]['sections'][1];self.assertEqual([x['event']['condition'] for x in middle['clips']],['vehicle','non_tactile'])
        self.assertEqual(middle['action_plan_status'],'missing');self.assertEqual(middle['script_status'],'incomplete')
    def test_ramp_alert_side_respects_reverse_traversal(self):
        s=native_source({3:{'rampa':True,'warning_tactile_paving_a':False,'warning_tactile_paving_b':True}})
        def conditions(reverse):
            out=prepare_editorial_draft(make_candidate(s,reverse=reverse),s)
            return [x['event']['condition'] for section in out['routes'][0]['sections'] for x in section['clips']]
        self.assertIn('ramp_entry_unmarked',conditions(False));self.assertNotIn('ramp_exit_unmarked',conditions(False))
        self.assertIn('ramp_exit_unmarked',conditions(True));self.assertNotIn('ramp_entry_unmarked',conditions(True))
    def test_technical_splits_do_not_repeat_crossing_warning(self):
        s=native_source({i:{'vehicle_crossing':True,'vehicle_crossing_type':'street','vehicle_crossing_id':'one'} for i in (2,3)})
        out=prepare_editorial_draft(make_candidate(s),s)
        self.assertEqual(sum(x['event']['condition']=='vehicle' for section in out['routes'][0]['sections'] for x in section['clips']),1)
    def test_reference_candidates_check_versions_and_do_not_approve_checkpoint(self):
        s=native_source();data=add_reference(s);out=prepare_editorial_draft(make_candidate(s),s)
        ref=out['routes'][0]['sections'][0]['reference_candidates'][0]
        self.assertEqual(ref['issues'],[]);self.assertFalse(ref['checkpoint_approved'])
        data['anchors']['from']['segment_revision']=999;out=prepare_editorial_draft(make_candidate(s),s)
        self.assertIn('reference_segment_revision_stale',out['routes'][0]['sections'][0]['reference_candidates'][0]['issues'])
    def test_topological_approval_does_not_release_physical_reference(self):
        s=native_source();add_reference(s,scope='topology_and_route_logic');out=prepare_editorial_draft(make_candidate(s),s)
        self.assertIn('physical_reference_review_pending',out['routes'][0]['sections'][0]['reference_candidates'][0]['issues'])

    def test_tactile_resume_requires_current_physical_reference(self):
        source=native_source({3:{'piso_tatil':False}})
        def resumes():
            out=prepare_editorial_draft(make_candidate(source),source)
            return [c for section in out['routes'][0]['sections'] for c in section['clips'] if c['event']['condition']=='tactile_resume']
        self.assertEqual(resumes(),[])
        reference=add_reference(source,offset=4)
        self.assertEqual(len(resumes()),1)
        reference['pending_notes']=['Synthetic unresolved observation']
        self.assertEqual(resumes(),[])


class EditorialWorkspaceTests(unittest.TestCase):
    def test_http_persistence_and_frozen_config_are_preserved(self):
        with tempfile.TemporaryDirectory() as tmp:
            w=Workspace(tmp);s=native_source();add_text(s);m=w.import_map(s);doc=editorial_config()
            # Serialize synthetic TOML using the same editor path as the UI.
            text=config_text()
            for section,values in (('navigation_texts',doc['navigation_texts']),('editorial',{k:doc['editorial'][k] for k in ('close_decisions_m','merge_forward','farewell')}),('editorial.confirmation_reminder',doc['editorial']['confirmation_reminder']),('editorial.variation',doc['editorial']['variation']),('editorial.templates',doc['editorial']['templates'])):
                for key,value in values.items():text=set_toml(text,section,key,value)
            for rule in doc['editorial']['rules']:
                text+='\n[[editorial.rules]]\n'+''.join(k+' = '+json.dumps(v,ensure_ascii=False)+'\n' for k,v in rule.items())
            cfg=w.import_configuration(text);job=w.start(m['key'],cfg['key'],[{'origin_id':'o','destination_id':'d'}])
            for _ in range(300):
                done=w.job(job['key'])
                if done['status'] not in {'queued','running'}:break
                time.sleep(.01)
            self.assertEqual(done['status'],'completed',done);before=w._path('candidates',done['candidate_key']).read_bytes()
            w.revise_configuration(cfg['key'],{'editorial.variation.seed':123},'Next generation seed')
            server=make_server(w);thread=threading.Thread(target=server.serve_forever);thread.start()
            try:
                url=f'http://127.0.0.1:{server.server_port}';req=urllib.request.Request(url+'/api/prepare-editorial',data=json.dumps({'candidate_key':done['candidate_key']}).encode(),headers={'X-SigaBem-Local':'1','Content-Type':'application/json'})
                record=json.load(urllib.request.urlopen(req));self.assertEqual(record,w.prepare_editorial(done['candidate_key']))
                self.assertEqual(record,json.load(urllib.request.urlopen(url+'/api/editorials/'+record['key'])))
                self.assertEqual(before,w._path('candidates',done['candidate_key']).read_bytes())
                self.assertEqual(record['editorial']['catalogue_sha256'],digest(doc['editorial']))
            finally:server.shutdown();server.server_close();thread.join()

if __name__=='__main__':unittest.main()
