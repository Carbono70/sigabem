import copy
import itertools
import json
import math
from pathlib import Path
import random
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from novo_empacotador.config import configure, migrate, load_config, ConfigurationError, canonical
from novo_empacotador.model import Edge, Graph, Request, graph_from_snapshot
from novo_empacotador.features import characterize
from novo_empacotador.scoring import Scorer, PairRules, metre, score_key
from novo_empacotador.search import PathSearch, Budget, objective_graph, recommendation_tiers
from novo_empacotador.selection import select_routes
from novo_empacotador.pipeline import build_candidate, prepare_selected
from novo_empacotador.preferences import choose_distributed_routes
from novo_empacotador.contract import validate_candidate

PEN = dict(decision_junction_m=10., long_gap_m=80., short_gap_m=50., stairway_m=35.,
           unmarked_obstacle_or_step_m=25., unknown_warning_obstacle_or_step_m=15.,
           marked_obstacle_or_step_m=15., unmarked_ramp_m=5., tactile_defect_m=5.)


def document():
    return {"schema_version": 2, "id": "synthetic-config", "project_id": "synthetic-project",
            "revision": 1, "support_profile": "visual", "calculation": {"direction_policy": "explicit_edges"},
            "alternative_search": {"max_seconds_per_pair": 30},
            "recommendation": {"penalties": copy.deepcopy(PEN)}}


def known(**attrs):
    return dict(piso_tatil=True, escada=False, rampa=False, vehicle_crossing=False,
                vehicle_shared_circulation=False, **{}) | attrs


def edge(eid, a="o", b="d", length=10, **attrs):
    return Edge(eid, a, b, length, known(**attrs))


def request(**changes):
    return Request(**(dict(origin_id="entry-o", destination_id="entry-d", origin_node="o", destination_node="d") | changes))


def scorer(graph, config=None, req=None):
    config, req = config or configure(document()), req or request()
    return Scorer(graph, config, req, PairRules(graph, config, req))


class ConfigurationTests(unittest.TestCase):
    def test_lossless_migration_and_values_unchanged(self):
        old = {"schema_version": 1, "id": "old", "project_id": "p", "revision": 7,
               "support_profile": "visual", "routes": {"alternatives_per_pair": 2,
               "allow_metric_guidance": False, "prefer_continuous_tactile": False,
               "long_gap_threshold_m": 5., "tie_breaker": "fewer_decisions", "penalties": copy.deepcopy(PEN)},
               "audio": {"voice": "custom", "dictionary": [{"from": "x", "to": "y"}]},
               "custom_metadata": {"keep": [1, 2]}}
        before = copy.deepcopy(old)
        config = configure(old)
        self.assertEqual(old, before)
        self.assertEqual(config.document["migration"]["legacy_document"], old)
        self.assertEqual(config.recommendation["penalties"], PEN)
        self.assertEqual(config.recommendation["tie_breaker"], "fewer_decisions")
        self.assertFalse(config.recommendation["prefer_continuous_tactile"])
        self.assertEqual(config.document["audio"], old["audio"])
        self.assertEqual(config.document["custom_metadata"], old["custom_metadata"])
        self.assertEqual(config.distribution["max_routes_per_pair"], 2)
        self.assertFalse(config.document["preparation"]["allow_metric_guidance"])

    def test_old_limit_above_four_requires_review_not_silent_truncation(self):
        old = document();old["schema_version"] = 1;old["routes"] = {"alternatives_per_pair": 9, "penalties": PEN}
        migrated = migrate(old)
        self.assertEqual(migrated["distribution"]["max_routes_per_pair"], 9)
        self.assertEqual(migrated["migration"]["legacy_document"], old)
        with self.assertRaises(ConfigurationError):configure(migrated)

    def test_unknown_penalty_objective_action_and_profile_rejected(self):
        for mutate in [lambda d:d["recommendation"]["penalties"].update(invented=8),
                       lambda d:d.update(support_profile="mobility"),
                       lambda d:d.update(alternative_search={"objectives":["recommended", "magic"]}),
                       lambda d:d.update(specific_rules=[{"id":"x","action":"execute_python"}])]:
            doc = document();mutate(doc)
            with self.assertRaises(ConfigurationError):configure(doc)

    def test_recommendation_required_and_limits_validated(self):
        for section, key, value in [("distribution","max_routes_per_pair",5),
                                    ("alternative_search","max_seconds_per_pair",0),
                                    ("alternative_search","max_candidates_per_pair",True),
                                    ("alternative_search","objectives",["no_ramps"])]:
            doc = document();doc.setdefault(section,{})[key]=value
            with self.assertRaises(ConfigurationError):configure(doc)

    def test_adjustment_version_and_hash_are_effective(self):
        doc=document();doc["adjustments"]={"file":"a.toml","revision":2}
        with self.assertRaises(ConfigurationError):configure(doc)
        with self.assertRaises(ConfigurationError):configure(doc,{"revision":1,"entries":[]})
        a=configure(doc,{"revision":2,"entries":[]})
        b=configure(doc,{"revision":2,"entries":[],"note":"different content"})
        self.assertNotEqual(a.sha256,b.sha256)


class ScoreTests(unittest.TestCase):
    def test_fixed_gap_threshold_and_split_invariance(self):
        for length, expected in [(5,55),(5.01,85.01),(10,90)]:
            g=Graph(["o","d"],[edge("e",length=length,piso_tatil=False)])
            self.assertAlmostEqual(scorer(g).evaluate(["e"])["score"]["equivalent_m"],expected)
        g=Graph(["o","m","d"],[edge("a","o","m",4,piso_tatil=False),edge("b","m","d",6,piso_tatil=False)])
        self.assertEqual(scorer(g).evaluate(["a","b"])["score"]["equivalent_m"],90)

    def test_ramp_gap_without_ramp_aggravation_and_warning_once(self):
        for attrs,expected in [({"rampa":True},10),({"rampa":True,"piso_tatil":False},90),
             ({"rampa":True,"piso_tatil":False,"warning_tactile_paving_a":False,"warning_tactile_paving_b":False},95)]:
            g=Graph(["o","d"],[edge("e",**attrs)])
            self.assertEqual(scorer(g).evaluate(["e"])["score"]["equivalent_m"],expected)

    def test_stair_adds_to_gap_single_step_keeps_own_cost(self):
        for count,length,expected in [(10,10,125),(1,2,67),(None,10,125)]:
            g=Graph(["o","d"],[edge("e",length=length,escada=True,step_count=count,piso_tatil=False)])
            r=scorer(g).evaluate(["e"])
            self.assertEqual(r["score"]["equivalent_m"],expected)
            self.assertEqual(r["features"]["stairs_or_steps"]["status"],"present")
        g=Graph(["o","d"],[edge("e",length=2,escada=True,step_count=1,piso_tatil=False,warning_tactile_paving_a=False)])
        self.assertEqual(scorer(g).evaluate(["e"])["score"]["equivalent_m"],77)

    def test_obstacles_defects_and_floor_condition_not_conflated(self):
        g=Graph(["o","d"],[edge("e",floor_condition="poor",obstacles=[{"id":"x","warning_tactile_paving_a":False}])])
        self.assertEqual(scorer(g).evaluate(["e"])["score"]["equivalent_m"],35)
        g=Graph(["o","d"],[edge("e",tactile_defect=True)])
        self.assertEqual(scorer(g).evaluate(["e"])["score"]["equivalent_m"],15)

    def test_signed_adjustments_sum_then_clamp_once(self):
        doc=document();doc["specific_rules"]=[{"id":"a","action":"adjust_segment_cost","segment_id":"e","equivalent_adjustment_m":20,"reason":"Synthetic penalty"},
                                               {"id":"b","action":"adjust_segment_cost","segment_id":"e","equivalent_adjustment_m":-60,"reason":"Synthetic bonus"}]
        g=Graph(["o","d"],[edge("e",length=20)])
        a=scorer(g,configure(doc)).evaluate(["e"])
        doc["specific_rules"].reverse();b=scorer(g,configure(doc)).evaluate(["e"])
        self.assertEqual(a["score"]["equivalent_m"],0)
        self.assertEqual(a["score"],b["score"])
        self.assertEqual(a["score"]["events"]["bonus_clipped_m"],20)

    def test_triple_scope_preserved_and_vehicle_cost_adds(self):
        g=Graph(["o","a","b","d"],[edge("a","o","a",10),edge("gap","a","b",10,piso_tatil=False,vehicle_crossing=True),edge("b","b","d",10)])
        doc=document();doc["recommendation"].update(non_tactile_distance_multiplier=3,non_tactile_distance_scope="between_tactile_paths")
        doc["recommendation"]["penalties"]["vehicle_crossing_m"]=50
        r=scorer(g,configure(doc)).evaluate(["a","gap","b"])
        self.assertEqual(r["score"]["equivalent_m"],180)
        end=Graph(["o","d"],[edge("e",piso_tatil=False)])
        self.assertEqual(scorer(end,configure(doc)).evaluate(["e"])["score"]["equivalent_m"],90)
        doc["recommendation"]["non_tactile_distance_scope"]="all_non_tactile"
        self.assertEqual(scorer(end,configure(doc)).evaluate(["e"])["score"]["equivalent_m"],110)


class GraphAndFeaturesTests(unittest.TestCase):
    def test_unknown_never_becomes_absence(self):
        g=Graph(["o","d"],[Edge("e","o","d",10,{"escada":False,"rampa":False})])
        f=characterize(g,["e"])
        self.assertEqual(f["tactile_discontinuity"]["status"],"not_verifiable")
        self.assertEqual(f["stairs_or_steps"]["status"],"absent")
        self.assertEqual(f["vehicles"]["status"],"not_verifiable")

    def test_crossing_false_cannot_imply_no_shared_vehicles(self):
        g=Graph(["o","d"],[Edge("e","o","d",10,{"vehicle_crossing":False})])
        f=characterize(g,["e"])["vehicles"]
        self.assertEqual(f["crossings"]["status"],"absent")
        self.assertEqual(f["shared_circulation"]["status"],"not_verifiable")
        self.assertEqual(f["status"],"not_verifiable")

    def test_native_connections_only_no_snapping_or_roads(self):
        snap={"project_id":"synthetic","revision":1,"nodes":{"o":[0,0],"d":[.001,0]},"segments":[
            {"id":"bad","rua":False,"nodeA":"o","nodeB":"near-d","length_m":1,"directions":["forward"]},
            {"id":"road","rua":True,"nodeA":"o","nodeB":"d","length_m":1}]}
        g=graph_from_snapshot(snap,configure(document()))
        self.assertFalse(g.edges)
        self.assertTrue(any(i["code"]=="unlinked_native_endpoint" for i in g.issues))
        direct=Graph(["o","d"],[edge("road",rua=True)])
        self.assertFalse(direct.edges)

    def test_direction_requires_explicit_data_or_explicit_project_convention(self):
        s={"project_id":"synthetic","revision":1,"nodes":{"o":[0,0],"d":[1,1]},"segments":[{"id":"e","rua":False,"nodeA":"o","nodeB":"d","length_m":1}]}
        self.assertFalse(graph_from_snapshot(s,configure(document())).edges)
        d=document();d["calculation"]["direction_policy"]="project_bidirectional"
        self.assertEqual(len(graph_from_snapshot(s,configure(d)).edges),1)


class PipelineTests(unittest.TestCase):
    def test_one_path_satisfies_all_objectives_deduplicates_and_returns_less(self):
        candidate=build_candidate(Graph(["o","d"],[edge("e")]),configure(document()),[request()])
        self.assertTrue(validate_candidate(candidate))
        self.assertEqual(len(candidate["package"]["pairs"][0]["routes"]),1)
        inventory=candidate["report"]["pairs"][0]["candidate_inventory"]
        self.assertEqual(len(inventory),1)
        self.assertEqual(set(inventory[0]["found_by_objectives"]),set(configure(document()).search["objectives"]))

    def test_recommended_preserved_and_short_alternative_not_filtered_out(self):
        g=Graph(["o","a","d"],[edge("t1","o","a",30),edge("t2","a","d",30),edge("short",length=5,piso_tatil=False)])
        candidate=build_candidate(g,configure(document()),[request()]);routes=candidate["package"]["pairs"][0]["routes"]
        self.assertEqual(routes[0]["segment_ids"],["t1","t2"])
        self.assertTrue(any(r["segment_ids"]==["short"] for r in routes))
        self.assertTrue(routes[0]["is_recommended"])

    def test_mandatory_ramps_in_both_directions_no_stair_fallback(self):
        g=Graph(["o","a","d"],[edge("r1","o","a",10,rampa=True),edge("r2","a","d",10,rampa=True),edge("stairs",length=1,escada=True)])
        d=document();d["specific_rules"]=[{"id":"library","action":"prefer_path_via_segments","enforcement":"required","segment_ids":["r1","r2"],"segment_order":"listed_toward_endpoint","endpoint_locality_ids":["library"],"excluded_segment_ids":["stairs"],"reason":"Synthetic mandatory ramp access"}]
        req=request(destination_locality_id="library")
        reverse=request(origin_id="entry-d",destination_id="entry-o",origin_node="d",destination_node="o",origin_locality_id="library")
        result=build_candidate(g,configure(d),[req,reverse])
        self.assertTrue(validate_candidate(result))
        self.assertEqual(result["package"]["pairs"][0]["routes"][0]["segment_ids"],["r1","r2"])
        self.assertEqual(result["package"]["pairs"][1]["routes"][0]["segment_ids"],["r2","r1"])
        for report in result["report"]["pairs"]:
            self.assertEqual(next(o for o in report["objectives"] if o["objective"]=="no_ramps")["status"],"constraint_conflict")

    def test_conflicting_rule_never_relaxes_silently(self):
        d=document();d["specific_rules"]=[{"id":"x","action":"prefer_path_via_segments","enforcement":"required","segment_ids":["e"],"excluded_segment_ids":["e"],"reason":"Synthetic conflict"}]
        out=build_candidate(Graph(["o","d"],[edge("e")]),configure(d),[request()])
        self.assertEqual(out["package"]["pairs"][0]["routes"],[])
        self.assertEqual(out["report"]["pairs"][0]["status"],"requires_resolution")

    def test_no_path_means_only_no_calculated_path(self):
        out=build_candidate(Graph(["o","d"],[]),configure(document()),[request()])
        self.assertEqual(out["report"]["pairs"][0]["message_code"],"NO_CALCULATED_ROUTE_SATISFIES")
        self.assertEqual(out["preparation_plan"],[])

    def test_expansion_time_and_candidate_limits_audited(self):
        g=Graph(["o","d"],[edge("e")])
        d=document();d["alternative_search"]["max_expansions_per_pair"]=1
        out=build_candidate(g,configure(d),[request()])
        self.assertIn("expansion_limit",out["report"]["pairs"][0]["limits_reached"])
        class Clock:
            def __init__(self):self.t=0
            def __call__(self):self.t+=1;return self.t
        d=document();d["alternative_search"]["max_seconds_per_pair"]=.01
        out=build_candidate(g,configure(d),[request()],clock=Clock())
        self.assertIn("time_limit",out["report"]["pairs"][0]["limits_reached"])
        d=document();d["alternative_search"]["max_candidates_per_pair"]=1
        out=build_candidate(g,configure(d),[request()])
        self.assertIn("candidate_limit",out["report"]["pairs"][0]["limits_reached"])
        self.assertEqual(out["report"]["pairs"][0]["candidate_count"],1)

    def test_preparation_only_selected_never_invoked_by_search(self):
        g=Graph(["o","d"],[edge("a"),edge("b",length=40,piso_tatil=False),edge("c",length=80,rampa=True)])
        d=document();d["distribution"]={"max_routes_per_pair":1}
        out=build_candidate(g,configure(d),[request()]);called=[]
        self.assertFalse(out["report"]["audio_synthesized"])
        results=prepare_selected(out,lambda r:called.append(r["id"]) or {"route_id":r["id"],"text_only":"fixture"})
        self.assertEqual(called,[r["id"] for r in out["package"]["pairs"][0]["routes"]])
        self.assertEqual(len(results),1)
        self.assertGreater(out["report"]["pairs"][0]["candidate_count"],1)

    def test_context_and_orientation_identity_not_deduplicated(self):
        g=Graph(["o","d"],[edge("e")]);reqs=[request(),request(context="another-context"),request(origin_id="d",destination_id="o",origin_node="d",destination_node="o")]
        out=build_candidate(g,configure(document()),reqs)
        self.assertEqual(len({p["routes"][0]["id"] for p in out["package"]["pairs"]}),3)

    def test_snapshot_and_input_not_mutated_and_no_production_target(self):
        attrs=known();d=document();before=copy.deepcopy(d)
        g=Graph(["o","d"],[Edge("e","o","d",10,attrs)])
        build_candidate(g,configure(d),[request()]);self.assertEqual(d,before);self.assertEqual(attrs,known())
        with self.assertRaises(ConfigurationError):build_candidate(g,configure(d),[request()],target="production")


class SelectionAndPreferencesTests(unittest.TestCase):
    def make_candidates(self):
        specs=[("rec",10,False,True,True,True),("a",20,False,False,False,True),
               ("b",30,True,True,True,False),("c",40,False,False,True,False),
               ("d",50,False,True,False,False),("e",70,False,True,True,True)]
        edges=[];nodes=["o","d"]
        for eid,length,tactile,stairs,ramp,vehicles in specs:
            nodes.append("mid-"+eid)
            edges.extend([edge(eid,"o","mid-"+eid,length/2,piso_tatil=tactile,escada=stairs,vehicle_crossing=vehicles),
                          edge(eid+"-tail","mid-"+eid,"d",length/2,piso_tatil=tactile,rampa=ramp)])
        g=Graph(nodes,edges)
        sc=scorer(g);routes=[sc.evaluate([eid,eid+"-tail"]) for eid,*_ in specs]
        for r in routes:r["is_recommended"]=r["segment_ids"][0]=="rec";r["found_by_objectives"]=["fixture"]
        return routes

    def test_coverage_priority_changes_tie_and_cap_never_above_four(self):
        routes=self.make_candidates();settings=configure(document()).distribution.copy();settings["max_routes_per_pair"]=2
        selected,_=select_routes(routes,routes[0]["id"],settings)
        self.assertEqual(selected[1]["segment_ids"][0],"b")
        settings["coverage_priority"]=["no_ramps","no_stairs_or_steps","lower_vehicle_exposure","tactile_continuity"]
        other,_=select_routes(routes,routes[0]["id"],settings)
        self.assertEqual(other[1]["segment_ids"][0],"a")
        settings["max_routes_per_pair"]=4
        selected,report=select_routes(routes,routes[0]["id"],settings)
        self.assertEqual(len(selected),4)
        self.assertEqual(len(report["combinations"]),15)

    def test_irrelevant_variants_do_not_fill_slots(self):
        g=Graph(["o","d"],[edge("a",length=10),edge("b",length=10.1),edge("c",length=10.2)])
        out=build_candidate(g,configure(document()),[request()])
        self.assertEqual(out["report"]["pairs"][0]["candidate_count"],3)
        self.assertEqual(len(out["package"]["pairs"][0]["routes"]),1)

    def test_replay_is_reproducible(self):
        g=Graph(["o","d"],[edge("a",length=10),edge("b",length=10),edge("c",length=50,piso_tatil=False)])
        cfg=configure(document())
        a=build_candidate(g,cfg,[request()]);b=build_candidate(g,cfg,[request()])
        self.assertEqual(canonical(a),canonical(b))

    def test_must_avoid_unknown_is_incompatible_and_override_is_local(self):
        g=Graph(["o","d"],[Edge("e","o","d",10,{"piso_tatil":True})])
        out=build_candidate(g,configure(document()),[request()]);package=out["package"];pid=package["pairs"][0]["id"]
        persistent={"conditions":{"stairs_or_steps":"must_avoid"}}
        original=copy.deepcopy(persistent)
        choice=choose_distributed_routes(package,pid,persistent)
        self.assertEqual(choice["code"],"NO_DISTRIBUTED_ROUTE_SATISFIES")
        self.assertEqual(choice["incompatibilities"][0]["failures"][0]["reason"],"not_verifiable")
        temporary={"conditions":{"stairs_or_steps":"no_preference"}}
        choice=choose_distributed_routes(package,pid,persistent,temporary)
        self.assertEqual(len(choice["compatible_route_ids"]),1)
        self.assertEqual(persistent,original)

    def test_distance_never_relaxes_must_avoid(self):
        g=Graph(["o","a","d"],[edge("t1","o","a",30),edge("t2","a","d",30),edge("short",length=5,piso_tatil=False)])
        out=build_candidate(g,configure(document()),[request()]);p=out["package"];pid=p["pairs"][0]["id"]
        choice=choose_distributed_routes(p,pid,{"conditions":{"tactile_discontinuity":"must_avoid"},"distance":"shortest_distance"})
        route=next(r for r in p["pairs"][0]["routes"] if r["id"]==choice["recommended_route_id"])
        self.assertEqual(route["segment_ids"],["t1","t2"])


class AdditionalContractTests(unittest.TestCase):
    def test_existing_example_migrates_and_new_example_preserves_every_weight(self):
        root=Path(__file__).resolve().parents[4]
        old=load_config(root/'dados/documentacao/novo-empacotador/Exemplo-configuracao-apoio-visual-v2.toml')
        new=load_config(root/'dados/documentacao/novo-empacotador/Exemplo-configuracao-apoio-visual-v3.toml')
        self.assertEqual(old.recommendation['penalties'],new.recommendation['penalties'])
        self.assertEqual(old.distribution['max_routes_per_pair'],2)
        self.assertEqual(new.distribution['max_routes_per_pair'],4)
        self.assertEqual(old.rules,new.rules)

    def test_all_four_documented_tie_breakers(self):
        g=Graph(['o','mid','d','dead'],[edge('non',length=10,piso_tatil=False),
                edge('ta','o','mid',40),edge('tb','mid','d',40),edge('dead','mid','dead',1)])
        for tie,expected in [('real_length',['non']),('fewer_decisions',['non']),
                             ('lower_penalty',['ta','tb']),('shorter_non_tactile_length',['ta','tb'])]:
            d=document();d['recommendation'].update(prefer_continuous_tactile=False,tie_breaker=tie)
            out=build_candidate(g,configure(d),[request()])
            self.assertEqual(out['package']['pairs'][0]['routes'][0]['segment_ids'],expected,tie)

    def test_same_crossing_split_keeps_one_physical_cost_and_exposure(self):
        d=document();d['recommendation']['penalties']['vehicle_crossing_m']=50
        cfg=configure(d)
        whole=Graph(['o','d'],[edge('e',length=10,piso_tatil=False,vehicle_crossing=True,vehicle_crossing_id='physical-crossing')])
        split=Graph(['o','mid','d'],[edge('a','o','mid',4,piso_tatil=False,vehicle_crossing=True,vehicle_crossing_id='physical-crossing'),
                   edge('b','mid','d',6,piso_tatil=False,vehicle_crossing=True,vehicle_crossing_id='physical-crossing')])
        a=scorer(whole,cfg).evaluate(['e']);b=scorer(split,cfg).evaluate(['a','b'])
        self.assertEqual(a['score']['equivalent_m'],140)
        self.assertEqual(a['score']['equivalent_m'],b['score']['equivalent_m'])
        self.assertEqual(b['features']['vehicles']['crossings']['known_count'],1)

    def test_one_way_edge_never_reversed_to_make_a_path(self):
        g=Graph(['o','d'],[Edge('e','o','d',10,known(),('forward',))])
        reverse=request(origin_node='d',destination_node='o')
        out=build_candidate(g,configure(document()),[reverse])
        self.assertEqual(out['package']['pairs'][0]['routes'],[])

    def test_configuration_hash_and_report_tampering_rejected(self):
        out=build_candidate(Graph(['o','d'],[edge('e')]),configure(document()),[request()])
        altered=copy.deepcopy(out);altered['report']['audio_synthesized']=True
        with self.assertRaises(ConfigurationError):validate_candidate(altered)
        altered=copy.deepcopy(out);altered['package']['configuration']['effective']['configuration']['revision']=2
        with self.assertRaises(ConfigurationError):validate_candidate(altered)
        cfg=configure(document());cfg.document['revision']=2
        with self.assertRaises(ConfigurationError):build_candidate(Graph(['o','d'],[edge('e')]),cfg,[request()])

    def test_approval_cannot_be_fabricated_or_plan_expand_to_discarded_route(self):
        out=build_candidate(Graph(['o','d'],[edge('e')]),configure(document()),[request()])
        altered=copy.deepcopy(out);altered['package']['pairs'][0]['routes'][0]['approval']['field']='approved'
        with self.assertRaises(ConfigurationError):validate_candidate(altered)
        altered=copy.deepcopy(out);altered['preparation_plan'].append({'route_id':'not-selected'})
        with self.assertRaises(ConfigurationError):prepare_selected(altered,lambda r:None)
        altered=copy.deepcopy(out);altered['preparation_plan'].append(copy.deepcopy(altered['preparation_plan'][0]))
        with self.assertRaises(ConfigurationError):prepare_selected(altered,lambda r:None)

    def test_selected_only_synthetic_demo_and_machine_contract(self):
        from novo_empacotador.demo import example_candidate
        out,choices=example_candidate()
        self.assertTrue(validate_candidate(json.loads(json.dumps(out))))
        self.assertEqual(len(out['package']['pairs'][0]['routes']),4)
        self.assertEqual(choices['avoid_everything']['code'],'NO_DISTRIBUTED_ROUTE_SATISFIES')
        schema=json.loads((Path(__file__).resolve().parents[1]/'contract/route-choice-v1.schema.json').read_text())
        self.assertEqual(schema['properties']['format']['const'],out['package']['format'])
        self.assertTrue(set(schema['required'])<=set(out['package']))

    def test_missing_old_weights_unknown_rule_fields_and_origin_modes_rejected(self):
        d=document();del d['recommendation']['penalties']['stairway_m']
        with self.assertRaises(ConfigurationError):configure(d)
        d=document();d['specific_rules']=[{'id':'a','action':'adjust_segment_cost','segment_id':'e','equivalent_adjustment_m':1,'reason':'test','wrong_field':True}]
        with self.assertRaises(ConfigurationError):configure(d)
        d=document();d['origin']={'mode':'localized'}
        with self.assertRaises(ConfigurationError):configure(d)

    def test_mutated_snapshot_or_resolved_rule_cannot_keep_old_hash(self):
        g=Graph(['o','d'],[edge('e')]);g.edges['e'].attributes['piso_tatil']=False
        with self.assertRaises(ConfigurationError):build_candidate(g,configure(document()),[request()])
        g=Graph(['o','d'],[edge('e')]);g.adjacency['o']=[]
        with self.assertRaises(ConfigurationError):build_candidate(g,configure(document()),[request()])
        d=document();d['specific_rules']=[{'id':'a','action':'adjust_segment_cost','segment_id':'e','equivalent_adjustment_m':1,'reason':'Synthetic adjustment'}]
        cfg=configure(d);cfg.rules[0]['equivalent_adjustment_m']=500
        with self.assertRaises(ConfigurationError):build_candidate(Graph(['o','d'],[edge('e')]),cfg,[request()])

    def test_reserved_localized_origin_and_invalid_atomic_map_classification(self):
        with self.assertRaises(ConfigurationError):Graph(['o','d'],[edge('e',escada=True,rampa=True)])
        with self.assertRaises(ConfigurationError):Graph(['o','d'],[edge('e',step_count=True)])
        with self.assertRaises(ConfigurationError):Request('', 'd', 'o', 'd')


def enumerate_paths(g,start,end):
    def walk(node,seen,path):
        if node==end:
            yield path
        else:
            for nxt,eid,_ in g.adjacency.get(node,[]):
                if nxt not in seen:
                    yield from walk(nxt,seen|{nxt},path+[eid])
    yield from walk(start,{start},[])


def independent_cost(graph,path,req,cfg):
    p=cfg.recommendation["penalties"];threshold=cfg.recommendation["long_gap_threshold_m"]
    mult=cfg.recommendation["non_tactile_distance_multiplier"];scope=cfg.recommendation["non_tactile_distance_scope"]
    real=sum(graph.edges[e].length_m for e in path);cost=real;node=req.origin_node;run=[];left=False
    def finish(run,left,right):
        if not run:return 0
        length=sum(graph.edges[e].length_m for e in run)
        fixed=p.get("long_gap_m" if length>threshold else "short_gap_m",0)
        return fixed+(mult-1)*length*(scope=="all_non_tactile" or (left and right))
    for i,eid in enumerate(path):
        e=graph.edges[eid];a=e.attributes
        if i and graph.degree[node]>=3:cost+=p.get("decision_junction_m",0)
        node=e.b if node==e.a else e.a
        if a.get("piso_tatil") is False:
            if not run:left=i>0 and graph.edges[path[i-1]].attributes.get("piso_tatil") is True
            run.append(eid)
        elif run:cost+=finish(run,left,a.get("piso_tatil") is True);run=[]
        if a.get("escada") is True:
            if a.get("step_count")==1:
                obs=(a.get("warning_tactile_paving_a"),a.get("warning_tactile_paving_b"))
                key="unmarked_obstacle_or_step_m" if False in obs else "marked_obstacle_or_step_m" if obs==(True,True) else "unknown_warning_obstacle_or_step_m"
                cost+=p.get(key,0)
            else:cost+=p.get("stairway_m",0)
        if a.get("rampa") is True and any(a.get(k) is False for k in ["warning_tactile_paving_a","warning_tactile_paving_b"]):cost+=p.get("unmarked_ramp_m",0)
        if a.get("vehicle_crossing") is True:cost+=p.get("vehicle_crossing_m",0)
        if a.get("vehicle_shared_circulation") is True:cost+=e.length_m*p.get("shared_vehicle_m_per_m",0)
    cost+=finish(run,left,False)
    return cost,real


class ExhaustiveSearchTests(unittest.TestCase):
    def test_random_small_graphs_against_all_simple_paths_and_independent_cost(self):
        rng=random.Random(19112026)
        for trial in range(35):
            nodes=[str(n) for n in range(6)];edges=[]
            for a in range(5):
                for b in range(a+1,6):
                    if b!=a+1 and rng.random()>.24:continue
                    attrs=known(piso_tatil=rng.choice([True,False,None]),escada=rng.choice([True,False]),
                                step_count=rng.choice([1,4,None]),vehicle_crossing=rng.choice([True,False,None]),
                                vehicle_shared_circulation=rng.choice([True,False,None]))
                    edges.append(Edge(f"{a}-{b}",str(a),str(b),rng.choice([1.2,3.4,6.1,12.3]),attrs))
            graph=Graph(nodes,edges);req=request(origin_node="0",destination_node="5")
            for scope in ["all_non_tactile","between_tactile_paths"]:
                d=document();d["recommendation"].update(non_tactile_distance_multiplier=3,non_tactile_distance_scope=scope)
                d["recommendation"]["penalties"].update(vehicle_crossing_m=50,shared_vehicle_m_per_m=2)
                cfg=configure(d);sc=scorer(graph,cfg,req)
                allpaths=list(enumerate_paths(graph,"0","5"))
                for path in allpaths:
                    co,re=independent_cost(graph,path,req,cfg)
                    self.assertAlmostEqual(co,sc.evaluate(path)["score"]["equivalent_m"])
                for objective in ["recommended","shortest_distance","lower_vehicle_exposure"]:
                    search=PathSearch(graph,graph.adjacency,sc,objective,Budget(500000,30))
                    ans=search.next_result()
                    routes=[sc.evaluate(path) for path in allpaths]
                    def rank(r):
                        if objective=="shortest_distance":return (metre(r["distance_m"]),score_key(r))
                        if objective=="lower_vehicle_exposure":
                            v=r["features"]["vehicles"]
                            return (len(v["unknown_segment_ids"]),v["crossings"]["known_count"],metre(v["shared_circulation"]["known_length_m"]),score_key(r))
                        return (score_key(r),)
                    self.assertEqual(rank(ans),min(rank(r) for r in routes),(trial,scope,objective))
                    self.assertFalse(search.limited)
                    second=search.next_result()
                    remaining=[r for r in routes if r['id']!=ans['id']]
                    self.assertEqual(second is None,not remaining)
                    if remaining:self.assertEqual(rank(second),min(rank(r) for r in remaining))


if __name__=="__main__":unittest.main()
