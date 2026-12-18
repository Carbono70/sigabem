"""Versioned configuration and lossless migration, without legacy imports."""
from __future__ import annotations

import copy
import hashlib
import json
import math
from pathlib import Path
import tomllib
from dataclasses import dataclass

OBJECTIVES = ("recommended", "tactile_continuity", "no_stairs_or_steps",
              "no_ramps", "lower_vehicle_exposure", "shortest_distance")
COVERAGE = ("tactile_continuity", "no_stairs_or_steps", "lower_vehicle_exposure", "no_ramps")
PENALTIES = {"decision_junction_m", "long_gap_m", "short_gap_m", "stairway_m",
             "unmarked_obstacle_or_step_m", "unknown_warning_obstacle_or_step_m",
             "marked_obstacle_or_step_m", "unmarked_ramp_m", "tactile_defect_m",
             "ramp_short_gap_m", "ramp_long_gap_m", "vehicle_crossing_m",
             "shared_vehicle_m_per_m"}
DEFAULT_CALCULATION = {"direction_policy": "explicit_edges"}
DEFAULT_SEARCH = {"objectives": list(OBJECTIVES), "max_candidates_per_pair": 24,
                  "max_results_per_objective": 4, "max_expansions_per_pair": 50000,
                  "max_seconds_per_pair": 5.0}
DEFAULT_DISTRIBUTION = {"max_routes_per_pair": 4, "coverage_priority": list(COVERAGE),
                        "min_real_length_difference_m": 10.0,
                        "min_non_tactile_difference_m": 10.0,
                        "min_shared_vehicle_difference_m": 5.0}
RECOMMENDATION_KEYS = {"prefer_continuous_tactile", "long_gap_threshold_m", "tie_breaker",
                       "non_tactile_distance_multiplier", "non_tactile_distance_scope", "penalties"}


class ConfigurationError(ValueError):
    pass


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


def digest(value):
    # Preserve the exact canonical JSON bytes without simultaneously retaining
    # a full Unicode serialization and its UTF-8 copy for large real maps.
    encoder = json.JSONEncoder(ensure_ascii=False, sort_keys=True,
                               separators=(",", ":"), allow_nan=False)
    result = hashlib.sha256()
    chunks, length = [], 0
    for chunk in encoder.iterencode(value):
        chunks.append(chunk)
        length += len(chunk)
        if length >= 65536:
            result.update(''.join(chunks).encode('utf-8'))
            chunks, length = [], 0
    if chunks:
        result.update(''.join(chunks).encode('utf-8'))
    return result.hexdigest()


def _number(value, name, minimum=0, integer=False):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ConfigurationError(f"{name}: expected finite number")
    if value < minimum or (integer and not isinstance(value, int)):
        raise ConfigurationError(f"{name}: expected {'integer ' if integer else ''}>= {minimum}")


def migrate(document):
    """Return a new document. Keep every original field; never mutate input."""
    if not isinstance(document, dict):
        raise ConfigurationError('Configuration must be an object')
    source = copy.deepcopy(document)
    if type(source.get("schema_version")) is not int:
        raise ConfigurationError("schema_version must be an integer")
    if source.get("schema_version") == 2:
        return source
    if source.get("schema_version") != 1:
        raise ConfigurationError("Unsupported configuration schema_version")
    old = source.pop("routes", {})
    result = copy.deepcopy(source)
    result["schema_version"] = 2
    result["calculation"] = {"direction_policy": "project_bidirectional"}
    result["alternative_search"] = copy.deepcopy(DEFAULT_SEARCH)
    result["distribution"] = copy.deepcopy(DEFAULT_DISTRIBUTION)
    # Do not silently replace an old limit with a larger one, or truncate >4.
    result["distribution"]["max_routes_per_pair"] = old.get("alternatives_per_pair", 4)
    result["preparation"] = {"allow_metric_guidance": old.get("allow_metric_guidance", True)}
    result["recommendation"] = {k: copy.deepcopy(v) for k, v in old.items()
                                if k not in {"alternatives_per_pair", "allow_metric_guidance"}}
    result["migration"] = {"from_schema_version": 1, "legacy_document": copy.deepcopy(document),
                           "legacy_sha256": digest(document),
                           "notes": ["Legacy bidirectional convention made explicit",
                                     "Search limit and distribution limit are now distinct"]}
    return result


@dataclass(frozen=True)
class Config:
    document: dict
    sha256: str
    rules: tuple
    diagnostics: tuple
    adjustments: dict | None

    @property
    def effective(self):
        return {"configuration": copy.deepcopy(self.document), "resolved_adjustments": copy.deepcopy(self.adjustments)}

    @property
    def recommendation(self):
        return self.document["recommendation"]

    @property
    def search(self):
        return self.document["alternative_search"]

    @property
    def distribution(self):
        return self.document["distribution"]


def configure(document, adjustments=None):
    doc = migrate(document)
    for section in ('origin', 'selection', 'recommendation', 'adjustments', 'sections', 'editorial', 'navigation_texts'):
        if section in doc and not isinstance(doc[section], dict):
            raise ConfigurationError(section + ': expected a table')
    if adjustments is not None and not isinstance(adjustments, dict):
        raise ConfigurationError('Resolved adjustments must be an object')
    diagnostics = []
    from .distance_narration import settings as distance_settings
    distance_settings(doc)
    from .landmark_narration import settings as landmark_settings
    landmark_settings(doc)
    from .concise_landmarks import settings as concise_settings
    concise_settings(doc)
    from .metric_continuity import settings as metric_settings
    metric_settings(doc)
    from .arrival_approach import settings as approach_settings
    approach_settings(doc)
    if 'accesses' in doc:
        from .access_review import validate_settings as validate_accesses
        validate_accesses(doc['accesses'])
    if 'presentation' in doc:
        from .presentation import validate_settings as validate_presentation
        validate_presentation(doc['presentation'])
    if 'sections' in doc:
        from .sectioning import validate_settings
        validate_settings(doc['sections'])
    if 'editorial' in doc or 'navigation_texts' in doc:
        from .scripting import validate_settings as validate_scripting
        validate_scripting(doc)
    if doc.get("support_profile") != "visual":
        raise ConfigurationError("Only support_profile=visual is implemented; no mobility inference")
    if doc.get("origin", {}).get("mode", "manual") != "manual":
        raise ConfigurationError("Localized origin modes are reserved, not implemented")
    if 'selection' in doc:
        selection = doc['selection']
        if selection.get('mode') not in {'explicit','map_defaults'} or selection.get('endpoint_mode','shared') != 'shared':
            raise ConfigurationError('Unsupported selection mode or endpoint roles')
        ids = selection.get('locality_ids', [])
        if not isinstance(ids, list) or any(not isinstance(x,str) or not x for x in ids) or len(set(ids)) != len(ids):
            raise ConfigurationError('Selection needs unique native locality/unit IDs')
        if selection.get('pairs', 'all_directed') not in ('all_directed', 'explicit'):
            raise ConfigurationError('selection.pairs: use all_directed ou explicit')
        pairs = selection.get('explicit_pairs', [])
        if not isinstance(pairs, list) or len(pairs) > 2000:
            raise ConfigurationError('selection.explicit_pairs: informe até 2000 pares de localidades')
        keys = []
        for pair in pairs:
            if not isinstance(pair, dict) or set(pair) != {'origin_id', 'destination_id'} or any(not isinstance(value, str) or not value.strip() for value in pair.values()):
                raise ConfigurationError('Par explícito exige origin_id e destination_id de localidades/unidades')
            key = (pair['origin_id'], pair['destination_id'])
            if key[0] == key[1] or key in keys:
                raise ConfigurationError('Par explícito repetido ou com origem igual ao destino')
            keys.append(key)
        if selection.get('pairs') == 'explicit' and not pairs:
            raise ConfigurationError('selection.pairs=explicit exige explicit_pairs não vazio')
    for key in ("id", "project_id"):
        if not isinstance(doc.get(key), str) or not doc[key].strip():
            raise ConfigurationError(f"{key}: non-empty text required")
    _number(doc.get("revision"), "revision", 1, True)
    for section, defaults in (("calculation", DEFAULT_CALCULATION),
                              ("alternative_search", DEFAULT_SEARCH),
                              ("distribution", DEFAULT_DISTRIBUTION)):
        supplied = doc.setdefault(section, {})
        if not isinstance(supplied, dict) or set(supplied) - set(defaults):
            raise ConfigurationError(f"{section}: unsupported fields")
        doc[section] = {**copy.deepcopy(defaults), **supplied}
    if doc["calculation"]["direction_policy"] not in {"explicit_edges", "project_bidirectional"}:
        raise ConfigurationError("Unknown direction_policy")
    search = doc["alternative_search"]
    objectives = search["objectives"]
    if not isinstance(objectives, list) or any(not isinstance(x, str) for x in objectives) or len(set(objectives)) != len(objectives) or not set(objectives) <= set(OBJECTIVES) or "recommended" not in objectives:
        raise ConfigurationError("objectives: unique supported names, including recommended")
    for key in ("max_candidates_per_pair", "max_results_per_objective", "max_expansions_per_pair"):
        _number(search[key], key, 1, True)
    _number(search["max_seconds_per_pair"], "max_seconds_per_pair", .001)
    dist = doc["distribution"]
    _number(dist["max_routes_per_pair"], "max_routes_per_pair", 1, True)
    if dist["max_routes_per_pair"] > 4:
        raise ConfigurationError("Distribution cap is 4; legacy value retained in migration; review required")
    if not isinstance(dist["coverage_priority"], list) or any(not isinstance(x, str) for x in dist["coverage_priority"]) or set(dist["coverage_priority"]) != set(COVERAGE) or len(dist["coverage_priority"]) != len(COVERAGE):
        raise ConfigurationError("coverage_priority must be a permutation of the four criteria")
    for key in ("min_real_length_difference_m", "min_non_tactile_difference_m", "min_shared_vehicle_difference_m"):
        _number(dist[key], key, .001)
    rec = doc.setdefault("recommendation", {})
    if set(rec) - RECOMMENDATION_KEYS:
        raise ConfigurationError(f"Unsupported recommendation fields: {sorted(set(rec)-RECOMMENDATION_KEYS)}")
    rec.setdefault("prefer_continuous_tactile", True)
    rec.setdefault("long_gap_threshold_m", 5.0)
    rec.setdefault("tie_breaker", "real_length")
    rec.setdefault("non_tactile_distance_multiplier", 1.0)
    rec.setdefault("non_tactile_distance_scope", "all_non_tactile")
    if type(rec["prefer_continuous_tactile"]) is not bool:
        raise ConfigurationError("prefer_continuous_tactile must be boolean")
    _number(rec["long_gap_threshold_m"], "long_gap_threshold_m", .001)
    _number(rec["non_tactile_distance_multiplier"], "non_tactile_distance_multiplier", 1)
    if rec["non_tactile_distance_scope"] not in {"all_non_tactile", "between_tactile_paths"}:
        raise ConfigurationError("Unknown non_tactile_distance_scope")
    if rec["tie_breaker"] not in {"real_length", "fewer_decisions", "lower_penalty", "shorter_non_tactile_length"}:
        raise ConfigurationError("Unknown tie_breaker")
    penalties = rec.setdefault("penalties", {})
    required_penalties = PENALTIES-{"ramp_short_gap_m", "ramp_long_gap_m", "vehicle_crossing_m", "shared_vehicle_m_per_m"}
    if not isinstance(penalties, dict) or not required_penalties <= set(penalties):
        raise ConfigurationError("Complete existing recommendation penalty table required; no silent zero defaults")
    if set(penalties) - PENALTIES:
        raise ConfigurationError(f"Unknown penalties: {sorted(set(penalties)-PENALTIES)}")
    for name, value in penalties.items():
        _number(value, name)
    for prefix in ("", "ramp_"):
        short = penalties.get(prefix+"short_gap_m", penalties.get("short_gap_m", 0))
        long = penalties.get(prefix+"long_gap_m", penalties.get("long_gap_m", 0))
        if long < short:
            raise ConfigurationError("Long gap cost must be >= short gap cost")
    if any(penalties.get("ramp_"+s, penalties.get(s, 0)) < penalties.get(s, 0) for s in ("short_gap_m", "long_gap_m")):
        raise ConfigurationError("Legacy ramp variant cannot reduce a gap cost")
    if "vehicle_crossing_m" not in penalties:
        diagnostics.append({"code": "vehicle_penalty_value_not_selected", "effective_m": 0,
                            "meaning": "Legacy scoring preserved; not a calibrated approval"})
    if "shared_vehicle_m_per_m" not in penalties:
        diagnostics.append({"code": "shared_vehicle_penalty_value_not_selected", "effective_m_per_m": 0})
    reference = doc.get("adjustments")
    if reference and adjustments is None:
        raise ConfigurationError("Referenced adjustments must be resolved, not silently omitted")
    if reference and adjustments.get("revision") != reference.get("revision"):
        raise ConfigurationError("Adjustments revision mismatch")
    rules = copy.deepcopy(doc.get("specific_rules", []))
    entry_ids=set()
    for entry in (adjustments or {}).get("entries", []):
        if not isinstance(entry,dict) or not isinstance(entry.get('id'),str) or not entry['id'] or entry['id'] in entry_ids:raise ConfigurationError('IDs únicos obrigatórios no conjunto de ajustes')
        entry_ids.add(entry['id'])
        if entry.get('kind')=='manual_review_source':
            from .persistent import validate_source
            if adjustments.get('schema_version')!=1 or not isinstance(adjustments.get('id'),str) or not adjustments['id'] or type(adjustments.get('revision')) is not int or adjustments['revision']<1:
                raise ConfigurationError('Fontes manuais exigem conjunto schema_version=1 com id e revisão inteira positiva')
            if not isinstance(reference,dict) or not isinstance(reference.get('file'),str) or not reference['file'] or type(reference.get('revision')) is not int:
                raise ConfigurationError('Fontes manuais exigem vínculo explícito file/revision em adjustments')
            validate_source(entry)
            continue
        if entry.get("kind") != "specific_rule":
            raise ConfigurationError("Unsupported adjustment kind; not silently ignored")
        rules.append({k: v for k, v in entry.items() if k != "kind"})
    ids = set()
    for rule in rules:
        if not isinstance(rule.get("id"), str) or not rule["id"].strip() or rule["id"] in ids:
            raise ConfigurationError("Specific rule IDs must be unique non-empty text")
        ids.add(rule["id"])
        if type(rule.get("enabled", True)) is not bool:
            raise ConfigurationError("Rule enabled must be boolean")
        if not rule.get("enabled", True):
            continue
        if not isinstance(rule.get("reason"), str) or not rule["reason"].strip():
            raise ConfigurationError("Active specific rule requires explicit reason")
        allowed = {"id", "enabled", "name", "map_id", "support_profile", "action", "segment_ids",
                   "segment_id", "directions", "priority", "reason", "expected_step_count",
                   "baseline_map_revision", "enforcement", "endpoint_locality_ids", "endpoint_role",
                   "segment_order", "excluded_segment_ids", "equivalent_adjustment_m"}
        if set(rule)-allowed:
            raise ConfigurationError(f"Unsupported specific rule fields: {sorted(set(rule)-allowed)}")
        if "priority" in rule:
            _number(rule["priority"], "rule priority", 0, True)
            if rule["priority"] > 100:
                raise ConfigurationError("Rule priority must be <=100")
        if "expected_step_count" in rule:
            _number(rule["expected_step_count"], "expected_step_count", 1, True)
        directions = rule.get("directions", ["forward", "reverse"])
        if not isinstance(directions, list) or not directions or len(set(directions)) != len(directions) or not set(directions) <= {"forward", "reverse"}:
            raise ConfigurationError("Invalid rule directions")
        for key in ("segment_ids", "endpoint_locality_ids", "excluded_segment_ids"):
            values = rule.get(key, [])
            if not isinstance(values, list) or any(not isinstance(v, str) or not v for v in values) or len(set(values)) != len(values):
                raise ConfigurationError(f"{key}: unique non-empty native identifiers required")
        if rule.get("action") not in {"prefer_path_via_segments", "adjust_segment_cost"}:
            raise ConfigurationError("Rule action is not implemented; explicit review required")
        if rule["action"] == "adjust_segment_cost":
            if not rule.get("segment_id"):
                raise ConfigurationError("adjust_segment_cost needs singular segment_id")
            value = rule.get("equivalent_adjustment_m")
            if isinstance(value, bool) or not isinstance(value, (float, int)) or not math.isfinite(value):
                raise ConfigurationError("equivalent_adjustment_m must be finite, signed")
        else:
            segs = rule.get("segment_ids", [])
            if not segs or len(set(segs)) != len(segs):
                raise ConfigurationError("Rule segment_ids must be non-empty and unique")
            if rule.get("enforcement", "preferred") not in {"preferred", "required"}:
                raise ConfigurationError("Unknown enforcement")
            if rule.get("segment_order", "any") not in {"any", "listed_toward_endpoint"}:
                raise ConfigurationError("Unknown segment_order")
            if rule.get("endpoint_role", "either") not in {"either", "origin", "destination"}:
                raise ConfigurationError("Unknown endpoint_role")
    effective = {"configuration": doc, "resolved_adjustments": copy.deepcopy(adjustments)}
    return Config(doc, digest(effective), tuple(rules), tuple(diagnostics), copy.deepcopy(adjustments))


def load_config(path):
    path = Path(path).resolve()
    raw = path.read_text(encoding="utf-8-sig")
    document = tomllib.loads(raw)
    adjustments = None
    if document.get("adjustments"):
        target = (path.parent / document["adjustments"]["file"]).resolve()
        if not target.is_relative_to(path.parent):
            raise ConfigurationError("Adjustments file must remain in the configuration library")
        adjustments = tomllib.loads(target.read_text(encoding="utf-8-sig"))
    result = configure(document, adjustments)
    return result
