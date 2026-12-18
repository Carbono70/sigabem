"""Synthetic lossless adaptation, immutable provenance and export gates."""
import copy
import json
import threading
import urllib.request
import unittest
import test_cuts as fixture
from test_scripting import editorial_config, make_candidate, add_text
from test_actions import source_shape
from novo_empacotador.actions import prepare_action_plan
from novo_empacotador.narrative import compose_narrative
from novo_empacotador.adaptation import adapt
from novo_empacotador.config import ConfigurationError, digest
from novo_empacotador.server import make_server


def adapted(source=None):
    source = source or source_shape()
    candidate = make_candidate(source, editorial_config())
    plan = prepare_action_plan(candidate, source)
    story = compose_narrative(candidate, plan)
    return source, candidate, plan, story, adapt(candidate, plan, story, source)


class AdaptationTests(unittest.TestCase):
    setUp = fixture.CutTests.setUp
    tearDown = fixture.CutTests.tearDown

    def record(self):
        plan = self.w.prepare_actions(self.key)
        story = self.w.prepare_narrative(plan['key'])
        return story, self.w.prepare_adaptation(story['key'])

    def test_every_source_event_is_preserved_once_with_exact_text_and_order(self):
        source, candidate, plan, story, result = adapted()
        expected = [(r['route_id'], e['id']) for r in story['routes'] for e in r['events']]
        mapped = [(r['route_id'], r['source_event_id']) for r in result['event_lineage']]
        self.assertCountEqual(mapped, expected); self.assertEqual(len(mapped),len(set(mapped)))
        self.assertEqual(result['source_events'],story['routes'])
        for route in result['manifest_fields']['routes']:
            instructions = {i['id']:i for i in result['manifest_fields']['instructions']}
            events = next(r['events'] for r in story['routes'] if r['route_id']==route['id'])
            movement = [e for e in events if e['section_id']]
            self.assertEqual([instructions[i]['text'] for i in route['instruction_ids']],[e['text'] for e in movement])

    def test_none_remains_none_and_blocks_export_instead_of_inventing_guidance(self):
        *_, result = adapted()
        self.assertTrue(any(i['text'] is None for i in result['manifest_fields']['instructions']))
        self.assertIn('event_text_unresolved',[b['code'] for b in result['blockers']])
        self.assertTrue(result['export_blocked']);self.assertFalse(result['operational'])

    def test_sections_are_an_exact_partition_with_one_confirmation_each(self):
        *_, result = adapted();fields=result['manifest_fields'];instructions={i['id']:i for i in fields['instructions']}
        for route in fields['routes']:
            sections=[next(s for s in fields['sections'] if s['id']==sid) for sid in route['section_ids']]
            self.assertEqual([i for s in sections for i in s['instruction_ids']],route['instruction_ids'])
            for section in sections:
                self.assertEqual(sum(instructions[i]['confirmable'] for i in section['instruction_ids']),1)
                self.assertTrue(all(instructions[i]['section_id']==section['id'] for i in section['instruction_ids']))

    def test_pois_segments_and_physical_length_are_not_replaced_by_costs(self):
        source,candidate,*_,result=adapted();fields=result['manifest_fields']
        self.assertEqual(fields['pois'],source['pois']);self.assertEqual(fields['segments'],source['segments'])
        routes={r['id']:r for p in candidate['package']['pairs'] for r in p['routes']}
        for route in fields['routes']:
            self.assertEqual(route['distance_m'],routes[route['id']]['distance_m'])
            self.assertEqual(route['segment_ids'],routes[route['id']]['segment_ids'])
            self.assertEqual(route['source_features'],routes[route['id']]['features'])
            self.assertFalse(route['eligible']);self.assertEqual(route['status'],'draft')

    def test_native_text_is_kept_verbatim_in_the_correct_proposed_phase(self):
        source=source_shape();text=add_text(source,'arrival');text['text']='Texto de chegada sintético.\nSegunda linha.'
        from novo_empacotador.scripting import text_hash
        text['text_hash']=text_hash(text['text'])
        *_,result=adapted(source)
        entry=next(t for t in result['manifest_fields']['navigation_texts']['entries'] if t['purpose']=='arrival_guidance')
        self.assertEqual(entry['text'],text['text']);self.assertEqual(entry['review_status'],'draft')
        self.assertEqual(result['manifest_fields']['navigation_texts']['bindings'],[])
        self.assertTrue(any(b['text_id']==entry['id'] and b['status']=='proposed_not_active' for b in result['proposed_navigation_bindings']))

    def test_different_map_or_altered_narrative_cannot_be_adapted(self):
        source,candidate,plan,story,_=adapted();changed=copy.deepcopy(source);changed['revision']+=1
        with self.assertRaises(ConfigurationError):adapt(candidate,plan,story,changed)
        story['routes'][0]['events'][-1]['text']='Adulteração'
        with self.assertRaises(ConfigurationError):adapt(candidate,plan,story,source)

    def test_identical_native_texts_in_different_scopes_are_not_deduplicated(self):
        source=source_shape()
        add_text(source,'arrival-locality',target='loc-d',text='Mesma frase sintética.')
        add_text(source,'arrival-access',target='d',text='Mesma frase sintética.')
        *_,result=adapted(source)
        entry=next(t for t in result['manifest_fields']['navigation_texts']['entries'] if t['purpose']=='arrival_guidance')
        self.assertEqual(entry['text'],'Mesma frase sintética.\n\nMesma frase sintética.')
        self.assertEqual(len(entry['source_refs']),2)
        events={e['id']:e for r in result['source_events'] for e in r['events']}
        self.assertEqual([events[eid]['evidence']['scope'] for eid in entry['source_event_ids']],['locality','access'])

    def test_entry_is_a_separate_phase_after_arrival(self):
        source=source_shape();add_text(source,'arrival',text='Chegada sintética.');add_text(source,'entry',purpose='entry_guidance',text='Entrada sintética.')
        *_,result=adapted(source)
        entries=result['manifest_fields']['navigation_texts']['entries']
        self.assertEqual([e['purpose'] for e in entries if e['purpose'] in ('arrival_guidance','destination_entry')],['arrival_guidance','destination_entry'])
        self.assertEqual(next(e['text'] for e in entries if e['purpose']=='destination_entry'),'Entrada sintética.')

    def test_shared_native_section_ids_get_route_scoped_destination_ids(self):
        source=source_shape();edge=copy.deepcopy(source['segments'][0]);edge.update(id='shortcut',nodeA='n4',nodeB='n8',length_m=5.,piso_tatil=False)
        edge['geometry']={'type':'LineString','coordinates':[source['nodes']['n4'],source['nodes']['n8']]}
        source['segments'].append(edge);source['editor_records'].append({'id':'shortcut','kind':'feature','rev':1,'data':copy.deepcopy(edge)})
        _,_,plan,_,result=adapted(source)
        self.assertGreaterEqual(len(plan['routes']),2)
        native=[s['section_id'] for r in plan['routes'] for s in r['sections']]
        self.assertLess(len(set(native)),len(native))
        projected=result['manifest_fields']['sections']
        self.assertEqual(len({s['id'] for s in projected}),len(projected))

    def test_adaptation_is_deterministic_without_mutating_inputs(self):
        source,candidate,plan,story,result=adapted();before=copy.deepcopy((source,candidate,plan,story))
        self.assertEqual(adapt(candidate,plan,story,source),result)
        self.assertEqual((source,candidate,plan,story),before)

    def test_generic_requirements_never_disappear_when_texts_are_present(self):
        *_,result=adapted();codes={b['code'] for b in result['blockers']}
        self.assertTrue({'editorial_and_field_approval_required','real_media_and_recordings_required','package_identity_and_manifest_required','operational_import_and_execution_tests_required'}<=codes)
        self.assertFalse(result['approval_granted']);self.assertFalse(result['audio_synthesized']);self.assertFalse(result['publication_performed'])

    def test_saved_record_reproduces_exact_sources_and_is_immutable(self):
        story,record=self.record();self.assertEqual(record,self.w.prepare_adaptation(story['key']))
        self.assertEqual(record,self.w.adaptation(record['key']))
        self.assertEqual(record['adaptation']['narrative_sha256'],story['sha256'])

    def test_rehashed_tampered_projection_is_rejected(self):
        _,record=self.record();record['adaptation']['export_blocked']=False;record['sha256']=digest(record['adaptation'])
        self.w._path('adaptations',record['key']).write_text(json.dumps(record),encoding='utf-8')
        with self.assertRaises(ConfigurationError):self.w.adaptation(record['key'])

    def test_manual_revision_creates_another_adaptation_without_rewriting_old(self):
        story,old=self.record();base=self.w.action_plan(story['base_plan_key']);route=base['action_plan']['routes'][0];section=route['sections'][0];action=section['actions'][0]
        review=self.w.revise_actions(base['key'],0,[{'kind':'action_text','route_id':route['route_id'],'section_id':section['section_id'],'action_id':action['id'],'text':'Comando sintético revisado.','presentation':'at_action'}],'Revisor sintético','Conferir adaptação')
        revised=self.w.prepare_narrative(base['key'],review['key']);new=self.w.prepare_adaptation(revised['key'])
        self.assertNotEqual(new['key'],old['key']);self.assertEqual(self.w.adaptation(old['key']),old)
        self.assertIn('Comando sintético revisado.',json.dumps(new,ensure_ascii=False))

    def test_http_uses_saved_narrative_and_returns_the_same_record(self):
        story,_=self.record();server=make_server(self.w);thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        try:
            base=f'http://127.0.0.1:{server.server_port}'
            request=urllib.request.Request(base+'/api/prepare-adaptation',data=json.dumps({'narrative_key':story['key']}).encode(),headers={'Content-Type':'application/json','X-SigaBem-Local':'1'})
            with urllib.request.urlopen(request) as response:record=json.load(response)
            with urllib.request.urlopen(base+'/api/adaptations/'+record['key']) as response:self.assertEqual(json.load(response),record)
        finally:server.shutdown();server.server_close();thread.join()
