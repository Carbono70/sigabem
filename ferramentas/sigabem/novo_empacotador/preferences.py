"""Pure reference consumer contract; no local storage or app changes."""
from __future__ import annotations
import copy
from . import CONTRACT
from .config import ConfigurationError
from .features import CONDITIONS
from .scoring import score_key, metre

LEVELS = {"must_avoid", "prefer_avoid", "no_preference"}
DISTANCE = {"shortest_distance", "other_preferences"}
COVERAGE_CONDITION = {"tactile_continuity": "tactile_discontinuity",
                      "no_stairs_or_steps": "stairs_or_steps",
                      "lower_vehicle_exposure": "vehicles", "no_ramps": "ramps"}


def effective_preferences(persistent=None, temporary=None):
    effective = {"conditions": {name: "no_preference" for name in CONDITIONS},
                 "distance": "other_preferences"}
    for source in (persistent, temporary):
        if source is None:
            continue
        if not isinstance(source, dict) or set(source)-{"conditions", "distance"}:
            raise ConfigurationError("Unknown preference fields")
        conditions = source.get("conditions", {})
        if not isinstance(conditions, dict) or set(conditions)-set(CONDITIONS):
            raise ConfigurationError("Unknown condition preference")
        if any(level not in LEVELS for level in conditions.values()):
            raise ConfigurationError("Unknown avoidance level")
        effective["conditions"].update(copy.deepcopy(conditions))
        if "distance" in source:
            if source["distance"] not in DISTANCE:
                raise ConfigurationError("Unknown distance preference")
            effective["distance"] = source["distance"]
    return effective


def choose_distributed_routes(package, pair_id, persistent=None, temporary=None):
    if package.get("format") != CONTRACT or package.get("target") != "homologation":
        raise ConfigurationError("Unsupported route-choice contract/target")
    effective = effective_preferences(persistent, temporary)
    matches = [pair for pair in package["pairs"] if pair["id"] == pair_id]
    if len(matches) != 1:
        raise ConfigurationError("Unknown or duplicate pair identity")
    pair = matches[0]
    compatible, incompatible = [], []
    for route in pair["routes"]:
        failures = [{"condition": condition, "registered_status": route["features"][condition]["status"],
                     "reason": "not_verifiable" if route["features"][condition]["status"] == "not_verifiable" else "condition_present"}
                    for condition, preference in effective["conditions"].items()
                    if preference == "must_avoid" and route["features"][condition]["status"] != "absent"]
        if failures:
            incompatible.append({"route_id": route["id"], "failures": failures})
        else:
            compatible.append(route)
    order = [COVERAGE_CONDITION[c] for c in package["configuration"]["distribution"]["coverage_priority"]]
    def rank(route):
        penalties = tuple({"absent": 0, "present": 1, "not_verifiable": 2}[route["features"][condition]["status"]]
                          if effective["conditions"][condition] == "prefer_avoid" else 0 for condition in order)
        soft = (sum(penalties), penalties)
        distance = (metre(route["distance_m"]),)
        choice = (distance, soft) if effective["distance"] == "shortest_distance" else (soft,)
        return (*choice, score_key(route), not route["is_recommended"], route["id"])
    compatible.sort(key=rank)
    return {"code": "COMPATIBLE_DISTRIBUTED_ROUTES" if compatible else "NO_DISTRIBUTED_ROUTE_SATISFIES",
            "recommended_route_id": compatible[0]["id"] if compatible else None,
            "compatible_route_ids": [r["id"] for r in compatible],
            "incompatibilities": incompatible,
            "effective_preferences": effective, "temporary_override_applied": temporary is not None,
            "meaning": "Selection among distributed routes only; not a claim about all physical paths"}
