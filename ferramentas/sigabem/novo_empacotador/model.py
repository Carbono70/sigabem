"""Native endpoint graph. No database, nearest-node snapping or legacy imports."""
from __future__ import annotations
from dataclasses import dataclass, field
import copy
import math
from .config import ConfigurationError, digest


@dataclass(frozen=True)
class Edge:
    id: str
    a: str
    b: str
    length_m: float
    attributes: dict = field(default_factory=dict)
    directions: tuple = ("forward", "reverse")


@dataclass(frozen=True)
class Request:
    origin_id: str
    destination_id: str
    origin_node: str
    destination_node: str
    origin_locality_id: str = ""
    destination_locality_id: str = ""
    context: str = "walking"

    def __post_init__(self):
        for key in ("origin_id", "destination_id", "origin_node", "destination_node", "context"):
            if not isinstance(getattr(self, key), str) or not getattr(self, key).strip():
                raise ConfigurationError(f"Request {key}: non-empty text required")

    @property
    def key(self):
        return digest(self.__dict__)


class Graph:
    def __init__(self, nodes, edges, *, map_id="synthetic", revision=1, issues=()):
        self.nodes = frozenset(nodes)
        if any(not isinstance(n, str) or not n for n in self.nodes):
            raise ConfigurationError("Native node IDs must be non-empty text")
        if type(revision) is not int or revision < 0:
            raise ConfigurationError("Invalid map revision")
        if not isinstance(map_id, str) or not map_id:
            raise ConfigurationError("Map identity must be non-empty text")
        self.edges = {}
        self.adjacency = {n: [] for n in self.nodes}
        self.issues = list(issues)
        self.map_id, self.revision = map_id, revision
        for edge in edges:
            if not isinstance(edge.id, str) or not edge.id or edge.id in self.edges:
                raise ConfigurationError("Edge IDs must be non-empty and unique")
            if edge.a not in self.nodes or edge.b not in self.nodes or edge.a == edge.b:
                raise ConfigurationError(f"{edge.id}: invalid explicit endpoint link")
            if isinstance(edge.length_m, bool) or not math.isfinite(edge.length_m) or edge.length_m <= 0:
                raise ConfigurationError(f"{edge.id}: positive finite length required")
            if not edge.directions or not set(edge.directions) <= {"forward", "reverse"}:
                raise ConfigurationError(f"{edge.id}: explicit permitted directions required")
            if len(set(edge.directions)) != len(edge.directions):
                raise ConfigurationError("Duplicate directions")
            attrs = copy.deepcopy(edge.attributes)
            if attrs.get("rua") is True or attrs.get("caminho") is False:
                continue
            for name in ("piso_tatil", "escada", "rampa", "vehicle_crossing", "vehicle_shared_circulation"):
                if attrs.get(name) is not None and type(attrs[name]) is not bool:
                    raise ConfigurationError(f"{edge.id}: {name} is not boolean or unknown")
            count = attrs.get("step_count")
            if count is not None and (type(count) is not int or count < 1):
                raise ConfigurationError(f"{edge.id}: invalid step_count")
            if attrs.get("escada") is True and attrs.get("rampa") is True:
                raise ConfigurationError(f"{edge.id}: segment cannot be both ramp and stairway")
            if "vehicle_crossing_id" in attrs and (not isinstance(attrs["vehicle_crossing_id"], str) or not attrs["vehicle_crossing_id"]):
                raise ConfigurationError("vehicle_crossing_id must identify a complete physical occurrence")
            e = Edge(edge.id, edge.a, edge.b, float(edge.length_m), attrs, tuple(edge.directions))
            self.edges[e.id] = e
            if "forward" in e.directions:
                self.adjacency[e.a].append((e.b, e.id, "forward"))
            if "reverse" in e.directions:
                self.adjacency[e.b].append((e.a, e.id, "reverse"))
        self.adjacency = {n: sorted(adj) for n, adj in self.adjacency.items()}
        self.degree = {n: len({e.id for e in self.edges.values() if n in (e.a, e.b)}) for n in self.nodes}
        self.sha256 = digest({"map_id": map_id, "revision": revision, "nodes": sorted(self.nodes),
                              "edges": [e.__dict__ for e in sorted(self.edges.values(), key=lambda e: e.id)]})

    def verify_integrity(self):
        current = digest({"map_id": self.map_id, "revision": self.revision, "nodes": sorted(self.nodes),
                          "edges": [e.__dict__ for e in sorted(self.edges.values(), key=lambda e: e.id)]})
        expected = {n: [] for n in self.nodes}
        for edge in self.edges.values():
            if "forward" in edge.directions:
                expected[edge.a].append((edge.b, edge.id, "forward"))
            if "reverse" in edge.directions:
                expected[edge.b].append((edge.a, edge.id, "reverse"))
        expected = {n: sorted(adj) for n, adj in expected.items()}
        degree = {n: len({e.id for e in self.edges.values() if n in (e.a, e.b)}) for n in self.nodes}
        if current != self.sha256 or expected != self.adjacency or degree != self.degree:
            raise ConfigurationError("Map graph mutated after snapshot/hash resolution")

    def traverse(self, path, start):
        node = start
        nodes, oriented = [start], []
        for eid in path:
            edge = self.edges[eid]
            if node == edge.a and "forward" in edge.directions:
                direction, node = "forward", edge.b
            elif node == edge.b and "reverse" in edge.directions:
                direction, node = "reverse", edge.a
            else:
                raise ConfigurationError(f"Invalid oriented traversal: {eid}")
            nodes.append(node)
            oriented.append({"segment_id": eid, "direction": direction})
        if len(set(nodes)) != len(nodes):
            raise ConfigurationError("Repeated node in route")
        return nodes, oriented


def _distance(a, b):
    lon1, lat1, lon2, lat2 = map(math.radians, (*a, *b))
    h = math.sin((lat2-lat1)/2)**2 + math.cos(lat1)*math.cos(lat2)*math.sin((lon2-lon1)/2)**2
    return 6371008.8*2*math.asin(min(1, math.sqrt(h)))


def graph_from_snapshot(snapshot, config):
    """Only consume an explicitly provided frozen snapshot. Never read stores."""
    nodes = snapshot.get("nodes", {})
    edges, issues = [], copy.deepcopy(snapshot.get('import_issues', []))
    bidirectional = config.document["calculation"]["direction_policy"] == "project_bidirectional"
    for source in snapshot.get("segments", []):
        if source.get("rua") is True or source.get("caminho") is False:
            continue
        if source.get("rua") is not False:
            issues.append({"code": "unverified_walking_subgraph", "segment_id": source.get("id")})
            continue
        a, b = source.get("nodeA"), source.get("nodeB")
        if a not in nodes or b not in nodes:
            issues.append({"code": "unlinked_native_endpoint", "segment_id": source.get("id")})
            continue
        directions = source.get("directions")
        if directions is None:
            if not bidirectional:
                issues.append({"code": "direction_not_verified", "segment_id": source.get("id")})
                continue
            directions = ("forward", "reverse")
            issues.append({"code": "project_bidirectional_convention", "segment_id": source["id"]})
        points = source.get("geometry", {}).get("coordinates", [])
        if "length_m" in source:
            length = source["length_m"]
        elif len(points) >= 2:
            length = sum(_distance(a, b) for a, b in zip(points, points[1:]))
        else:
            issues.append({"code": "length_not_available", "segment_id": source["id"]})
            continue
        edges.append(Edge(source["id"], a, b, length, source, tuple(directions)))
    graph = Graph(nodes, edges, map_id=snapshot["project_id"], revision=snapshot["revision"], issues=issues)
    graph.source_snapshot_sha256 = digest(snapshot)
    return graph
