"""Bounded objective searches over native, oriented, loopless paths."""
from __future__ import annotations
from dataclasses import dataclass
import heapq
import itertools
import math
import time
from .scoring import metre, score_key


@dataclass
class Budget:
    maximum_expansions: int
    maximum_seconds: float
    clock: object = time.monotonic
    expansions: int = 0
    goal_paths_examined: int = 0
    reason: str | None = None

    def __post_init__(self):
        self.started = self.clock()

    def available(self):
        if self.reason:
            return False
        if self.clock()-self.started >= self.maximum_seconds:
            self.reason = "time_limit"
        elif self.expansions >= self.maximum_expansions:
            self.reason = "expansion_limit"
        return self.reason is None


def is_tactile(edge):
    return edge.attributes.get("piso_tatil") is True and edge.attributes.get("tatil_interrupcoes") is not True


def _filter(graph, allowed, rules, direction_rule=None):
    return {n: [a for a in adj if a[1] in allowed and a[1] not in rules.excluded and
                (not direction_rule or a[1] not in direction_rule[0] or a[2] in direction_rule[1])]
            for n, adj in graph.adjacency.items()}


def recommendation_tiers(graph, config, rules):
    all_ids = set(graph.edges)
    tactile = {e for e, edge in graph.edges.items() if is_tactile(edge)}
    tiers = []
    if config.recommendation["prefer_continuous_tactile"]:
        tiers.append(("continuous_tactile", _filter(graph, tactile, rules)))
    for rule in rules.preferred:
        targets = set(rule["segment_ids"])
        tiers.append(("specific:"+rule["id"], _filter(graph, tactile | targets, rules,
                      (targets, set(rule.get("directions", ["forward", "reverse"]))))))
    tiers.append(("all_eligible_walkways", _filter(graph, all_ids, rules)))
    return tiers


def objective_graph(graph, objective, rules):
    if objective == "tactile_continuity":
        ids = {e for e, edge in graph.edges.items() if is_tactile(edge)}
    elif objective == "no_stairs_or_steps":
        ids = {e for e, edge in graph.edges.items() if edge.attributes.get("escada") is False}
    elif objective == "no_ramps":
        ids = {e for e, edge in graph.edges.items() if edge.attributes.get("rampa") is False}
    else:
        ids = set(graph.edges)
    return _filter(graph, ids, rules)


def reachable(adjacency, start, end):
    seen, todo = {start}, [start]
    while todo:
        node = todo.pop()
        if node == end:
            return True
        for nxt, _, _ in adjacency.get(node, []):
            if nxt not in seen:
                seen.add(nxt)
                todo.append(nxt)
    return False


def _lower_lengths(adjacency, edges, end):
    reverse = {n: [] for n in adjacency}
    for node, adj in adjacency.items():
        for nxt, eid, _ in adj:
            reverse[nxt].append((node, edges[eid].length_m))
    queue, best = [(0., end)], {end: 0.}
    while queue:
        distance, node = heapq.heappop(queue)
        if distance != best[node]:
            continue
        for nxt, length in reverse[node]:
            d = distance+length
            if d < best.get(nxt, math.inf):
                best[nxt] = d
                heapq.heappush(queue, (d, nxt))
    return best


class PathSearch:
    def __init__(self, graph, adjacency, scorer, objective, budget):
        self.graph, self.adjacency, self.scorer = graph, adjacency, scorer
        self.objective, self.budget = objective, budget
        self.request, self.rules = scorer.request, scorer.rules
        self.lower = _lower_lengths(adjacency, graph.edges, self.request.destination_node)
        self.serial = itertools.count()
        self.queue, self.ready = [], []
        self.exhausted, self.returned, self.limited = False, 0, False
        self.use_lower = not any(rule["equivalent_adjustment_m"] < 0 for rule in self.rules.adjustments)
        start = self.request.origin_node
        if start in self.lower:
            label = {"node": start, "gap": 0., "gap_ramp": False, "phase": 0,
                     "progress": self.rules.initial, "cost": 0., "real": 0.,
                     "unknown_vehicle": 0, "crossings": 0, "shared_m": 0.,
                     "path": (), "visited": frozenset({start})}
            self._push(label)
        else:
            self.exhausted = True

    def _bound(self, label):
        lower = self.lower[label["node"]]
        if self.objective == "shortest_distance":
            return (metre(label["real"]+lower),)
        if self.objective == "lower_vehicle_exposure":
            return (label["unknown_vehicle"], label["crossings"], metre(label["shared_m"]))
        return (metre(label["cost"]+(lower if self.use_lower else 0)),)

    def _push(self, label):
        # Exact simple-path search: do not merge states with different visited
        # sets, which could silently remove a valid future alternative.
        heapq.heappush(self.queue, (self._bound(label), next(self.serial), label))

    def _phases(self, label, edge):
        non = edge.attributes.get("piso_tatil") is False
        tactile = edge.attributes.get("piso_tatil") is True
        phase = label["phase"]
        if self.scorer.scope == "all_non_tactile" or self.scorer.multiplier == 1:
            return [(0, non)]
        if tactile:
            return [] if phase == 2 else [(1, False)]
        if non:
            if phase == 0:
                return [(0, False)]
            if phase == 2:
                return [(2, False)]
            # Choose whether this run is terminal at its FIRST edge only.
            # Switching halfway would incorrectly charge just a run prefix.
            return [(1, True)] if label["gap"] else [(1, True), (2, False)]
        # Unknown cannot serve as the documented tactile boundary of a gap.
        if phase == 1 and label["gap"]:
            return []
        return [(0, False)]

    def next_result(self):
        if self.ready:
            self.returned += 1
            return self.ready.pop(0)
        goals, goal_bound = [], None
        while self.queue:
            if goal_bound is not None and self.queue[0][0] > goal_bound:
                break
            if not self.budget.available():
                self.limited = True
                break
            bound, _, label = heapq.heappop(self.queue)
            self.budget.expansions += 1
            node = label["node"]
            if node == self.request.destination_node:
                valid_phase = self.scorer.scope != "between_tactile_paths" or self.scorer.multiplier == 1 or label["phase"] != 1 or not label["gap"]
                if valid_phase and self.rules.complete(label["progress"]):
                    route = self.scorer.evaluate(label["path"])
                    if abs(route["score"]["equivalent_m"]-label["cost"]) > 1e-7:
                        raise AssertionError(f"Incremental and aggregate scores differ: {label['path']}, scope={self.scorer.scope}, phase={label['phase']}, incremental={label['cost']}, aggregate={route['score']['equivalent_m']}")
                    self.budget.goal_paths_examined += 1
                    goals.append(route)
                    goal_bound = bound
                continue
            for nxt, eid, direction in self.adjacency.get(node, []):
                if nxt in label["visited"] or nxt not in self.lower:
                    continue
                progress = self.rules.advance(label["progress"], eid)
                if progress is None:
                    continue
                edge = self.graph.edges[eid]
                for phase, extra in self._phases(label, edge):
                    ns, amount, _, events = self.scorer.increment((node, label["gap"], label["gap_ramp"]), edge, direction, extra,
                                                                label["path"][-1] if label["path"] else None)
                    attrs = edge.attributes
                    unknown = int(type(attrs.get("vehicle_crossing")) is not bool or type(attrs.get("vehicle_shared_circulation")) is not bool)
                    self._push({"node": nxt, "gap": ns[1], "gap_ramp": ns[2], "phase": phase,
                                "progress": progress, "cost": label["cost"]+amount,
                                "real": label["real"]+edge.length_m,
                                "unknown_vehicle": label["unknown_vehicle"]+unknown,
                                "crossings": label["crossings"]+events["vehicle_crossings"],
                                "shared_m": label["shared_m"]+(edge.length_m if attrs.get("vehicle_shared_circulation") is True else 0),
                                "path": label["path"]+(eid,), "visited": label["visited"] | {nxt}})
        self.exhausted = not self.queue
        # Phase guesses can describe the same completed route; only one path.
        unique = {route["id"]: route for route in goals}
        self.ready = sorted(unique.values(), key=lambda r: (score_key(r), r["id"]))
        if self.ready:
            self.returned += 1
            return self.ready.pop(0)
        return None

    def status(self):
        return "limited" if self.limited else "exhausted" if self.exhausted and not self.ready else "more_candidates_possible"
