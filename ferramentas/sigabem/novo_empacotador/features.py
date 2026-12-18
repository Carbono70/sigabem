"""Three-state registered conditions and the evidence used to assert them."""
from __future__ import annotations

CONDITIONS = ("tactile_discontinuity", "stairs_or_steps", "ramps", "vehicles")


def crossing_event_id(edge):
    value = edge.attributes.get("vehicle_crossing_id")
    return value if isinstance(value, str) and value else edge.id


def crossing_increment(edge, previous=None):
    if edge.attributes.get("vehicle_crossing") is not True:
        return 0
    return int(previous is None or previous.attributes.get("vehicle_crossing") is not True or
               crossing_event_id(previous) != crossing_event_id(edge))


def _evidence(edge, field, value):
    return {"segment_id": edge.id, "field": field, "value": value,
            "segment_revision": edge.attributes.get("rev"),
            "source": "registered_map_attribute"}


def _condition(edges, field, invert=False):
    present, unknown, evidence = [], [], []
    for edge in edges:
        value = edge.attributes.get(field)
        evidence.append(_evidence(edge, field, value))
        if type(value) is not bool:
            unknown.append(edge.id)
        elif value != invert:
            present.append(edge.id)
        if field == "piso_tatil" and edge.attributes.get("tatil_interrupcoes") is True:
            if edge.id not in present:
                present.append(edge.id)
            evidence.append(_evidence(edge, "tatil_interrupcoes", True))
    return {"status": "present" if present else "not_verifiable" if unknown else "absent",
            "present_segment_ids": present, "unknown_segment_ids": unknown,
            "evidence": evidence, "absence_scope": "registered_map_only"}


def characterize(graph, path):
    edges = [graph.edges[e] for e in path]
    tactile = _condition(edges, "piso_tatil", invert=True)
    stairs = _condition(edges, "escada")
    ramps = _condition(edges, "rampa")
    crossings = _condition(edges, "vehicle_crossing")
    shared = _condition(edges, "vehicle_shared_circulation")
    stairs["single_step_segment_ids"] = [e.id for e in edges if e.attributes.get("escada") is True and e.attributes.get("step_count") == 1]
    stairs["stairway_segment_ids"] = [e.id for e in edges if e.attributes.get("escada") is True and type(e.attributes.get("step_count")) is int and e.attributes["step_count"] > 1]
    stairs["unknown_step_count_segment_ids"] = [e.id for e in edges if e.attributes.get("escada") is True and e.attributes.get("step_count") is None]
    stairs["evidence"].extend(_evidence(e, "step_count", e.attributes.get("step_count")) for e in edges if e.attributes.get("escada") is True)
    crossings["known_count"] = sum(crossing_increment(e, edges[i-1] if i else None) for i, e in enumerate(edges))
    crossings["physical_event_ids"] = [crossing_event_id(e) for i, e in enumerate(edges)
                                        if crossing_increment(e, edges[i-1] if i else None)]
    crossings["types"] = {e.id: e.attributes.get("vehicle_crossing_type", "unknown") for e in edges if e.attributes.get("vehicle_crossing") is True}
    shared["known_length_m"] = sum(e.length_m for e in edges if e.attributes.get("vehicle_shared_circulation") is True)
    components = (crossings, shared)
    vehicles = {"status": "present" if any(c["status"] == "present" for c in components) else
                          "absent" if all(c["status"] == "absent" for c in components) else "not_verifiable",
                "present_segment_ids": sorted(set().union(*(c["present_segment_ids"] for c in components))),
                "unknown_segment_ids": sorted(set().union(*(c["unknown_segment_ids"] for c in components))),
                "evidence": crossings["evidence"] + shared["evidence"],
                "absence_scope": "registered_map_only", "crossings": crossings, "shared_circulation": shared}
    return {"tactile_discontinuity": tactile, "stairs_or_steps": stairs, "ramps": ramps, "vehicles": vehicles}


def verified_vehicle_vector(features):
    vehicles = features["vehicles"]
    if vehicles["unknown_segment_ids"]:
        return None
    return (vehicles["crossings"]["known_count"], vehicles["shared_circulation"]["known_length_m"])
