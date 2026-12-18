"""Validation of the deliberately separate homologation producer contract."""
from __future__ import annotations
import math
import re
from . import CONTRACT
from .config import ConfigurationError, digest
from .features import CONDITIONS


def validate_candidate(candidate):
    package = candidate["package"]
    if package.get("format") != CONTRACT or package.get("schema_version") != 1 or package.get("target") != "homologation" or package.get("stage") != "candidate":
        raise ConfigurationError("Wrong candidate contract/target/stage")
    for provenance in (package["configuration"], package["map"]):
        if not re.fullmatch("[a-f0-9]{64}", provenance.get("sha256", "")):
            raise ConfigurationError("Missing provenance hash")
    if digest(package["configuration"]["effective"]) != package["configuration"]["sha256"]:
        raise ConfigurationError("Effective configuration hash mismatch")
    if digest(candidate["report"]) != package["report_sha256"]:
        raise ConfigurationError("Audit report hash mismatch")
    seen_pairs, seen_routes = set(), set()
    for pair in package["pairs"]:
        if pair["id"] in seen_pairs:
            raise ConfigurationError("Duplicate pair ID")
        seen_pairs.add(pair["id"])
        routes = pair["routes"]
        if len(routes) > min(4, package["configuration"]["distribution"]["max_routes_per_pair"]):
            raise ConfigurationError("Distribution cap exceeded")
        if routes and (pair["recommended_route_id"] != routes[0]["id"] or not routes[0]["is_recommended"]):
            raise ConfigurationError("Original recommendation not preserved first")
        if sum(route["is_recommended"] for route in routes) != int(bool(routes)):
            raise ConfigurationError("Exactly one preserved recommendation required")
        for route in routes:
            if route["id"] in seen_routes:
                raise ConfigurationError("Duplicate route identity")
            seen_routes.add(route["id"])
            if route["origin_id"] != pair["request"]["origin_id"] or route["destination_id"] != pair["request"]["destination_id"]:
                raise ConfigurationError("Route access context mismatch")
            if [step["segment_id"] for step in route["oriented_segments"]] != route["segment_ids"]:
                raise ConfigurationError("Oriented path mismatch")
            for step in route["oriented_segments"]:
                if step["direction"] not in {"forward", "reverse"}:
                    raise ConfigurationError("Invalid traversal direction")
            if not route["segment_ids"]:
                raise ConfigurationError("Empty fabricated route")
            for condition in CONDITIONS:
                feature = route["features"][condition]
                if feature["status"] not in {"present", "absent", "not_verifiable"}:
                    raise ConfigurationError("Invalid registered condition state")
                if feature["status"] == "absent" and (feature["present_segment_ids"] or feature["unknown_segment_ids"]):
                    raise ConfigurationError("Unknown/present cannot assert absence")
                if not feature["evidence"]:
                    raise ConfigurationError("Condition evidence missing")
                expected = "present" if feature["present_segment_ids"] else "not_verifiable" if feature["unknown_segment_ids"] else "absent"
                if feature["status"] != expected:
                    raise ConfigurationError("Registered status inconsistent with known/unknown evidence")
            if not math.isfinite(route["score"]["equivalent_m"]) or route["score"]["equivalent_m"] < 0:
                raise ConfigurationError("Invalid equivalent cost")
            if abs(route["distance_m"]+sum(route["score"]["components"].values())-route["score"]["equivalent_m"]) > 1e-7:
                raise ConfigurationError("Cost components do not explain equivalent total")
            for state in route["approval"].values():
                if state != "not_evaluated":
                    raise ConfigurationError("This producer cannot fabricate approval")
    plan = candidate["preparation_plan"]
    if len(plan) != len(seen_routes) or {r["route_id"] for r in plan} != seen_routes:
        raise ConfigurationError("Preparation must contain exactly the selected routes")
    return True
