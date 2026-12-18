"""Deterministic set composition, independent of recommendation search."""
from __future__ import annotations
import itertools
from .features import CONDITIONS, verified_vehicle_vector
from .scoring import score_key, metre


def coverage_tokens(route, best_vehicle):
    f = route["features"]
    tokens = set()
    if f["tactile_discontinuity"]["status"] == "absent":
        tokens.add("tactile_continuity")
    if f["stairs_or_steps"]["status"] == "absent":
        tokens.add("no_stairs_or_steps")
    if f["ramps"]["status"] == "absent":
        tokens.add("no_ramps")
    vector = verified_vehicle_vector(f)
    if vector is not None and best_vehicle is not None and (vector[0], metre(vector[1])) == best_vehicle:
        tokens.add("lower_vehicle_exposure")
    return tokens


def meaningful_difference(a, b, settings):
    af, bf = a["features"], b["features"]
    if any(af[c]["status"] != bf[c]["status"] for c in CONDITIONS):
        return True
    for name in ("single_step_segment_ids", "stairway_segment_ids", "unknown_step_count_segment_ids"):
        if bool(af["stairs_or_steps"][name]) != bool(bf["stairs_or_steps"][name]):
            return True
    av, bv = af["vehicles"], bf["vehicles"]
    if av["crossings"]["known_count"] != bv["crossings"]["known_count"]:
        return True
    if abs(av["shared_circulation"]["known_length_m"]-bv["shared_circulation"]["known_length_m"]) >= settings["min_shared_vehicle_difference_m"]:
        return True
    if abs(a["distance_m"]-b["distance_m"]) >= settings["min_real_length_difference_m"]:
        return True
    if abs(a["non_tactile_length_m"]-b["non_tactile_length_m"]) >= settings["min_non_tactile_difference_m"]:
        return True
    return False


def select_routes(candidates, recommended_id, settings):
    by_id = {r["id"]: r for r in candidates}
    if recommended_id not in by_id:
        return [], {"reason": "recommended_not_calculated", "coverage": {}, "combinations": []}
    vectors = [verified_vehicle_vector(r["features"]) for r in candidates]
    best_vehicle = min(((v[0], metre(v[1])) for v in vectors if v is not None), default=None)
    tokens = {r["id"]: coverage_tokens(r, best_vehicle) for r in candidates}
    selected = [by_id[recommended_id]]
    reasons = [{"route_id": recommended_id, "reason": "preserved_recommendation",
                "new_coverage": sorted(tokens[recommended_id])}]
    covered = set(tokens[recommended_id])
    priority = settings["coverage_priority"]
    while len(selected) < settings["max_routes_per_pair"]:
        selected_ids = {r["id"] for r in selected}
        eligible = [r for r in candidates if r["id"] not in selected_ids and
                    all(meaningful_difference(r, chosen, settings) for chosen in selected)]
        if not eligible:
            break
        def rank(route):
            novel = tokens[route["id"]]-covered
            return (-len(novel), tuple(-int(p in novel) for p in priority), score_key(route), route["id"])
        chosen = min(eligible, key=rank)
        novel = tokens[chosen["id"]]-covered
        selected.append(chosen)
        reasons.append({"route_id": chosen["id"], "reason": "additional_coverage" if novel else "meaningful_condition_or_distance_diversity",
                        "new_coverage": [p for p in priority if p in novel]})
        covered.update(tokens[chosen["id"]])
    coverage = {}
    for criterion in priority:
        found = [r["id"] for r in candidates if criterion in tokens[r["id"]]]
        distributed = [r["id"] for r in selected if criterion in tokens[r["id"]]]
        coverage[criterion] = {"candidate_ids": found, "distributed_ids": distributed,
                               "status": "represented" if distributed else "not_distributed" if found else "not_verified_in_candidates"}
    coverage["lower_vehicle_exposure"]["meaning"] = "known_absence" if best_vehicle == (0, 0) else "minimum_verified_exposure_among_found_candidates" if best_vehicle is not None else "no_fully_verifiable_candidate"
    coverage["lower_vehicle_exposure"]["minimum_found_vector"] = best_vehicle
    combinations = []
    for count in range(1, len(CONDITIONS)+1):
        for required in itertools.combinations(CONDITIONS, count):
            found = [r["id"] for r in candidates if all(r["features"][c]["status"] == "absent" for c in required)]
            distributed = [r["id"] for r in selected if all(r["features"][c]["status"] == "absent" for c in required)]
            combinations.append({"must_avoid": list(required), "candidate_ids": found,
                                 "distributed_ids": distributed,
                                 "status": "represented" if distributed else "not_distributed" if found else "no_candidate_verified"})
    return selected, {"reasons": reasons, "coverage": coverage, "combinations": combinations,
                      "stopped_below_cap": len(selected) < settings["max_routes_per_pair"],
                      "limit": settings["max_routes_per_pair"],
                      "no_promise_of_all_combinations": True}
