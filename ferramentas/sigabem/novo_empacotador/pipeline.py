"""Calculate -> deduplicate -> select -> preparation plan. No synthesis/publication."""
from __future__ import annotations
import copy
import time
from . import CONTRACT, __version__
from .config import ConfigurationError, digest, configure
from .model import Request
from .scoring import Scorer, PairRules, score_key
from .search import Budget, PathSearch, recommendation_tiers, objective_graph, reachable
from .selection import select_routes


def _path_in_group(route, adjacency):
    node = route["_origin_node"]
    for step in route["oriented_segments"]:
        choices = [(n, e, d) for n, e, d in adjacency.get(node, [])
                   if e == step["segment_id"] and d == step["direction"]]
        if not choices:
            return False
        node = choices[0][0]
    return True


def calculate_pair(graph, config, request, *, clock=time.monotonic):
    limits = config.search
    audit = {"pair_id": request.key, "request": copy.deepcopy(request.__dict__),
             "objectives": [], "limits_reached": [], "pending": [], "candidate_inventory": []}
    if request.origin_node not in graph.nodes or request.destination_node not in graph.nodes:
        audit["status"] = "requires_resolution"
        audit["pending"].append({"code": "native_access_link_missing"})
        return [], audit
    if request.origin_node == request.destination_node:
        audit["status"] = "shared_access_no_traversal"
        audit['pending'].append({'code':'shared_access_internal_guidance_not_calculated',
                                 'meaning':'Same native graph access; no internal path invented'})
        return [], audit
    try:
        rules = PairRules(graph, config, request)
    except ConfigurationError as exc:
        audit["status"] = "requires_resolution"
        audit["pending"].append({"code": "specific_rule_invalid", "detail": str(exc)})
        return [], audit
    audit["applied_specific_rule_ids"] = rules.applied_ids
    scorer = Scorer(graph, config, request, rules)
    budget = Budget(limits["max_expansions_per_pair"], limits["max_seconds_per_pair"], clock)
    tiers = recommendation_tiers(graph, config, rules)
    searches, states, pool = {}, {}, {}
    recommended_id = None
    # Recommended first, irrespective of editable objective display order.
    objectives = ["recommended"] + [x for x in limits["objectives"] if x != "recommended"]
    for objective in objectives:
        states[objective] = {"objective": objective, "candidate_ids": [], "attempts": [], "status": "not_started"}
    for round_index in range(limits["max_results_per_objective"]):
        for objective in objectives:
            record = states[objective]
            if record["status"] in {"exhausted", "no_verified_candidate", "constraint_conflict"}:
                continue
            if len(pool) >= limits["max_candidates_per_pair"]:
                record["status"] = "candidate_limit"
                if "candidate_limit" not in audit["limits_reached"]:
                    audit["limits_reached"].append("candidate_limit")
                continue
            if not budget.available():
                record["status"] = budget.reason
                continue
            if objective not in searches:
                groups = tiers if objective == "recommended" else [(objective, objective_graph(graph, objective, rules))]
                for label, adjacency in groups:
                    required = {e for ids, _ in rules.required for e in ids}
                    available = {e for adj in adjacency.values() for _, e, _ in adj}
                    if not required <= available:
                        record["attempts"].append({"group": label, "status": "required_adjustment_conflict"})
                        continue
                    if not reachable(adjacency, request.origin_node, request.destination_node):
                        record["attempts"].append({"group": label, "status": "no_connection_in_this_subgraph"})
                        continue
                    search = PathSearch(graph, adjacency, scorer, objective, budget)
                    result = search.next_result()
                    record["attempts"].append({"group": label, "status": search.status()})
                    if result is not None:
                        searches[objective] = search
                        break
                    if budget.reason:
                        break
                else:
                    result = None
                if objective not in searches:
                    record["status"] = budget.reason or ("constraint_conflict" if required and record["attempts"] and all(x["status"] == "required_adjustment_conflict" for x in record["attempts"]) else "no_verified_candidate")
                    continue
            else:
                search = searches[objective]
                result = search.next_result()
            if result is None:
                record["status"] = budget.reason or "exhausted"
                continue
            result["_origin_node"] = request.origin_node
            result["recommendation_group"] = next((i for i, (_, adjacency) in enumerate(tiers) if _path_in_group(result, adjacency)), len(tiers))
            result.pop("_origin_node")
            rid = result["id"]
            if rid not in pool:
                result["found_by_objectives"] = []
                pool[rid] = result
            if objective not in pool[rid]["found_by_objectives"]:
                pool[rid]["found_by_objectives"].append(objective)
            if rid not in record["candidate_ids"]:
                record["candidate_ids"].append(rid)
            record["status"] = "candidate_found_search_limited" if search.limited else "found"
            if objective == "recommended" and recommended_id is None:
                recommended_id = rid
    if budget.reason:
        audit["limits_reached"].append(budget.reason)
    for objective, record in states.items():
        search = searches.get(objective)
        record["search_exhausted"] = bool(search and search.exhausted and not search.ready)
        if search and search.returned >= limits["max_results_per_objective"] and not record["search_exhausted"]:
            record["result_limit_reached"] = True
        record["outcome_scope"] = "calculated_graph_and_limits_only"
        audit["objectives"].append(record)
    for disabled in set(("recommended", "tactile_continuity", "no_stairs_or_steps", "no_ramps", "lower_vehicle_exposure", "shortest_distance"))-set(objectives):
        audit["objectives"].append({"objective": disabled, "status": "disabled", "candidate_ids": []})
    candidates = list(pool.values())
    for route in candidates:
        for condition, feature in route["features"].items():
            if feature["unknown_segment_ids"]:
                audit["pending"].append({"code": "condition_not_fully_verifiable", "route_id": route["id"],
                                         "condition": condition, "segment_ids": feature["unknown_segment_ids"]})
    for route in candidates:
        route["is_recommended"] = route["id"] == recommended_id
    selected, composition = select_routes(candidates, recommended_id, config.distribution)
    audit.update({"status": "calculated" if selected else "no_calculated_route",
                  "message_code": None if selected else "NO_CALCULATED_ROUTE_SATISFIES",
                  "recommended_route_id": recommended_id, "composition": composition,
                  "candidate_count": len(candidates), "selected_count": len(selected),
                  "expansions": budget.expansions, "goal_paths_examined": budget.goal_paths_examined,
                  "configured_search_limits": copy.deepcopy(limits),
                  "recommendation_search_complete": bool(recommended_id and not searches["recommended"].limited),
                  "candidate_inventory": [{"id": r["id"], "segment_ids": r["segment_ids"],
                       "oriented_segments": r["oriented_segments"], "found_by_objectives": r["found_by_objectives"],
                       "features": r["features"], "score": r["score"],
                       "selected": r["id"] in {s["id"] for s in selected},
                       "selection_reason": next((reason["reason"] for reason in composition.get("reasons", []) if reason["route_id"] == r["id"]), "not_needed_or_distribution_cap")} for r in sorted(candidates, key=lambda r: (score_key(r), r["id"]))]})
    return selected, audit


def build_candidate(graph, config, requests, *, clock=time.monotonic, target="homologation", purpose="walking_guidance"):
    if target != "homologation":
        raise ConfigurationError("This implementation only emits homologation candidates")
    if purpose != "walking_guidance":
        raise ConfigurationError("Unsupported candidate purpose")
    verified_config = configure(config.document, config.adjustments)
    if digest(config.effective) != config.sha256 or verified_config.rules != config.rules or verified_config.diagnostics != config.diagnostics:
        raise ConfigurationError("Configuration mutated after version/hash resolution")
    graph.verify_integrity()
    if len({request.key for request in requests}) != len(requests):
        raise ConfigurationError("Duplicate request identity")
    pairs, audits, plan = [], [], []
    for request in requests:
        routes, report = calculate_pair(graph, config, request, clock=clock)
        audits.append(report)
        pairs.append({"id": request.key, "request": copy.deepcopy(request.__dict__),
                      "recommended_route_id": report.get("recommended_route_id"),
                      "routes": routes, "availability": report["status"],
                      "search": {name: copy.deepcopy(report.get(name)) for name in
                                 ("objectives", "limits_reached", "pending", "recommendation_search_complete")},
                      "composition": copy.deepcopy(report.get("composition", {}))})
        plan.extend({"pair_id": request.key, "route_id": route["id"],
                     "oriented_segments": copy.deepcopy(route["oriented_segments"]),
                     "stage": "selected_pending_preparation"} for route in routes)
    report = {"configuration_diagnostics": list(config.diagnostics), "map_issues": copy.deepcopy(graph.issues),
              "pairs": audits, "publication_performed": False, "audio_synthesized": False}
    from .persistent import sources
    if sources(config.adjustments):
        report['persistent_adjustments']={'status':'pending_workspace_stage','sources':sources(config.adjustments),
            'meaning':'Route calculation only; application is recorded separately by the generation manifest'}
    package = {"format": CONTRACT, "schema_version": 1, "target": target, "stage": "candidate",
               "support_profile": "visual", "purpose": purpose,
               "method_version": "novo-empacotador/"+__version__,
               "configuration": {"id": config.document["id"], "revision": config.document["revision"],
                    "schema_version": config.document["schema_version"], "sha256": config.sha256,
                    "effective": config.effective,
                    "recommendation": copy.deepcopy(config.recommendation),
                    "distribution": copy.deepcopy(config.distribution),
                    "diagnostics": list(config.diagnostics)},
               "map": {"id": graph.map_id, "revision": graph.revision, "sha256": graph.sha256,
                       "source_snapshot_sha256": getattr(graph, "source_snapshot_sha256", None)},
               "report_sha256": digest(report), "pairs": pairs,
               "approval": {"editorial": "not_evaluated", "listening": "not_evaluated", "field": "not_evaluated"}}
    return {"package": package, "report": report, "preparation_plan": plan}


def prepare_selected(candidate, preparer):
    """Explicit integration seam. Caller supplies preparer; never invoked by build."""
    routes = {r["id"]: r for pair in candidate["package"]["pairs"] for r in pair["routes"]}
    expected = {entry["route_id"] for entry in candidate["preparation_plan"]}
    if expected != set(routes) or len(candidate["preparation_plan"]) != len(routes):
        raise ConfigurationError("Preparation plan differs from distributed routes")
    results = []
    for entry in candidate["preparation_plan"]:
        route = copy.deepcopy(routes[entry["route_id"]])
        result = preparer(route)
        if isinstance(result, dict) and result.get("route_id", route["id"]) != route["id"]:
            raise ConfigurationError("Preparer returned another route")
        results.append({"route_id": route["id"], "result": result})
    return results
