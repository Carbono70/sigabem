"""Recommendation costs. Physical conditions never disappear under preferences."""
from __future__ import annotations
import math
from collections import Counter
from .config import ConfigurationError, digest
from .features import characterize, crossing_increment


def metre(value):
    return math.floor(value + .5 + 1e-10)


class PairRules:
    def __init__(self, graph, config, request):
        self.required, self.preferred, self.adjustments = [], [], []
        self.excluded, self.applied_ids = set(), []
        for rule in config.rules:
            if not rule.get("enabled", True):
                continue
            if rule.get("support_profile", "visual") != "visual":
                continue
            targets = set(rule.get("endpoint_locality_ids", []))
            origin = request.origin_locality_id in targets
            destination = request.destination_locality_id in targets
            role = rule.get("endpoint_role", "either")
            if targets and not ((origin and role != "destination") or (destination and role != "origin")):
                continue
            if rule.get("map_id", graph.map_id) != graph.map_id:
                raise ConfigurationError(f"Rule map needs review: {rule['id']}")
            ids = rule.get("segment_ids", [rule.get("segment_id")])
            if any(e not in graph.edges for e in ids + rule.get("excluded_segment_ids", [])):
                raise ConfigurationError(f"Rule target needs review: {rule['id']}")
            if "expected_step_count" in rule and any(graph.edges[e].attributes.get("step_count") != rule["expected_step_count"] for e in ids):
                raise ConfigurationError(f"Rule precondition needs review: {rule['id']}")
            self.applied_ids.append(rule["id"])
            if rule["action"] == "adjust_segment_cost":
                self.adjustments.append(rule)
            elif rule.get("enforcement", "preferred") == "required":
                ordered = rule.get("segment_order", "any") == "listed_toward_endpoint"
                if ordered and origin and destination:
                    raise ConfigurationError("Both endpoints in ordered adjustment scope: review required")
                sequence = list(reversed(ids)) if ordered and origin else list(ids)
                self.required.append((sequence, ordered))
                self.excluded.update(rule.get("excluded_segment_ids", []))
            else:
                self.preferred.append(rule)
        if any(set(ids) & self.excluded for ids, _ in self.required):
            raise ConfigurationError("Conflicting required and excluded segments")
        priorities = [r.get("priority", 50) for r in self.preferred]
        if len(priorities) != len(set(priorities)):
            raise ConfigurationError("Equal-priority competing preferred rules require review")
        self.preferred.sort(key=lambda r: -r.get("priority", 50))

    @property
    def initial(self):
        return tuple(0 for _ in self.required)

    def advance(self, state, eid):
        result = list(state)
        for i, (ids, ordered) in enumerate(self.required):
            if eid not in ids:
                continue
            position = ids.index(eid)
            if ordered:
                if result[i] != position:
                    return None
                result[i] += 1
            else:
                result[i] |= 1 << position
        return tuple(result)

    def complete(self, state):
        return all(value == (len(ids) if ordered else (1 << len(ids))-1)
                   for value, (ids, ordered) in zip(state, self.required))

    def adjustment(self, eid, direction):
        return sum(rule["equivalent_adjustment_m"] for rule in self.adjustments
                   if rule["segment_id"] == eid and direction in rule.get("directions", ["forward", "reverse"]))


class Scorer:
    def __init__(self, graph, config, request, rules):
        self.graph, self.config, self.request, self.rules = graph, config, request, rules
        self.rec = config.recommendation
        self.p = self.rec["penalties"]
        self.threshold = self.rec["long_gap_threshold_m"]
        self.multiplier = self.rec["non_tactile_distance_multiplier"]
        self.scope = self.rec["non_tactile_distance_scope"]

    def gap(self, length, ramp):
        if not length:
            return 0.
        key = "long_gap_m" if length > self.threshold else "short_gap_m"
        return self.p.get("ramp_"+key, self.p.get(key, 0)) if ramp else self.p.get(key, 0)

    def increment(self, state, edge, direction, extra_eligible=False, previous_edge_id=None):
        """State: node, clipped continuous gap length, any ramp in gap."""
        node, length, ramp = state
        attrs, parts, flags = edge.attributes, Counter(), Counter()
        if node != self.request.origin_node and self.graph.degree[node] >= 3:
            parts["decision_junction_m"] = self.p.get("decision_junction_m", 0)
            flags["decisions"] = 1
        non = attrs.get("piso_tatil") is False
        if non:
            new_length = self.threshold+1 if length+edge.length_m > self.threshold else length+edge.length_m
            new_ramp = ramp or attrs.get("rampa") is True
            parts["tactile_gap_m"] = self.gap(new_length, new_ramp)-self.gap(length, ramp)
            if extra_eligible:
                parts["non_tactile_distance_surcharge_m"] = (self.multiplier-1)*edge.length_m
        else:
            new_length, new_ramp = 0., False
        if attrs.get("escada") is True:
            flags["single_steps" if attrs.get("step_count") == 1 else "stairways_or_unknown_count"] = 1
            if attrs.get("step_count") == 1:
                self._obstacle(parts, attrs)
            else:
                parts["stairway_m"] += self.p.get("stairway_m", 0)
        if attrs.get("rampa") is True:
            flags["ramps"] = 1
            if any(attrs.get(k) is False for k in ("warning_tactile_paving_a", "warning_tactile_paving_b")):
                parts["unmarked_ramp_m"] += self.p.get("unmarked_ramp_m", 0)
        for obstacle in attrs.get("obstacles", []):
            # Only explicitly registered physical occurrences, never an inferred inventory.
            self._obstacle(parts, obstacle)
            flags["registered_obstacles"] += 1
        if attrs.get("tactile_defect") is True:
            parts["tactile_defect_m"] += self.p.get("tactile_defect_m", 0)
        if attrs.get("vehicle_crossing") is True:
            event = crossing_increment(edge, self.graph.edges[previous_edge_id] if previous_edge_id else None)
            parts["vehicle_crossing_m"] = self.p.get("vehicle_crossing_m", 0)*event
            flags["vehicle_crossings"] = event
        if attrs.get("vehicle_shared_circulation") is True:
            parts["shared_vehicle_m"] = self.p.get("shared_vehicle_m_per_m", 0)*edge.length_m
        base = edge.length_m + sum(parts.values())
        requested = self.rules.adjustment(edge.id, direction)
        effective = max(-base, requested)
        if requested:
            parts["specific_adjustment_m"] = effective
        flags["bonus_clipped_m"] = max(0, -requested-base)
        nxt = edge.b if direction == "forward" else edge.a
        return (nxt, new_length, new_ramp), base+effective, parts, flags

    def _obstacle(self, parts, attrs):
        observations = (attrs.get("warning_tactile_paving_a"), attrs.get("warning_tactile_paving_b"))
        key = "unmarked_obstacle_or_step_m" if any(x is False for x in observations) else "marked_obstacle_or_step_m" if all(x is True for x in observations) else "unknown_warning_obstacle_or_step_m"
        parts[key] += self.p.get(key, 0)

    def evaluate(self, path):
        graph = self.graph
        nodes, oriented = graph.traverse(path, self.request.origin_node)
        if not path or nodes[-1] != self.request.destination_node:
            raise ConfigurationError("Route does not connect the requested native accesses")
        progress = self.rules.initial
        for eid in path:
            if eid in self.rules.excluded:
                raise ConfigurationError("Route violates mandatory adjustment")
            progress = self.rules.advance(progress, eid)
            if progress is None:
                raise ConfigurationError("Route violates mandatory segment order")
        if not self.rules.complete(progress):
            raise ConfigurationError("Route omits mandatory segments")
        eligible = set()
        run, begin = [], 0
        for i, eid in enumerate(path):
            if graph.edges[eid].attributes.get("piso_tatil") is False:
                if not run:
                    begin = i
                run.append(eid)
            elif run:
                if self.scope == "all_non_tactile" or (begin > 0 and graph.edges[path[begin-1]].attributes.get("piso_tatil") is True and graph.edges[eid].attributes.get("piso_tatil") is True):
                    eligible.update(run)
                run = []
        if run and self.scope == "all_non_tactile":
            eligible.update(run)
        state, cost, parts, flags = (self.request.origin_node, 0., False), 0., Counter(), Counter()
        cost_evidence = []
        previous_edge_id = None
        for step in oriented:
            edge = graph.edges[step["segment_id"]]
            state, amount, costs, events = self.increment(state, edge, step["direction"], edge.id in eligible, previous_edge_id)
            previous_edge_id = edge.id
            cost += amount
            parts.update(costs)
            flags.update(events)
            cost_evidence.append({"segment_id": edge.id, "direction": step["direction"],
                                  "physical_m": edge.length_m, "equivalent_m": amount,
                                  "components": dict(costs), "events": dict(events),
                                  "registered_facts": {name: edge.attributes.get(name) for name in
                                    ("piso_tatil", "escada", "step_count", "rampa", "warning_tactile_paving_a",
                                     "warning_tactile_paving_b", "vehicle_crossing", "vehicle_crossing_type",
                                     "vehicle_shared_circulation", "vehicle_crossing_id", "acessivel", "tactile_defect", "obstacles")}})
        real = sum(graph.edges[e].length_m for e in path)
        non = sum(graph.edges[e].length_m for e in path if graph.edges[e].attributes.get("piso_tatil") is False)
        features = characterize(graph, path)
        ties = {"real_length": metre(real), "fewer_decisions": flags["decisions"],
                "lower_penalty": metre(cost-real),
                "shorter_non_tactile_length": metre(non) if not features["tactile_discontinuity"]["unknown_segment_ids"] else None}
        tie = ties[self.rec["tie_breaker"]]
        return {"id": "route-"+digest({"request": self.request.__dict__, "path": oriented})[:24],
                "origin_id": self.request.origin_id, "destination_id": self.request.destination_id,
                "context": self.request.context, "segment_ids": list(path), "oriented_segments": oriented,
                "distance_m": real, "non_tactile_length_m": non,
                "eligible_multiplied_length_m": sum(graph.edges[e].length_m for e in eligible),
                "features": features, "cost_evidence": cost_evidence,
                "score": {"equivalent_m": cost, "physical_m": real,
                "components": dict(parts), "events": dict(flags), "tie_breaker": self.rec["tie_breaker"],
                "rank": [metre(cost), tie], "tie_verifiable": tie is not None},
                "approval": {"editorial": "not_evaluated", "listening": "not_evaluated", "field": "not_evaluated"}}


def score_key(route):
    score = route["score"]
    return (route.get("recommendation_group", 0), score["rank"][0],
            score["rank"][1] if score["rank"][1] is not None else math.inf)
