"""Synthetic homologation demonstration. Does not open application stores."""
from __future__ import annotations
import argparse
import copy
import json
from pathlib import Path
import sys

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from novo_empacotador.config import configure
from novo_empacotador.model import Edge, Graph, Request
from novo_empacotador.pipeline import build_candidate
from novo_empacotador.contract import validate_candidate
from novo_empacotador.preferences import choose_distributed_routes


def fixture():
    config = {"schema_version": 2, "id": "synthetic-route-choice", "project_id": "synthetic",
              "revision": 1, "support_profile": "visual",
              "alternative_search": {"max_seconds_per_pair": 30},
              "recommendation": {"prefer_continuous_tactile": True, "long_gap_threshold_m": 5.,
              "tie_breaker": "real_length", "penalties": {
                  "decision_junction_m": 10., "short_gap_m": 50., "long_gap_m": 80., "stairway_m": 35.,
                  "unmarked_obstacle_or_step_m": 25., "unknown_warning_obstacle_or_step_m": 15.,
                  "marked_obstacle_or_step_m": 15., "unmarked_ramp_m": 5., "tactile_defect_m": 5.}}}
    nodes, edges = {"synthetic:o", "synthetic:d"}, []
    safe = {"piso_tatil": True, "escada": False, "rampa": False,
            "vehicle_crossing": False, "vehicle_shared_circulation": False, "rua": False}
    # Each tuple is a distinct complete path; no real locations or geometry.
    paths = [
        ("tactile-ramp", [(40, {"rampa": True}), (40, {})]),
        ("short-crossing", [(12, {"piso_tatil": False, "vehicle_crossing": True})]),
        ("single-step", [(20, {}), (2, {"piso_tatil": False, "escada": True, "step_count": 1}), (20, {})]),
        ("shared-vehicles", [(50, {"piso_tatil": False, "vehicle_shared_circulation": True})]),
        ("unknown-stairs", [(30, {"piso_tatil": False, "escada": None, "vehicle_shared_circulation": None})]),
        ("long-no-vehicles", [(95, {"piso_tatil": False})]),
    ]
    for label, pieces in paths:
        previous = "synthetic:o"
        for i, (length, changes) in enumerate(pieces):
            nxt = "synthetic:d" if i == len(pieces)-1 else f"synthetic:{label}:{i}"
            nodes.add(nxt)
            edges.append(Edge(f"synthetic:{label}:segment-{i}", previous, nxt, length, safe | changes))
            previous = nxt
    request = Request("synthetic:origin-access", "synthetic:destination-access", "synthetic:o", "synthetic:d")
    graph = Graph(nodes, edges, map_id="synthetic:route-choice-fixture", revision=1,
                  issues=[{"code": "synthetic_fixture_not_a_physical_map"}])
    return config, graph, request


def example_candidate():
    document, graph, request = fixture()
    candidate = build_candidate(graph, configure(document), [request])
    validate_candidate(candidate)
    pair_id = candidate["package"]["pairs"][0]["id"]
    choices = {
        "default": choose_distributed_routes(candidate["package"], pair_id),
        "avoid_ramps": choose_distributed_routes(candidate["package"], pair_id, {"conditions": {"ramps": "must_avoid"}}),
        "avoid_everything": choose_distributed_routes(candidate["package"], pair_id, {"conditions": {
            "ramps": "must_avoid", "stairs_or_steps": "must_avoid", "vehicles": "must_avoid", "tactile_discontinuity": "must_avoid"}}),
    }
    return candidate, choices


def main():
    parser = argparse.ArgumentParser(description="Synthetic new-packager demonstration; no application DB or production input")
    parser.add_argument("--output", type=Path, required=True, help="New empty output directory")
    args = parser.parse_args()
    output = args.output.resolve()
    if output.exists() and any(output.iterdir()):
        parser.error("Choose a new empty directory; existing outputs are never overwritten")
    output.mkdir(parents=True, exist_ok=True)
    candidate, choices = example_candidate()
    document, graph, request = fixture()
    artifacts = {"route-choice.json": candidate["package"], "report.json": candidate["report"],
                 "preparation-plan.json": candidate["preparation_plan"], "preference-examples.json": choices,
                 "synthetic-inputs.json": {"configuration": document, "request": request.__dict__,
                                          "nodes": sorted(graph.nodes), "edges": [e.__dict__ for e in graph.edges.values()]}}
    for name, value in artifacts.items():
        (output/name).write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8")
    audit = candidate["report"]["pairs"][0]
    print(json.dumps({"output": str(output), "candidates": audit["candidate_count"],
                      "selected": audit["selected_count"], "contract_validation": "PASS",
                      "data_source": "synthetic_only", "audio_synthesized": False,
                      "production_modified": False}, ensure_ascii=False))


if __name__ == "__main__":
    main()
