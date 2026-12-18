"""Isolated immutable map/configuration library and candidate jobs."""
from __future__ import annotations
import copy
import json
import math
import os
import re
import tempfile
import threading
import time
import tomllib
import uuid
from datetime import datetime,timezone
from pathlib import Path
from .config import configure, digest, ConfigurationError
from .json_stream import load as load_json_stream

JSON_STREAM_THRESHOLD = 32*1024*1024
from .contract import validate_candidate
from .model import Request, graph_from_snapshot
from .pipeline import build_candidate
from .preferences import choose_distributed_routes
from .sectioning import prepare_section_draft, BOUNDARIES, METHOD as SECTION_METHOD
from .scripting import prepare_editorial_draft, TEMPLATES, METHOD as EDITORIAL_METHOD
from .actions import prepare_action_plan, validate_action_plan, METHOD as ACTION_METHOD
from .landmark_narration import PHRASES as LANDMARK_PHRASES
from .concise_landmarks import EXAMPLE as CONCISE_FIELDS, COMMENTS as CONCISE_COMMENTS
from .reviewing import materialize_review,normalize_change,edit_key,review_options,METHOD as REVIEW_METHOD
from .reapplication import analyze_reapplication
from .persistent import sources as persistent_sources,update_entry
from .narrative import compose_narrative

EDITABLE = {
    'guidance.metric_continuity.enabled','guidance.metric_continuity.collinear_tolerance_degrees',
    *('guidance.concise_landmarks.'+name for name in CONCISE_FIELDS),
    *('guidance.tactile_gaps.'+key for key in ('enabled','straight_template','turning_template','end_confirmation','resume_confirmation','street_warning','parking_warning','vehicle_warning')),
    'audio.numbers_to_words', 'guidance.distance_scope', 'guidance.distance_rounding.step_m', 'guidance.distance_rounding.threshold_m',
    'guidance.narration_style','sections.strategy','sections.landmarks_per_section',
    *('guidance.landmark_phrases.'+name for name in LANDMARK_PHRASES),
    'accesses.unknown_suitability_policy', 'accesses.choice_policy',
    'presentation.include_section_count', 'presentation.distance_rounding_m',
    *('guidance.missing_information.'+key for key in ('default_action','tactile_paving','floor_material','floor_condition','tactile_condition','obstacles','stairs','ramp','slope_grade','slope_direction','ramp_slope_direction','vehicle_crossing','flood_prone','accessibility','step_count','warning_tactile_paving')),
    'editorial.close_decisions_m','editorial.merge_forward',
    'navigation_texts.allow_general','navigation_texts.variant_policy','navigation_texts.missing_text_policy',
    'editorial.variation.mode','editorial.variation.seed','editorial.variation.avoid_consecutive_repetition',
    'editorial.farewell','editorial.confirmation_reminder.frequency','editorial.confirmation_reminder.variants',
    'editorial.rules',
    *('editorial.templates.'+key for key in TEMPLATES),
    'sections.target_segments', 'sections.min_length_m', 'sections.max_length_m',
    *('sections.boundaries.'+key for key in BOUNDARIES),
    "calculation.direction_policy", "alternative_search.objectives",
    "alternative_search.max_candidates_per_pair", "alternative_search.max_results_per_objective",
    "alternative_search.max_expansions_per_pair", "alternative_search.max_seconds_per_pair",
    "distribution.max_routes_per_pair", "distribution.coverage_priority",
    "distribution.min_real_length_difference_m", "distribution.min_non_tactile_difference_m",
    "distribution.min_shared_vehicle_difference_m", "recommendation.prefer_continuous_tactile",
    "recommendation.long_gap_threshold_m", "recommendation.tie_breaker",
    "recommendation.non_tactile_distance_multiplier", "recommendation.non_tactile_distance_scope",
    "preparation.allow_metric_guidance",
    "selection.mode", "selection.locality_ids", "selection.pairs", "selection.explicit_pairs",
}


class Conflict(ConfigurationError):
    pass


def resolve_selection(snapshot, document):
    selection = document.get('selection')
    if selection is None:
        return None
    localities = {p['id']:p for p in snapshot.get('localities', [])}
    if selection['mode'] == 'map_defaults':
        if not localities:
            raise ConfigurationError('O mapa não contém os padrões nativos de seleção')
        ids = {p['id'] for p in localities.values() if p.get('destination_selection') == 'included' and p.get('review_status') == 'confirmed'}
    else:
        ids = set(selection.get('locality_ids', []))
    if localities:
        missing = ids-set(localities)
        if missing:
            raise ConfigurationError('Seleção contém localidades/unidades ausentes nesta revisão: '+', '.join(sorted(missing)))
        groups = [p for p in ids if localities[p].get('unit_selection_required') is True]
        if groups:
            raise ConfigurationError('Selecione explicitamente as unidades destes grupos, sem expansão automática: '+', '.join(groups))
    return ids


def _inline_comment(line):
    quote = None
    escaped = False
    for i, char in enumerate(line):
        if escaped:
            escaped = False
        elif char == "\\" and quote == '"':
            escaped = True
        elif quote:
            if char == quote:
                quote = None
        elif char in "\"'":
            quote = char
        elif char == "#":
            return " " + line[i:]
    return ""


def toml_literal(value):
    """Encode inline TOML values; JSON object colons are not TOML syntax."""
    if isinstance(value, list):
        return '['+', '.join(toml_literal(item) for item in value)+']'
    if isinstance(value, dict):
        if any(not isinstance(key, str) for key in value):
            raise ConfigurationError('Chaves TOML devem ser textuais')
        return '{ '+', '.join(json.dumps(key, ensure_ascii=False)+' = '+toml_literal(item) for key, item in value.items())+' }'
    if not isinstance(value, (str, int, float, bool)) or isinstance(value, float) and not math.isfinite(value):
        raise ConfigurationError('Valor não representável no TOML')
    return json.dumps(value, ensure_ascii=False, allow_nan=False)


def set_toml(text, section, key, value, comments=()):
    if not isinstance(value, (str, int, float, bool, list)) or (isinstance(value, float) and not math.isfinite(value)):
        raise ConfigurationError("Valor não representável no TOML")
    encoded = toml_literal(value)
    explanation = ['# '+line for line in comments if '# '+line not in text]
    lines = text.splitlines()
    current = ""
    start = 0 if not section else None
    end = len(lines)
    for i, line in enumerate(lines):
        stripped = line.strip()
        if stripped.startswith("["):
            if start is not None and current == section:
                end = i
                break
            current = stripped.strip("[]")
            if current == section:
                start = i+1
        elif current == section and re.match(r"^\s*"+re.escape(key)+r"\s*=", line):
            # A value may be a multiline array/string. Replace the complete
            # assignment, not only its first line; retain explanatory comments.
            stop=i+1
            while True:
                try:
                    tomllib.loads('\n'.join(lines[i:stop]))
                    break
                except tomllib.TOMLDecodeError:
                    stop+=1
                    if stop>len(lines):raise ConfigurationError('Atribuição TOML incompleta')
            comments=[_inline_comment(x).strip() for x in lines[i+1:stop] if _inline_comment(x)]
            lines[i:stop]=explanation+comments+[key + " = " + encoded + _inline_comment(line)]
            return "\n".join(lines)+"\n"
    if start is None:
        lines.extend(["", f"[{section}]", *explanation, key+" = "+encoded])
    else:
        lines[end:end] = [*explanation, key+" = "+encoded]
    return "\n".join(lines)+"\n"


class Workspace:
    def __init__(self, root):
        self.root = Path(root).resolve()
        for kind in ("maps", "configurations", "candidates", "preparations", "editorials", "action_plans", "action_reviews", "reapplications", "generations", "cut_reviews", "narratives", "inspections", "inspection_reviews", "inspection_comparisons", "dossiers", "consumer_runs", "adaptations", "package_preparations", "package_series", "media_sets", "guidance_reviews", "editorial_reviews", "configuration_migrations", "package_reviews", "release_candidates", "release_approvals", "release_checks"):
            (self.root/kind).mkdir(parents=True, exist_ok=True)
        self.lock = threading.RLock()
        self.jobs = {}
        from .consumer_testing import ConsumerTests
        self.consumer_tests = ConsumerTests(self)
        from .release_testing import ReleaseTests
        self.release_tests = ReleaseTests(self)

    def _path(self, kind, key):
        if kind not in {"maps", "configurations", "candidates", "preparations", "editorials", "action_plans", "action_reviews", "reapplications", "generations", "cut_reviews", "narratives", "inspections", "inspection_reviews", "inspection_comparisons", "dossiers", "consumer_runs", "adaptations", "package_preparations", "package_series", "media_sets", "guidance_reviews", "editorial_reviews", "configuration_migrations", "package_reviews", "release_candidates", "release_approvals", "release_checks"} or not re.fullmatch(r"[a-f0-9]{32,64}(?:-r\d+)?", key):
            raise ConfigurationError("Identificador inválido")
        path = self.root/kind/(key+".json")
        if not path.resolve().is_relative_to(self.root):
            raise ConfigurationError("Arquivo fora da biblioteca")
        return path

    def read(self, kind, key):
        with self.lock:
            try:
                path = self._path(kind, key)
                if path.stat().st_size > JSON_STREAM_THRESHOLD:
                    with path.open('r', encoding='utf-8') as stream:
                        return load_json_stream(stream)
                return json.loads(path.read_text(encoding="utf-8"))
            except FileNotFoundError as exc:
                raise ConfigurationError("Versão não encontrada") from exc

    def _write(self, kind, key, record):
        path = self._path(kind, key)
        with self.lock:
            if path.exists():
                old = self.read(kind, key)
                if digest(old) != digest(record):
                    raise Conflict("Essa identidade/revisão já existe com conteúdo diferente")
                return old
            # Stream into an unpublished temporary file; large candidates must
            # not require another full Unicode serialization in memory.
            # Invalid JSON and failed writes are cleaned up before publication.
            temporary = None
            try:
                with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', newline='\n',
                        dir=path.parent, prefix='.'+key+'.', suffix='.tmp', delete=False) as stream:
                    temporary = Path(stream.name)
                    json.dump(record, stream, ensure_ascii=False, indent=2, allow_nan=False)
                    stream.flush()
                    os.fsync(stream.fileno())
                try:
                    # A hard link publishes the completed file without ever
                    # replacing an existing revision, even across Workspace locks.
                    # Unsupported filesystems fail closed; no unsafe fallback.
                    os.link(temporary, path)
                except FileExistsError:
                    old = self.read(kind, key)
                    if digest(old) != digest(record):
                        raise Conflict('Essa identidade/revisão já existe com conteúdo diferente')
                    return old
            finally:
                if temporary is not None:
                    try:
                        temporary.unlink(missing_ok=True)
                    except OSError:
                        # An orphan .tmp is ignored by the catalogue. Do not
                        # misreport a committed revision as failed after cleanup.
                        pass
        return record

    def catalogue(self, kinds=None):
        selected_kinds=("maps","configurations","candidates") if kinds is None else tuple(kinds)
        if any(kind not in ("maps","configurations","candidates") for kind in selected_kinds):raise ConfigurationError("Catálogo inválido")
        result = {"maps": [], "configurations": [], "candidates": [], "issues": []}
        with self.lock:
            for kind in selected_kinds:
                for path in sorted((self.root/kind).glob("*.json")):
                    try:
                        record = self.read(kind, path.stem)
                        if (not isinstance(record, dict) or record.get('key') != path.stem
                            or not isinstance(record.get('id'), str) or not record['id']
                            or type(record.get('revision')) is not int or record['revision'] < 0
                            or not isinstance(record.get('sha256'), str)
                            or not re.fullmatch('[a-f0-9]{64}', record['sha256'])):
                            raise ConfigurationError('Registro da biblioteca inválido')
                        result[kind].append({k: record.get(k) for k in ("key", "id", "revision", "name", "sha256", "change_note")})
                    except (ValueError, OSError):
                        result["issues"].append({"file": path.name, "issue": "library_record_requires_review"})
        return result

    def import_configuration(self, text, adjustments_text=None):
        document = tomllib.loads(text)
        adjustments = tomllib.loads(adjustments_text) if adjustments_text else None
        config = configure(document, adjustments)
        if document["schema_version"] != 2:
            raise ConfigurationError("Importe o exemplo v3/formato2. A migração anterior permanece disponível na API, sem apagar o arquivo original.")
        key = digest(document["id"])[:32]+f"-r{document['revision']}"
        record = {"key": key, "id": document["id"], "revision": document["revision"],
                  "name": document.get("name", document["id"]), "change_note": document.get("change_note", ""),
                  "sha256": config.sha256, "toml": text, "adjustments_toml": adjustments_text,
                  "source_sha256": digest({"toml": text, "adjustments_toml": adjustments_text}),
                  "document": copy.deepcopy(config.document)}
        with self.lock:
            if adjustments and adjustments.get('id') is not None:
                for row in self.catalogue(kinds=('configurations',))['configurations']:
                    old=self.read('configurations',row['key']).get('adjustments_toml')
                    if not old:continue
                    parsed=tomllib.loads(old)
                    if (parsed.get('id'),parsed.get('revision'))==(adjustments.get('id'),adjustments.get('revision')) and old.replace('\r\n','\n')!=adjustments_text.replace('\r\n','\n'):
                        raise Conflict('Essa identidade/revisão do conjunto de ajustes já tem outro conteúdo; crie nova revisão.')
            return self._write("configurations", key, record)

    def prepare_configuration_migration(self,source_toml,adjustments_toml=None,target_id=None,target_revision=None):
        from .configuration_migration import proposal
        body=proposal(source_toml,adjustments_toml,target_id,target_revision);key=digest(body)
        return self._write('configuration_migrations',key,{'key':key,'sha256':digest(body),'proposal':body})

    def configuration_migration(self,key):
        from .configuration_migration import proposal
        record=self.read('configuration_migrations',key);body=record['proposal']
        expected=proposal(body['source_toml'],body['adjustments_toml'],body['target_id'],body['target_revision'])
        if record!={'key':digest(expected),'sha256':digest(expected),'proposal':expected} or key!=record['key']:raise ConfigurationError('Proposta de migração difere da fonte ou da conversão registrada')
        return record

    def accept_configuration_migration(self,key):
        record=self.configuration_migration(key);body=record['proposal']
        if body['status']!='ready_for_review':raise ConfigurationError('Resolva os problemas da migração antes de importar')
        imported=self.import_configuration(body['converted_toml'],body['adjustments_toml'])
        if imported['sha256']!=body['configuration_sha256']:raise ConfigurationError('Configuração importada diverge da proposta revisada')
        return {'migration_key':key,'migration_sha256':record['sha256'],'configuration':imported,'approval_granted':False,'original_modified':False}

    def configuration(self, key):
        record = self.read("configurations", key)
        document = tomllib.loads(record["toml"])
        adjustments = tomllib.loads(record["adjustments_toml"]) if record.get("adjustments_toml") else None
        config = configure(document, adjustments)
        if config.sha256 != record["sha256"]:
            raise ConfigurationError("Conteúdo da configuração difere do hash salvo")
        if record.get("source_sha256") and record["source_sha256"] != digest({"toml":record["toml"],"adjustments_toml":record.get("adjustments_toml")}):
            raise ConfigurationError("Arquivo TOML difere da revisão salva")
        if record["id"] != config.document["id"] or record["revision"] != config.document["revision"]:
            raise ConfigurationError("Identidade/revisão difere do conteúdo TOML")
        record["document"] = copy.deepcopy(config.document)
        record['manual_sources']=persistent_sources(config.adjustments,False)
        return record, config

    def revise_configuration(self, base_key, changes, reason):
        if not isinstance(reason, str) or not reason.strip():
            raise ConfigurationError("Explique a alteração desta revisão")
        if not isinstance(changes, dict):
            raise ConfigurationError("Alterações devem ser um objeto")
        from .config import PENALTIES
        allowed = EDITABLE | {"recommendation.penalties."+p for p in PENALTIES}
        if not set(changes) <= allowed:
            raise ConfigurationError("Campo não editável por este formulário")
        for path,value in changes.items():
            if path=='audio.numbers_to_words' and type(value) is not bool:raise ConfigurationError('audio.numbers_to_words deve ser booleano')
            if path.startswith('guidance.missing_information.') and value not in ('report_only','require_review','require_resolution'):raise ConfigurationError('Política de ausência: report_only, require_review ou require_resolution')
        with self.lock:
            base, _ = self.configuration(base_key)
            revisions = [r["revision"] for r in self.catalogue(kinds=("configurations",))["configurations"] if r["id"] == base["id"]]
            if base["revision"] != max(revisions):
                raise Conflict("Há uma revisão mais recente. Carregue-a antes de salvar.")
            text = base["toml"]
            for path, value in changes.items():
                section, key = path.rsplit(".", 1)
                if path=='editorial.rules':
                    # Replace array-of-table syntax by an equivalent inline list;
                    # keep explanatory comments and every unrelated section.
                    lines=[];inside=False
                    for line in text.splitlines():
                        stripped=line.strip()
                        if stripped=='[[editorial.rules]]':inside=True;continue
                        if stripped.startswith('['):inside=False
                        if not inside or stripped.startswith('#') or not stripped:lines.append(line)
                    text='\n'.join(lines)+'\n'
                if value is None and path in {"recommendation.penalties.vehicle_crossing_m", "recommendation.penalties.shared_vehicle_m_per_m"}:
                    current = ""
                    lines = text.splitlines()
                    for i, line in enumerate(lines):
                        if line.strip().startswith("["):
                            current = line.strip().strip("[]")
                        elif current == section and re.match(r"^\s*"+re.escape(key)+r"\s*=", line):
                            lines[i] = "# "+line+" # Valor removido nesta revisão; requer calibração."
                    text = "\n".join(lines)+"\n"
                else:
                    pair_comments = {
                        'guidance.narration_style': ('landmark_sections compõe frases por referências nativas e confirmação de chegada.', 'segment_actions preserva a composição histórica por ação. O modo por referências exige sections.strategy=landmarks.'),
                        'sections.strategy': ('landmarks divide por bifurcações táteis, mudanças de piso, rampas e destino.', 'segment_targets mantém as metas antigas de quantidade de segmentos. Limites obrigatórios de risco continuam valendo.'),
                        'sections.landmarks_per_section': ('Referências por trecho: inteiro de 1 a 3.', 'O primeiro trecho termina na primeira referência. Depois podem ser agrupadas referências, sem cruzar cortes obrigatórios.'),
                        'guidance.distance_scope': ('Escopo da distância narrada: non_tactile_only para deslocamentos sem piso tátil.', 'all_movements preserva apenas a reprodução das configurações históricas. Não altera medidas ou cálculo dos trajetos.'),
                        'editorial.templates.tactile_follow': ('Frase reutilizável para seguir o piso tátil, sem variável de distância.', 'Não cria marcos, bifurcações ou aprovação de campo.'),
                        'guidance.distance_rounding.step_m': ('Arredondamento nas instruções; inteiro válido: 1, 3 ou 5 metros.', 'Aplica-se a partir de threshold_m. Abaixo dele, arredonda em 1 m; abaixo de 1 m, informa menos de um metro.'),
                        'guidance.distance_rounding.threshold_m': ('Limite em metros, inteiro entre 2*step_m e 100. Decisão atual: 10.', 'Só muda a distância falada; preserva medida, geometria e pontuação reais.'),
                        'editorial.templates.tactile_distance': ('Variantes para movimento em piso tátil; cada uma exige {distance}.', 'São textos configuráveis, não marcos físicos ou aprovação de campo.'),
                        'editorial.templates.turn_after_distance': ('Variantes para direção após um movimento narrado do mesmo trecho; exige {action}.', 'A âncora é o fim do deslocamento indicado; não inventa bifurcação ou sinalização.'),
                        'editorial.templates.turn_at_section_start': ('Variantes de direção no início do trecho após o checkpoint anterior; exige {action}.', 'Não funde comandos através da confirmação nem resolve uma referência de chegada pendente.'),
                        'selection.pairs': ('selection.pairs: texto enumerado. Valores válidos:',
                            '"all_directed" = todas as combinações dirigidas elegíveis de localidades distintas;',
                            '"explicit" = somente os pares de localidades/unidades em explicit_pairs.',
                            'Cada par expande os acessos nativos elegíveis; A -> B não implica B -> A.'),
                        'selection.explicit_pairs': ('selection.explicit_pairs: lista de até 2000 registros, usada quando pairs="explicit".',
                            'Cada registro: { origin_id = "ID localidade/unidade", destination_id = "ID localidade/unidade" }.',
                            'Não usar IDs de portas/segmentos. Sem pares repetidos ou origem igual ao destino.',
                            'No modo all_directed, a lista é preservada e fica inativa; a expansão também deve caber em 2000 pares.')}
                    comments=pair_comments.get(path, ())
                    if path.startswith('guidance.metric_continuity.'):
                        from .metric_continuity import COMMENTS
                        comments=COMMENTS.get(key,())
                    if path.startswith('guidance.concise_landmarks.'):
                        comments=CONCISE_COMMENTS.get(key,('Texto explícito de redação concisa; sem variáveis.' if key!='last_junction_turn' else 'Variáveis obrigatórias: {action}, {until}. Apenas na última bifurcação antes do destino.',))
                    if path.startswith('guidance.landmark_phrases.'):
                        variables=', '.join('{'+v+'}' for v in sorted(LANDMARK_PHRASES[key])) or 'nenhuma'
                        comments=('Frase da composição por referências; variáveis obrigatórias: '+variables+'.', 'Texto explícito desta configuração congelada, sem fallback oculto, aprovação física ou síntese automática.')
                    if path=='accesses.unknown_suitability_policy':
                        from .access_review import COMMENTS
                        comments=COMMENTS
                    if path=='accesses.choice_policy':
                        from .access_choices import COMMENTS
                        comments=COMMENTS
                    if section=='presentation':
                        from .presentation import COMMENTS
                        comments=COMMENTS[key]
                    if path.startswith('guidance.missing_information.'):
                        comments=(path+': valores válidos e significado:', 'report_only: registrar ausência; require_review: exigir avaliação/justificativa;', 'require_resolution: exigir preenchimento antes da aprovação. Não altera o Mapa.')
                    text = set_toml(text, section, key, value, comments)
            text = set_toml(text, "", "revision", base["revision"]+1)
            text = set_toml(text, "", "change_note", reason.strip())
            return self.import_configuration(text, base.get("adjustments_toml"))

    def import_map(self, snapshot):
        if not isinstance(snapshot, dict) or not all(k in snapshot for k in ("project_id", "revision", "nodes", "segments", "pois")):
            raise ConfigurationError("O snapshot precisa de project_id, revision, nodes, segments e pois")
        if not isinstance(snapshot["project_id"], str) or not snapshot["project_id"] or type(snapshot["revision"]) is not int or snapshot["revision"] < 0:
            raise ConfigurationError("Identidade/revisão do mapa inválida")
        if not isinstance(snapshot["nodes"], dict) or not isinstance(snapshot["segments"], list) or not isinstance(snapshot["pois"], list):
            raise ConfigurationError("Estrutura do snapshot inválida")
        if any(not isinstance(item, dict) for item in snapshot['pois'] + snapshot['segments']):
            raise ConfigurationError('Cada acesso e segmento do snapshot deve ser um objeto')
        poi_ids = [p.get("id") for p in snapshot["pois"]]
        if any(not isinstance(p, str) or not p for p in poi_ids) or len(set(poi_ids)) != len(poi_ids):
            raise ConfigurationError("IDs de acessos precisam ser únicos")
        key = digest(snapshot["project_id"])[:32]+f"-r{snapshot['revision']}"
        record = {"key": key, "id": snapshot["project_id"], "revision": snapshot["revision"],
                  "name": snapshot.get("project_name", snapshot["project_id"]),
                  "sha256": digest(snapshot), "snapshot": copy.deepcopy(snapshot)}
        return self._write("maps", key, record)

    def _requests(self, snapshot, config, pairs):
        if not isinstance(pairs, list) or not pairs or len(pairs) > 2000:
            raise ConfigurationError("Selecione entre 1 e 2000 pares de acessos")
        points = {p["id"]: p for p in snapshot["pois"]}
        scoped_rules = any(r.get("enabled", True) and r.get("endpoint_locality_ids") for r in config.rules)
        selected_ids = resolve_selection(snapshot, config.document)
        requests = []
        for pair in pairs:
            if not isinstance(pair, dict) or any(not isinstance(pair.get(role+'_id'), str) or not pair[role+'_id'] for role in ('origin', 'destination')):
                raise ConfigurationError('Cada par deve informar origin_id e destination_id textuais')
            if any(pair.get(role+'_locality_id') is not None and not isinstance(pair[role+'_locality_id'], str) for role in ('origin', 'destination')):
                raise ConfigurationError('IDs de localidades do par devem ser textuais')
            if pair.get("origin_id") not in points or pair.get("destination_id") not in points:
                raise ConfigurationError("Acesso não pertence ao mapa selecionado")
            a, b = points[pair["origin_id"]], points[pair["destination_id"]]
            if a.get("active") is False or a.get("origin") is False or b.get("active") is False or b.get("destination") is False:
                raise ConfigurationError("O acesso está desativado ou não permite o papel de origem/destino escolhido")
            contexts = []
            for role, point in (('origin',a), ('destination',b)):
                if point.get("source_node_id") not in snapshot["nodes"]:
                    raise ConfigurationError("Acesso sem vínculo nativo ao grafo; corrija no Editor")
                if point.get('access_availability') == 'unavailable':
                    raise ConfigurationError('O acesso está cadastrado como fisicamente indisponível')
                served = set(point.get('served_locality_ids', []))
                if point.get('locality_id'):
                    served.add(point['locality_id'])
                chosen = pair.get(role+'_locality_id')
                eligible = served if selected_ids is None else served & selected_ids
                if chosen is not None and (chosen not in served or chosen not in eligible):
                    raise ConfigurationError('Localidade escolhida não tem atendimento nativo elegível por esse acesso')
                if chosen is None and len(eligible) == 1:
                    chosen = next(iter(eligible))
                elif chosen is None and len(eligible) > 1:
                    raise ConfigurationError('Escolha a localidade/unidade atendida; o acesso atende mais de uma')
                if scoped_rules and not chosen:
                    raise ConfigurationError("O snapshot precisa da locality_id dos acessos para aplicar os ajustes de localidade sem inferência")
                if selected_ids is not None and chosen not in selected_ids:
                    raise ConfigurationError("O acesso não pertence à seleção explícita de localidades/unidades desta configuração")
                contexts.append(chosen or '')
            if a['id'] == b['id'] and contexts[0] == contexts[1]:
                raise ConfigurationError('Origem e destino devem ser distintos')
            requests.append(Request(a["id"], b["id"], a["source_node_id"], b["source_node_id"],
                                    *contexts))
        if len({r.key for r in requests}) != len(requests):
            raise ConfigurationError("Par duplicado")
        return requests

    def preview_configured_pairs(self, map_key, configuration_key):
        from .pair_generation import plan_pairs
        mapped = self.read('maps', map_key)
        if digest(mapped['snapshot']) != mapped['sha256']:
            raise ConfigurationError('Snapshot difere do hash salvo')
        record, config = self.configuration(configuration_key)
        snapshot = mapped['snapshot']
        plan = plan_pairs(snapshot, config.document, resolve_selection(snapshot, config.document))
        if plan['ready']:
            try: self._requests(snapshot, config, plan['pairs'])
            except ConfigurationError as error:
                plan['issues'].append({'code': 'invalid_native_pair_context', 'detail': str(error)})
                plan['ready'] = False
        body = {'format': 'sigabem.configured-pairs/1', 'map_key': map_key,
            'map_sha256': mapped['sha256'], 'configuration_key': configuration_key,
            'configuration_sha256': record['sha256'], **plan}
        return {'key': digest(body), **body}

    def start_configured(self, map_key, configuration_key, expected_plan_key):
        plan = self.preview_configured_pairs(map_key, configuration_key)
        if not isinstance(expected_plan_key, str) or plan['key'] != expected_plan_key:
            raise Conflict('A prévia de pares mudou; confira novamente antes de gerar')
        if not plan['ready']:
            raise ConfigurationError('Resolva as pendências da seleção de pares antes de gerar')
        return self.start(map_key, configuration_key, plan['pairs'])

    def start(self, map_key, configuration_key, pairs):
        map_record = self.read("maps", map_key)
        if digest(map_record["snapshot"]) != map_record["sha256"]:
            raise ConfigurationError("Snapshot difere do hash salvo")
        _, config = self.configuration(configuration_key)
        self._check_persistent_sources(config)
        requests = self._requests(map_record["snapshot"], config, pairs)
        graph = graph_from_snapshot(map_record["snapshot"], config)
        key = uuid.uuid4().hex
        job = {"key": key, "status": "queued", "completed": 0, "total": len(requests),
               "error": None, "cancel": threading.Event(), "candidate_key": None,'phase':'routes'}
        with self.lock:
            if any(j["status"] in {"queued", "running"} for j in self.jobs.values()):
                raise Conflict("Já existe uma geração em andamento nesta biblioteca")
            self.jobs[key] = job
        thread = threading.Thread(target=self._generate, args=(job, graph, config, requests), daemon=True)
        thread.start()
        return self.job(key)

    def _generate(self, job, graph, config, requests):
        class Cancelled(Exception):
            pass
        def clock():
            if job["cancel"].is_set():
                raise Cancelled()
            return time.monotonic()
        try:
            job["status"] = "running"
            combined = None
            for request in requests:
                clock()
                part = build_candidate(graph, config, [request], clock=clock)
                if combined is None:
                    combined = part
                else:
                    combined["package"]["pairs"].extend(part["package"]["pairs"])
                    combined["report"]["pairs"].extend(part["report"]["pairs"])
                    combined["preparation_plan"].extend(part["preparation_plan"])
                with self.lock:
                    job["completed"] += 1
            clock()
            combined["package"]["report_sha256"] = digest(combined["report"])
            validate_candidate(combined)
            record = {"key": job["key"], "id": job["key"], "revision": 1,
                      "name": "Candidato para homologação", "sha256": digest(combined), "candidate": combined}
            with self.lock:
                clock()
                job['phase']='persistent_adjustments' if persistent_sources(config.adjustments) else 'finalizing'
                self._write("candidates", job["key"], record)
                job['candidate_key']=job['key']
            result=self._generate_persistent(job['key'],config)
            manifest={'format':'sigabem.generation/1','candidate_key':job['key'],'candidate_sha256':record['sha256'],
                      'configuration_sha256':config.sha256,**result,'audio_synthesized':False,'publication_performed':False}
            self._write('generations',job['key'],{'key':job['key'],'sha256':digest(manifest),'generation':manifest})
            job['status']='completed';job['phase']='completed'
        except Cancelled:
            job["status"] = "cancelled"
        except Exception as exc:
            error = str(exc)
            if job['candidate_key']:
                manifest={'format':'sigabem.generation/1','candidate_key':job['key'],'candidate_sha256':record['sha256'],
                          'configuration_sha256':config.sha256,'status':'failed','phase':job['phase'],'error':str(exc),
                          'audio_synthesized':False,'publication_performed':False}
                try:
                    self._write('generations',job['key'],{'key':job['key'],'sha256':digest(manifest),'generation':manifest})
                except (OSError, ConfigurationError) as manifest_error:
                    error += '; Não foi possível salvar o relatório de falha: '+str(manifest_error)
            # Readers must not observe a terminal job before its failure evidence
            # has been published (or the inability to save it has been recorded).
            with self.lock:
                job['error'] = error
                job['status'] = 'failed'

    def job(self, key):
        with self.lock:
            if key not in self.jobs:
                raise ConfigurationError("Geração não encontrada nesta sessão")
            return {k: v for k, v in self.jobs[key].items() if k != "cancel"}

    def cancel(self, key):
        with self.lock:
            if key not in self.jobs:
                raise ConfigurationError("Geração não encontrada")
            if self.jobs[key].get('phase')!='routes':raise Conflict('A geração já está consolidando os artefatos; aguarde a conclusão.')
            self.jobs[key]["cancel"].set()
        return self.job(key)

    def candidate(self, key):
        record = self.read("candidates", key)
        if digest(record["candidate"]) != record["sha256"]:
            raise ConfigurationError("Candidato difere do hash salvo")
        validate_candidate(record["candidate"])
        return record["candidate"]

    def choose(self, key, pair_id, persistent=None, temporary=None):
        return choose_distributed_routes(self.candidate(key)["package"], pair_id, persistent, temporary)

    def access_suitability(self, candidate_key):
        from .access_review import audit
        candidate=self.candidate(candidate_key)
        body=audit(self._plan_snapshot({'map':candidate['package']['map']}),candidate)
        return {'key':digest(body),'candidate_key':candidate_key,'sha256':digest(body),'report':body}

    def access_choices(self, candidate_key):
        from .access_choices import compare
        candidate=self.candidate(candidate_key)
        body=compare(self._plan_snapshot({'map':candidate['package']['map']}),candidate)
        return {'key':digest(body),'candidate_key':candidate_key,'sha256':digest(body),'plan':body}

    def _adaptation_record(self, narrative_key, method_version='adaptation/4'):
        from .adaptation import adapt
        story, base, candidate, plan = self._narrative_sources(narrative_key)
        if method_version is None:
            method_version='adaptation/9' if story['narrative'].get('method_version') in ('narrative/7','narrative/8') else 'adaptation/6' if story['narrative'].get('method_version')=='narrative/6' else 'adaptation/5' if story['narrative'].get('departure_handoffs') else 'adaptation/4'
        # adapt recomposes the exact narrative and rejects any difference.
        body = adapt(candidate, plan, story['narrative'], self._plan_snapshot(plan), method_version=method_version)
        key = digest({'narrative_key': narrative_key, 'adaptation': body})
        return {'key': key, 'narrative_key': narrative_key, 'candidate_key': base['candidate_key'],
            'base_plan_key': base['key'], 'review_key': story['review_key'], 'sha256': digest(body), 'adaptation': body}

    def prepare_adaptation(self, narrative_key):
        record = self._adaptation_record(narrative_key,None)
        return self._write('adaptations', record['key'], record)

    def adaptation(self, key):
        record = self.read('adaptations', key)
        expected = self._adaptation_record(record['narrative_key'], record['adaptation']['method_version'])
        if record != expected or record['key'] != key:
            raise ConfigurationError('Adaptação difere das fontes narrativas congeladas')
        return record

    def editorial_review(self,key):
        from .editorial_review import compose
        record=self.read('editorial_reviews',key);body=record['review'];adaptation=self.adaptation(body['adaptation_key'])
        revision=body['revision'];prefix=digest(adaptation['key'])
        if type(revision) is not int or not 1<=revision<=10000 or key!=prefix+'-r'+str(revision):raise ConfigurationError('Identidade da revisão editorial inválida')
        previous=None
        for number in range(1,revision+1):
            current=self.read('editorial_reviews',prefix+'-r'+str(number));value=current['review']
            changes=[{k:v for k,v in c.items() if k!='source_sha256'} for c in value['changes']]
            expected=compose(adaptation,previous,changes,value['actor'],value['reason'],value['created_at'])
            if current!=expected:raise ConfigurationError('Revisão editorial difere das fontes ou do histórico')
            previous=current
        return record

    def editorial_review_context(self,adaptation_key,offset=0,limit=50):
        from .editorial_review import inventory,summary
        if type(offset) is not int or offset<0 or type(limit) is not int or not 1<=limit<=100:raise ConfigurationError('Página editorial inválida')
        adaptation=self.adaptation(adaptation_key);items=inventory(adaptation['adaptation']);prefix=digest(adaptation_key)
        numbers=[int(p.stem[len(prefix)+2:]) for p in (self.root/'editorial_reviews').glob(prefix+'-r*.json') if p.stem[len(prefix)+2:].isdigit()]
        latest=self.editorial_review(prefix+'-r'+str(max(numbers))) if numbers else None
        decisions={d['item_id']:d for d in latest['review']['decisions']} if latest else {}
        return {'adaptation_key':adaptation_key,'revision':latest['revision'] if latest else 0,'latest':latest,'offset':offset,'limit':limit,'total':len(items),
            'items':[{**i,'decision':copy.deepcopy(decisions.get(i['id']))} for i in items[offset:offset+limit]],'summary':summary(items,decisions)}

    def save_editorial_review(self,adaptation_key,expected_revision,changes,actor,reason):
        from .editorial_review import compose
        if type(expected_revision) is not int or not 0<=expected_revision<10000:raise ConfigurationError('Revisão editorial esperada inválida')
        with self.lock:
            context=self.editorial_review_context(adaptation_key,0,1)
            if context['revision']!=expected_revision:raise Conflict('A revisão editorial mudou. Recarregue antes de salvar.')
            record=compose(self.adaptation(adaptation_key),context['latest'],changes,actor,reason,datetime.now(timezone.utc).isoformat())
            return self._write('editorial_reviews',record['key'],record)

    def _guidance_sources(self, adaptation_key):
        record=self.adaptation(adaptation_key)
        snapshot=self._plan_snapshot(self.action_plan(record['base_plan_key'])['action_plan'])
        return record,snapshot

    def guidance_review(self, key):
        from .guidance_review import materialize
        record=self.read('guidance_reviews',key);body=record['review']
        adaptation,snapshot=self._guidance_sources(body['adaptation_key'])
        revision=body['revision'];prefix=digest(adaptation['key'])
        if type(revision) is not int or not 1<=revision<=10000 or key!=prefix+'-r'+str(revision):raise ConfigurationError('Identidade da revisão de transições inválida')
        previous=None
        for number in range(1,revision+1):
            current_key=prefix+'-r'+str(number);current=self.read('guidance_reviews',current_key);value=current['review']
            expected=materialize(snapshot,adaptation,value['selections'],number,value['actor'],value['reason'],value['created_at'],previous)
            if current!={'key':current_key,'sha256':digest(expected),'review':expected}:raise ConfigurationError('Revisão de transições difere das fontes ou do histórico')
            previous=current_key
        return record

    def guidance_review_context(self, adaptation_key):
        from .guidance_review import options
        adaptation,snapshot=self._guidance_sources(adaptation_key);prefix=digest(adaptation_key)
        numbers=[]
        for path in (self.root/'guidance_reviews').glob(prefix+'-r*.json'):
            suffix=path.stem[len(prefix)+2:]
            if suffix.isdigit():numbers.append(int(suffix))
        latest=self.guidance_review(prefix+'-r'+str(max(numbers))) if numbers else None
        return {'adaptation_key':adaptation_key,'revision':latest['review']['revision'] if latest else 0,'latest':latest,'options':options(snapshot,adaptation)}

    def save_guidance_review(self, adaptation_key, expected_revision, changes, actor, reason):
        from .guidance_review import materialize
        if type(expected_revision) is not int or not 0<=expected_revision<10000:raise ConfigurationError('Revisão esperada inválida')
        if not isinstance(changes,list) or not changes or len(changes)>2000:raise ConfigurationError('Informe de 1 a 2000 alterações de vínculo')
        seen=set()
        for change in changes:
            if not isinstance(change,dict) or set(change)!={'event_id','native_id'} or not isinstance(change['event_id'],str) or change['event_id'] in seen or not (change['native_id'] is None or isinstance(change['native_id'],str) and 0<len(change['native_id'])<=200):raise ConfigurationError('Alteração de vínculo inválida ou duplicada')
            seen.add(change['event_id'])
        with self.lock:
            context=self.guidance_review_context(adaptation_key)
            if context['revision']!=expected_revision:raise Conflict('A revisão de transições mudou. Recarregue antes de salvar.')
            valid={row['event']['id'] for row in context['options']}
            if seen-valid:raise ConfigurationError('Transição não pertence à adaptação atual')
            latest=context['latest'];selections=copy.deepcopy(latest['review']['selections']) if latest else {}
            for change in changes:
                if change['native_id'] is None:selections.pop(change['event_id'],None)
                else:selections[change['event_id']]=change['native_id']
            adaptation,snapshot=self._guidance_sources(adaptation_key);revision=expected_revision+1
            body=materialize(snapshot,adaptation,selections,revision,actor,reason,datetime.now(timezone.utc).isoformat(),latest['key'] if latest else None)
            key=digest(adaptation_key)+'-r'+str(revision)
            return self._write('guidance_reviews',key,{'key':key,'sha256':digest(body),'review':body})

    def capture_map_assets(self, adaptation_key, editor_library=None):
        from .map_assets import blob_path, read_blob, freeze_blob, compose
        from .package_preparation import asset_requirements
        record = self.adaptation(adaptation_key)
        snapshot = self._plan_snapshot(self.action_plan(record['base_plan_key'])['action_plan'])
        entries = []
        for source in asset_requirements(snapshot)['required']:
            entry = {key:source[key] for key in ('role','photo_id','media_hash','mime','declared_bytes','source_sha256')}
            path = blob_path(self.root, source['media_hash'])
            if path.exists():
                data = read_blob(self.root, source['media_hash'], source['declared_bytes'])
            elif editor_library is None:
                entry.update(status='unavailable',error='editor_source_unavailable');entries.append(entry);continue
            else:
                try: data = editor_library.read_media(snapshot, source['media_hash'])
                except (ConfigurationError, OSError) as error:
                    entry.update(status='unavailable',error='source_media_unavailable',error_detail=str(error)[:500]);entries.append(entry);continue
            if freeze_blob(self.root,data) != source['media_hash']:
                raise ConfigurationError('Ativo copiado diverge da identidade esperada')
            entry['status'] = 'copied_verified';entries.append(entry)
        body = compose(snapshot,record,entries,self.root)
        key = digest(body)
        return self._write('media_sets',key,{'key':key,'sha256':digest(body),'assets':body})

    def map_assets(self, key):
        from .map_assets import compose
        record = self.read('media_sets',key);body=record['assets']
        source = self.adaptation(body['adaptation_key'])
        snapshot = self._plan_snapshot(self.action_plan(source['base_plan_key'])['action_plan'])
        expected = compose(snapshot,source,body['entries'],self.root)
        if record['key'] != key or key != digest(expected) or record['sha256'] != digest(expected) or body != expected:
            raise ConfigurationError('Conjunto de ativos difere das fontes ou bytes congelados')
        return record

    def map_photo_bytes(self, key):
        from .map_assets import read_blob
        body = self.map_assets(key)['assets']
        descriptor = body['map_media']['photo'] if body['map_media'] else None
        if descriptor is None: raise ConfigurationError('Foto ainda não atende ao formato do aplicativo')
        return read_blob(self.root,descriptor['sha256'],descriptor['bytes'])

    def _package_body(self, adaptation_key, values, created_at, asset_set_key=None, method_version='package-preparation/7', guidance_review_key=None, editorial_review_key=None):
        from .package_preparation import compose
        record = self.adaptation(adaptation_key)
        base = self.action_plan(record['base_plan_key'])
        plan = self.action_review(record['review_key'])['effective_plan'] if record['review_key'] else base['action_plan']
        assets = self.map_assets(asset_set_key) if asset_set_key else None
        guidance = self.guidance_review(guidance_review_key) if guidance_review_key else None
        editorial = self.editorial_review(editorial_review_key) if editorial_review_key else None
        return compose(record, self.candidate(record['candidate_key']), self._plan_snapshot(plan), values, created_at,
                       method_version=method_version,asset_set=assets,guidance_review=guidance,editorial_review=editorial)

    def _package_review_sources(self,key):
        record=self.package_preparation(key);adaptation=self.adaptation(record['preparation']['adaptation_key'])
        inspected=self._inspection_record(adaptation['narrative_key'])
        return record,adaptation,inspected

    def _package_reviews(self,key,through=None):
        from .package_review import compose
        preparation,_,inspection=self._package_review_sources(key)
        paths=sorted((self.root/'package_reviews').glob(key+'-r*.json'),key=lambda p:int(p.stem.rsplit('-r',1)[1]))
        records=[]
        for path in paths:
            number=int(path.stem.rsplit('-r',1)[1])
            if through is not None and number>through:continue
            if number!=len(records)+1:raise ConfigurationError('Histórico de revisão da preparação incompleto')
            record=self.read('package_reviews',path.stem);body=record['review']
            expected=compose(preparation,inspection,records[-1] if records else None,body['changes'],body['actor'],body['reason'],body['created_at'])
            if record!=expected:raise ConfigurationError('Revisão da preparação difere das fontes e do histórico')
            records.append(record)
        return records

    def package_review(self,key):
        match=re.fullmatch(r'([a-f0-9]{64})-r([1-9][0-9]*)',key) if isinstance(key,str) else None
        if not match:raise ConfigurationError('Identificador de revisão da preparação inválido')
        rows=self._package_reviews(match[1],int(match[2]))
        if not rows or rows[-1]['key']!=key:raise ConfigurationError('Revisão da preparação não encontrada')
        return rows[-1]

    def package_review_context(self,key,offset=0,limit=30):
        from .package_review import inventory
        if type(offset) is not int or offset<0 or type(limit) is not int or not 1<=limit<=100:raise ConfigurationError('Paginação inválida')
        preparation,_,inspection=self._package_review_sources(key);inv=inventory(preparation,inspection);rows=self._package_reviews(key);latest=rows[-1] if rows else None
        return {'preparation_key':key,'preparation_sha256':preparation['sha256'],'inventory_sha256':digest(inv),'revision':latest['revision'] if latest else 0,
            'latest':latest,'total':len(inv['items']),'offset':offset,'items':inv['items'][offset:offset+limit],
            'revisions':[{'key':r['key'],'revision':r['revision'],'sha256':r['sha256'],'actor':r['review']['actor'],'reason':r['review']['reason']} for r in rows]}

    def revise_package_review(self,key,expected_revision,changes,actor,reason):
        from .package_review import compose
        if type(expected_revision) is not int or not 0<=expected_revision<10000:raise ConfigurationError('Revisão esperada inválida')
        with self.lock:
            preparation,_,inspection=self._package_review_sources(key);rows=self._package_reviews(key)
            if expected_revision!=len(rows):raise Conflict('A revisão da preparação mudou; recarregue antes de salvar')
            record=compose(preparation,inspection,rows[-1] if rows else None,changes,actor,reason,datetime.now(timezone.utc).isoformat())
            return self._write('package_reviews',record['key'],record)

    def non_audio_finalization(self,key,review_key=None):
        from .non_audio_finalization import prepare
        preparation,adaptation,inspection=self._package_review_sources(key)
        review=self.package_review(review_key) if review_key is not None else None
        return prepare(preparation,adaptation,inspection,review)

    def register_release_candidate(self,preparation_key,review_key,data):
        from .release_candidate import check_content,freeze
        from .archive_import import validate_archive
        rows=self._package_reviews(preparation_key)
        if (rows[-1]['key'] if rows else None)!=review_key:raise Conflict('Use a revisão atual da preparação para receber um ZIP final')
        preparation=self.package_preparation(preparation_key);plan=self.non_audio_finalization(preparation_key,review_key)
        if not plan['finalization']['ready_for_audio']:raise ConfigurationError('Conclua os requisitos não relacionados ao áudio antes de receber o arquivo final')
        checked=validate_archive(data)
        if not checked['accepted']:raise ConfigurationError('O importador do SigaBem rejeitou o ZIP: '+'; '.join(checked['errors'])[:4000])
        if checked['media_error']:raise ConfigurationError('O ZIP tem mídia referenciada indisponível: '+checked['media_error'])
        check_content(plan['finalization'],preparation['preparation']['identity'],checked['manifest'])
        key=digest([preparation_key,review_key,checked['archive_sha256']])
        checksum=checked['archive_sha256']
        body={'format':'sigabem.release-candidate/1','preparation_key':preparation_key,'preparation_sha256':preparation['sha256'],
            'review_key':review_key,'review_sha256':rows[-1]['sha256'] if rows else None,'non_audio_template_sha256':plan['finalization']['manifest_template_sha256'],
            'archive_sha256':checksum,'archive_bytes':len(data),'manifest':checked['manifest'],'manifest_sha256':digest(checked['manifest']),
            'import_check':checked,'state':'awaiting_homologation_and_approval','created_at':datetime.now(timezone.utc).isoformat(),
            'approval_granted':False,'publication_performed':False,'meaning':'Bytes finais recebidos e conferidos; não sintetiza, não aprova nem publica.'}
        with self.lock:
            current=self._package_reviews(preparation_key)
            if (current[-1]['key'] if current else None)!=review_key:raise Conflict('A revisão mudou durante a conferência do ZIP; confira novamente')
            if self._path('release_candidates',key).exists():return self.release_candidate(key)
            freeze(self.root,data)
            return self._write('release_candidates',key,{'key':key,'sha256':digest(body),'release':body})

    def release_candidate(self,key):
        from .release_candidate import read_bytes,check_content
        from .archive_import import validate_archive
        record=self.read('release_candidates',key);body=record['release']
        if record['key']!=key or key!=digest([body['preparation_key'],body['review_key'],body['archive_sha256']]) or record['sha256']!=digest(body):raise ConfigurationError('Registro do arquivo final divergente')
        preparation=self.package_preparation(body['preparation_key']);review=self.package_review(body['review_key']) if body['review_key'] else None
        if preparation['sha256']!=body['preparation_sha256'] or (review['sha256'] if review else None)!=body['review_sha256']:raise ConfigurationError('Fontes do arquivo final mudaram')
        data=read_bytes(self.root,body['archive_sha256'],body['archive_bytes']);checked=validate_archive(data)
        if not checked['accepted'] or checked['media_error'] or checked['manifest']!=body['manifest'] or digest(checked['manifest'])!=body['manifest_sha256']:raise ConfigurationError('O consumidor não confirma mais este arquivo')
        plan=self.non_audio_finalization(body['preparation_key'],body['review_key'])
        check_content(plan['finalization'],preparation['preparation']['identity'],checked['manifest'])
        return record

    def release_candidate_bytes(self,key):
        from .release_candidate import read_bytes
        body=self.release_candidate(key)['release']
        return read_bytes(self.root,body['archive_sha256'],body['archive_bytes'])

    def check_release_candidate(self,key,include_browser=True,consumer_target='homologation',cancel_event=None):
        from .archive_import import validate_archive
        from .release_browser import run
        from .consumer_targets import target
        selected=target(consumer_target)
        if cancel_event is not None and cancel_event.is_set():raise ConfigurationError('Teste final cancelado')
        release=self.release_candidate(key)
        checked=validate_archive(self.release_candidate_bytes(key),navigation=True,app=selected['app'])
        browser=None
        if include_browser and checked.get('navigation',{}).get('passed'):
            browser=run(self.root,self.root/'release_blobs'/(release['release']['archive_sha256']+'.zip'),release['release']['archive_sha256'],checked['navigation'],consumer_target,cancel_event)
        if cancel_event is not None and cancel_event.is_set():raise ConfigurationError('Teste final cancelado')
        body={'format':'sigabem.release-check/1','release_key':key,'release_sha256':release['sha256'],
            'archive_sha256':release['release']['archive_sha256'],'consumer_target':consumer_target,'import_and_navigation':checked,
            'browser':browser,'created_at':datetime.now(timezone.utc).isoformat(),
            'passed':checked['accepted'] and not checked['media_error'] and checked.get('navigation',{}).get('complete') is True and checked['navigation']['passed'] and bool(browser and browser['result']['status']=='passed'),
            'checks_not_performed':(['browser_interface_of_final_archive','offline_final_archive'] if not browser or browser['result']['status']!='passed' else [])+['real_recording_listening','physical_route_execution'],
            'approval_granted':False,'publication_performed':False}
        record={'key':digest(body),'sha256':digest(body),'check':body}
        return self._write('release_checks',record['key'],record)

    def release_check_history(self,key):
        release=self.release_candidate(key);rows=[]
        for path in (self.root/'release_checks').glob('*.json'):
            record=self.read('release_checks',path.stem);body=record['check']
            if body['release_key']!=key:continue
            if record['key']!=path.stem or record['sha256']!=digest(body) or record['key']!=digest(body) or body['release_sha256']!=release['sha256']:raise ConfigurationError('Histórico de conferência divergente')
            rows.append({'key':record['key'],'consumer_target':body['consumer_target'],'passed':body['passed'],'created_at':body['created_at']})
        return {'release_key':key,'checks':sorted(rows,key=lambda r:(r['created_at'],r['key']))}

    def release_check(self,key):
        record=self.read('release_checks',key);body=record['check']
        if record['key']!=key or record['sha256']!=digest(body) or key!=digest(body):raise ConfigurationError('Conferência final divergente')
        release=self.release_candidate(body['release_key'])
        if release['sha256']!=body['release_sha256'] or release['release']['archive_sha256']!=body['archive_sha256']:raise ConfigurationError('Conferência pertence a outro arquivo')
        from .archive_import import validate_archive
        from .consumer_targets import target
        current=validate_archive(self.release_candidate_bytes(body['release_key']),navigation=True,app=target(body['consumer_target'])['app'])
        if current!=body['import_and_navigation']:raise ConfigurationError('O consumidor ou suas fontes mudaram; refaça a conferência final')
        if body.get('browser'):
            from .release_browser import WORKER
            from .consumer_testing import file_sha
            from .consumer_targets import environment
            browser=body['browser'];env=environment(body['consumer_target'])
            if not env['ready'] or env['consumer']!=browser['environment']['consumer'] or file_sha(WORKER)!=browser['worker_sha256']:raise ConfigurationError('A interface de homologação mudou; refaça o teste do ZIP final')
            if not re.fullmatch('[a-f0-9]{32}',browser['evidence_directory']):raise ConfigurationError('Diretório de evidência inválido')
            for shot in browser['result']['screenshots']:
                if not re.fullmatch(r'(?:desktop|mobile|failure-\d+)\.png',shot['name']) or file_sha(self.root/'release_evidence'/browser['evidence_directory']/shot['name'])!=shot['sha256']:raise ConfigurationError('Evidência de interface mudou')
        return record

    def release_evidence(self,key,name):
        record=self.release_check(key);browser=record['check'].get('browser')
        if not browser or name not in {s['name'] for s in browser['result']['screenshots']}:raise ConfigurationError('Evidência não pertence ao teste')
        return (self.root/'release_evidence'/browser['evidence_directory']/name).read_bytes()

    def release_approvals(self,key):
        from .release_approval import compose
        release=self.release_candidate(key);records=[]
        paths=sorted((self.root/'release_approvals').glob(key+'-r*.json'),key=lambda p:int(p.stem.rsplit('-r',1)[1]))
        for number,path in enumerate(paths,1):
            saved=self.read('release_approvals',path.stem);body=saved['approval']
            if saved['revision']!=number:raise ConfigurationError('Histórico de aceite incompleto')
            check=self.read('release_checks',body['check_key'])
            if check['sha256']!=digest(check['check']) or check['sha256']!=body['check_sha256']:raise ConfigurationError('Conferência histórica do aceite divergente')
            expected=compose(release,check,records[-1] if records else None,body['status'],body['checks'],body['evidence'],body['actor'],body['reason'],body['created_at'])
            if expected!=saved or path.stem!=saved['key']:raise ConfigurationError('Histórico de aceite divergente')
            records.append(saved)
        return records

    def approve_release(self,key,check_key,expected_revision,status,checks,evidence,actor,reason):
        from .release_approval import compose
        release=self.release_candidate(key);check=self.release_check(check_key) if status=='approved' else self.read('release_checks',check_key)
        if check['key']!=check_key or check_key!=digest(check['check']) or check['sha256']!=digest(check['check']):raise ConfigurationError('Conferência do aceite divergente')
        with self.lock:
            rows=self._package_reviews(release['release']['preparation_key'])
            if status=='approved' and (rows[-1]['key'] if rows else None)!=release['release']['review_key']:raise Conflict('A preparação foi revisada depois deste ZIP; registre e teste outro candidato')
            history=self.release_approvals(key)
            if type(expected_revision) is not int or expected_revision!=len(history):raise Conflict('O aceite mudou; carregue o histórico atual')
            result=compose(release,check,history[-1] if history else None,status,checks,evidence,actor,reason,datetime.now(timezone.utc).isoformat())
            return self._write('release_approvals',result['key'],result)

    def release_status(self,key):
        release=self.release_candidate(key);history=self.release_approvals(key);latest=history[-1] if history else None
        rows=self._package_reviews(release['release']['preparation_key'])
        current=(rows[-1]['key'] if rows else None)==release['release']['review_key'];checks_current=False
        if latest and latest['approval']['status']=='approved':
            try:self.release_check(latest['approval']['check_key']);checks_current=True
            except ConfigurationError:pass
        approved=bool(current and latest and latest['approval']['status']=='approved' and checks_current)
        return {'release_key':key,'archive_sha256':release['release']['archive_sha256'],'revision':len(history),'latest':latest,
            'review_current':current,'checks_current':checks_current,'approval_effective':approved,'publication_performed':False,
            'publisher_url':'/publicar?release_key='+key if approved else None,
            'meaning':'Publicação usa o publicador existente do SigaBem e exige confirmação do repositório; abrir o publicador não publica o arquivo.'}

    def package_files(self, key):
        from .package_files import inventory
        record=self.package_preparation(key);body=record['preparation']
        assets=self.map_assets(body['asset_set_key']) if body.get('asset_set_key') else None
        photo=self.map_photo_bytes(body['asset_set_key']) if body['manifest_draft'].get('map_media') else None
        return inventory(record,assets,photo)

    def manifest_validation(self, key):
        from .manifest_validation import diagnose
        return diagnose(self.package_preparation(key))

    def distribution_plan(self, key):
        from .distribution import plan
        return plan(self.package_preparation(key))

    def package_preparation(self, key):
        record = self.read('package_preparations', key)
        body = record['preparation']
        expected = self._package_body(body['adaptation_key'], body['identity'], body['created_at'],body.get('asset_set_key'),body['method_version'],body.get('guidance_review_key'),body.get('editorial_review_key'))
        values = body['identity']
        if record['key'] != key or key != digest([values['package_id'], values['package_version']]) or body != expected or record['sha256'] != digest(body):
            raise ConfigurationError('Preparação difere da identidade ou das fontes congeladas')
        series = self.read('package_series', digest(values['package_id']))
        if series != {'key': digest(values['package_id']), 'package_id': values['package_id'], 'owner': body['owner']}:
            raise ConfigurationError('A identidade permanente do pacote pertence a outras fontes')
        return record

    def prepare_package(self, adaptation_key, package_id, package_version, purpose, asset_set_key=None, guidance_review_key=None, editorial_review_key=None):
        from .package_preparation import identity
        values = identity(package_id, package_version, purpose)
        key = digest([package_id, package_version])
        with self.lock:
            if self._path('package_preparations', key).exists():
                old = self.package_preparation(key)
                if old['preparation']['adaptation_key'] == adaptation_key and old['preparation']['identity'] == values and old['preparation'].get('asset_set_key') == asset_set_key and old['preparation'].get('guidance_review_key') == guidance_review_key and old['preparation'].get('editorial_review_key') == editorial_review_key:
                    return old
                raise Conflict('Essa versão já está vinculada a outra preparação. Use uma nova versão.')
            method='package-preparation/9' if self.adaptation(adaptation_key)['adaptation'].get('departure_handoffs') else 'package-preparation/7'
            body = self._package_body(adaptation_key, values, datetime.now(timezone.utc).isoformat(),asset_set_key,method,guidance_review_key,editorial_review_key)
            series_key = digest(package_id)
            try:
                self._write('package_series', series_key, {'key': series_key, 'package_id': package_id, 'owner': body['owner']})
            except Conflict as error:
                raise Conflict('Esse ID permanente já pertence a outro projeto, configuração ou perfil. Use outro package_id.') from error
            record = {'key': key, 'sha256': digest(body), 'preparation': body}
            try:
                return self._write('package_preparations', key, record)
            except Conflict:
                # A second process may have claimed this version after the
                # initial check. Idempotence still requires the same sources.
                old = self.package_preparation(key)
                if old['preparation']['adaptation_key'] == adaptation_key and old['preparation']['identity'] == values and old['preparation'].get('asset_set_key') == asset_set_key and old['preparation'].get('guidance_review_key') == guidance_review_key and old['preparation'].get('editorial_review_key') == editorial_review_key:
                    return old
                raise Conflict('Outra preparação já usou essa versão. Crie uma nova versão.')

    def package_history(self, package_id):
        from .package_preparation import identity
        identity(package_id, '1', 'guidance')
        rows = []
        for path in (self.root/'package_preparations').glob('*.json'):
            raw = self.read('package_preparations', path.stem)
            if raw['preparation']['identity']['package_id'] != package_id: continue
            record = self.package_preparation(path.stem)
            body = record['preparation']
            rows.append({'key': record['key'], 'sha256': record['sha256'], 'identity': body['identity'],
                         'adaptation_key': body['adaptation_key'], 'created_at': body['created_at'], 'state': body['state']})
        return {'package_id': package_id, 'revisions': sorted(rows, key=lambda row: (row['created_at'], row['key']))}

    def prepare_narrative(self,base_plan_key,review_key=None,method_version=None,departure_handoffs=None):
        if not isinstance(base_plan_key,str) or review_key is not None and not isinstance(review_key,str):
            raise ConfigurationError('Informe a chave do plano e, opcionalmente, a chave textual da revisão')
        base,candidate=self._action_plan_material(base_plan_key)
        review=self._action_review_record(review_key,(base,candidate)) if review_key is not None else None
        if review and review['review']['base_plan_key']!=base_plan_key:
            raise ConfigurationError('Revisão narrativa deve pertencer ao plano indicado')
        plan=review['effective_plan'] if review else base['action_plan']
        if method_version is None:
            landmark=candidate['package']['configuration']['effective']['configuration'].get('guidance',{}).get('narration_style')=='landmark_sections'
            manual=any(a.get('manual_override') for r in plan['routes'] for sec in r['sections'] for a in sec['actions'])
            method_version='narrative/8' if landmark and manual else 'narrative/7' if landmark else 'narrative/5'
        draft=compose_narrative(candidate,plan,method_version=method_version,departure_handoffs=departure_handoffs)
        key=digest({'narrative':draft,'base_plan_key':base_plan_key,'review_key':review_key})
        record={'key':key,'id':key,'revision':1,'candidate_key':base['candidate_key'],
                'base_plan_key':base_plan_key,'review_key':review_key,
                'name':'Prévia sequencial do roteiro para revisão','sha256':digest(draft),'narrative':draft}
        return self._write('narratives',key,record)

    def _inspection_material(self, narrative_key, method_version='inspection/2'):
        # Operation-local material only: never reuse validation across requests.
        from .inspection import build_report
        story,base,candidate,plan = self._validated_narrative_sources(narrative_key)
        sections = self._inspection_sections(candidate, plan, base['key'])
        report = build_report(candidate, plan, story['narrative'], sections, method_version=method_version)
        key = digest({'narrative_key': narrative_key, 'report': report})
        record = {'key': key, 'narrative_key': narrative_key, 'sha256': digest(report), 'report': report}
        material = {'story': story, 'candidate': candidate, 'sections': sections,
                    'plan': plan, 'base_plan_key': base['key']}
        return record, material

    def _inspection_record(self, narrative_key, method_version='inspection/2'):
        return self._inspection_material(narrative_key, method_version)[0]

    def _inspection_sections(self, candidate, plan, base_plan_key):
        sections = prepare_section_draft(candidate, self._plan_snapshot(plan))
        if digest(sections) != plan['section_draft_sha256']:
            prefix = digest({'candidate': digest(candidate), 'method': SECTION_METHOD})
            for path in (self.root/'cut_reviews').glob(prefix+'-r*.json'):
                cut = self.read('cut_reviews', path.stem)
                if cut['action_plan_key'] == base_plan_key:
                    sections = self.cut_review(path.stem)['preparation']
                    break
        if digest(sections) != plan['section_draft_sha256']:
            raise ConfigurationError('Divisão em trechos não corresponde ao plano inspecionado')
        return sections

    def prepare_inspection(self, narrative_key):
        record = self._inspection_record(narrative_key)
        return self._write('inspections', record['key'], record)

    def inspection_history(self,narrative_key):
        story=self.narrative(narrative_key);rows=[];issues=[]
        for path in sorted((self.root/'inspections').glob('*.json')):
            try:
                raw=json.loads(path.read_text(encoding='utf-8'))
                if not isinstance(raw,dict):raise ConfigurationError('Registro de inspeção inválido')
                if raw.get('narrative_key')!=narrative_key:continue
                record=self.inspection(path.stem);report=record['report']
                rows.append({'key':record['key'],'sha256':record['sha256'],'method_version':report['method_version'],
                             'occurrences':report['counts']['occurrences'],'structural_checks':len(report['checks'])})
            except (ValueError,OSError,KeyError,TypeError,AttributeError,IndexError):
                issues.append({'file':path.name,'issue':'inspection_record_requires_review'})
        return {'source':{'narrative_key':narrative_key,'narrative_sha256':story['sha256']},
                'inspections':rows,'issues':issues,'sources_modified':False,'approval_granted':False}

    def _checked_inspection(self, key):
        record = self.read('inspections', key)
        expected, material = self._inspection_material(record['narrative_key'], record['report']['method_version'])
        if expected != record or expected['key'] != key:
            raise ConfigurationError('Relatório de inspeção difere das fontes congeladas')
        return record, material

    def inspection(self, key):
        return self._checked_inspection(key)[0]

    def _inspection_reviews(self, report_key, through_revision=None):
        from .assessment import compose
        report = self.inspection(report_key)['report']
        paths = sorted((self.root/'inspection_reviews').glob(report_key+'-r*.json'),
                       key=lambda path: int(path.stem.rsplit('-r', 1)[1]))
        records = []
        for path in paths:
            revision = int(path.stem.rsplit('-r', 1)[1])
            if through_revision is not None and revision > through_revision: continue
            record = self.read('inspection_reviews', path.stem)
            body = record['review']
            if revision != len(records)+1:
                raise ConfigurationError('Histórico das avaliações incompleto')
            expected = compose(report_key, report, records[-1] if records else None,
                               body['changes'], body['actor'], body['reason'], body['created_at'])
            if record != expected:
                raise ConfigurationError('Avaliação não reproduz o histórico e as fontes congeladas')
            records.append(record)
        return records

    def inspection_disposition(self, report_key, assessment_key=None):
        from .inspection_disposition import evaluate
        record=self.inspection(report_key)
        assessed=self.inspection_review(assessment_key) if assessment_key is not None else None
        return evaluate(record,assessed)

    def inspection_review_history(self, report_key):
        with self.lock:
            records = self._inspection_reviews(report_key)
            return {'report_key': report_key, 'latest_revision': len(records), 'revisions': [
                {'key': row['key'], 'revision': row['revision'], 'sha256': row['sha256'],
                 **{key: row['review'][key] for key in ('actor', 'reason', 'created_at')}} for row in records]}

    def inspection_review(self, key):
        match = re.fullmatch(r'([a-f0-9]{64})-r([1-9][0-9]*)', key) if isinstance(key, str) else None
        if not match: raise ConfigurationError('Identificador da avaliação inválido')
        with self.lock:
            records = self._inspection_reviews(match[1], int(match[2]))
            if not records or records[-1]['key'] != key:
                raise ConfigurationError('Avaliação não encontrada')
            return records[-1]

    def revise_inspection(self, report_key, expected_revision, changes, actor, reason):
        from .assessment import compose
        if type(expected_revision) is not int or expected_revision < 0:
            raise ConfigurationError('Revisão esperada deve ser inteira e não negativa')
        with self.lock:
            report = self.inspection(report_key)['report']
            records = self._inspection_reviews(report_key)
            if expected_revision != len(records):
                raise Conflict('Há uma avaliação mais recente. Atualize o histórico antes de salvar.')
            record = compose(report_key, report, records[-1] if records else None, changes,
                             actor, reason, datetime.now(timezone.utc).isoformat())
            return self._write('inspection_reviews', record['key'], record)

    def inspection_sources(self):
        rows = []; issues = []
        for path in sorted((self.root/'inspections').glob('*.json')):
            try:
                record = self.read('inspections', path.stem)
                report = record['report']
                if record['key'] != path.stem or record['sha256'] != digest(report) or path.stem != digest({'narrative_key': record['narrative_key'], 'report': report}):
                    raise ConfigurationError('Relatório divergente')
                story = self.read('narratives', record['narrative_key'])
                rows.append({'key': record['key'], 'sha256': record['sha256'], 'map': report['map'],
                    'narrative_key': record['narrative_key'], 'review_key': story['review_key'],
                    'candidate_key': story['candidate_key'], 'occurrences': report['counts']['occurrences']})
            except (ConfigurationError, ValueError, KeyError, TypeError, OSError):
                issues.append({'file': path.name, 'issue': 'inspection_source_requires_review'})
        return {'reports': rows, 'issues': issues}

    def _inspection_comparison_record(self, source_key, destination_key):
        from .comparison import compare
        source = self.inspection(source_key); destination = self.inspection(destination_key)
        def context(record):
            story = self.narrative(record['narrative_key'])
            package = self.candidate(story['candidate_key'])['package']
            return {key: package[key] for key in ('support_profile', 'purpose')}
        report = compare(source_key, source['report'], destination_key, destination['report'], context(source), context(destination))
        key = digest(report)
        return {'key': key, 'sha256': key, 'comparison': report}

    def prepare_inspection_comparison(self, source_key, destination_key):
        record = self._inspection_comparison_record(source_key, destination_key)
        return self._write('inspection_comparisons', record['key'], record)

    def inspection_comparison(self, key):
        record = self.read('inspection_comparisons', key)
        report = record['comparison']
        expected = self._inspection_comparison_record(report['source']['key'], report['destination']['key'])
        if record != expected or record['key'] != key:
            raise ConfigurationError('Comparação não reproduz as fontes congeladas')
        return record

    def _dossier_material(self, inspection_key, assessment_key=None, comparison_key=None):
        inspected, material = self._checked_inspection(inspection_key)
        return self._dossier_material_from_inspection(inspected, material, assessment_key, comparison_key)

    def _dossier_material_from_inspection(self, inspected, material, assessment_key=None, comparison_key=None):
        # Callers must supply the context checked in this operation, never a saved cache.
        from .dossier import README, encoded
        from .homologation import export_preview
        inspection_key = inspected['key']
        def preview(context):
            story = context['story']
            return export_preview(context['candidate'], context['plan'], story['narrative'],
                self._plan_snapshot(context['plan']), {'candidate_key': story['candidate_key'],
                'action_plan_key': context['base_plan_key'], 'review_key': story['review_key'],
                'narrative_key': story['key']})
        candidate, sections = (material[k] for k in ('candidate', 'sections'))
        provenance = candidate['package']['configuration']
        config, _ = self.configuration(digest(provenance['id'])[:32]+f"-r{provenance['revision']}")
        if config['sha256'] != provenance['sha256']:
            raise ConfigurationError('Configuração arquivada difere do candidato')
        files = {'LEIA-ME.txt': README.encode('utf-8'),
            'current/preview.json': encoded(preview(material)),
            'current/inspection.json': encoded(inspected), 'current/sections.json': encoded(sections),
            'configuration/configuration.toml': config['toml'].encode('utf-8')}
        if config.get('adjustments_toml'):
            files['configuration/adjustments.toml'] = config['adjustments_toml'].encode('utf-8')
        if assessment_key is not None:
            assessed = self.inspection_review(assessment_key)
            if assessed['review']['report_key'] != inspection_key:
                raise ConfigurationError('Avaliação pertence a outro relatório')
            for row in self._inspection_reviews(inspection_key, assessed['revision']):
                files[f"assessments/revision-{row['revision']:05d}.json"] = encoded(row)
        if comparison_key is not None:
            compared = self.inspection_comparison(comparison_key)
            if compared['comparison']['destination']['key'] != inspection_key:
                raise ConfigurationError('O destino da comparação deve ser o relatório exportado')
            old, old_material = self._checked_inspection(compared['comparison']['source']['key'])
            old_sections = old_material['sections']
            files.update({'comparison/comparison.json': encoded(compared),
                'comparison/source-inspection.json': encoded(old), 'comparison/source-sections.json': encoded(old_sections),
                'comparison/source-preview.json': encoded(preview(old_material))})
        return files, config['document'].get('adjustments', {}).get('file')

    def _dossier_record(self, inspection_key, assessment_key=None, comparison_key=None):
        inspected, material = self._checked_inspection(inspection_key)
        return self._dossier_record_from_inspection(inspected, material, assessment_key, comparison_key)

    def _dossier_record_from_inspection(self, inspected, material, assessment_key=None, comparison_key=None):
        from .dossier import archive
        files, include = self._dossier_material_from_inspection(inspected, material, assessment_key, comparison_key)
        sources = {'inspection_key': inspected['key'], 'assessment_key': assessment_key, 'comparison_key': comparison_key}
        manifest, data = archive(files, sources, include)
        key = digest(manifest)
        return {'key': key, 'sha256': key, 'sources': sources, 'manifest': manifest}, data

    def dossier_history(self,inspection_key,assessment_key=None,comparison_key=None):
        inspected, material = self._checked_inspection(inspection_key)
        expected = None
        if assessment_key is not None:
            if self.inspection_review(assessment_key)['review']['report_key']!=inspection_key:raise ConfigurationError('Avaliação pertence a outro relatório')
        if comparison_key is not None:
            if self.inspection_comparison(comparison_key)['comparison']['destination']['key']!=inspection_key:raise ConfigurationError('Comparação aponta outro relatório')
        sources={'inspection_key':inspection_key,'assessment_key':assessment_key,'comparison_key':comparison_key};rows=[];issues=[]
        for path in sorted((self.root/'dossiers').glob('*.json')):
            try:
                raw=json.loads(path.read_text(encoding='utf-8'))
                if not isinstance(raw,dict):raise ConfigurationError('Registro de dossiê inválido')
                if raw.get('sources')!=sources:continue
                self._path('dossiers', path.stem)  # Retain key and library-boundary checks.
                # Exact sources imply one deterministic dossier. Reproduce it once,
                # lazily, then compare every matching saved record in this query.
                if expected is None:
                    expected, _ = self._dossier_record_from_inspection(inspected, material, assessment_key, comparison_key)
                if raw != expected or path.stem != expected['key']:
                    raise ConfigurationError('Dossiê não reproduz as fontes escolhidas')
                rows.append({'key':raw['key'],'sha256':raw['sha256'],'file_count':len(raw['manifest']['files'])+1})
            except (ValueError,OSError,KeyError,TypeError,AttributeError,IndexError):
                issues.append({'file':path.name,'issue':'dossier_record_requires_review'})
        return {'sources':sources,'dossiers':rows,'issues':issues,'sources_modified':False,'approval_granted':False}

    def prepare_dossier(self, inspection_key, assessment_key=None, comparison_key=None):
        record, _ = self._dossier_record(inspection_key, assessment_key, comparison_key)
        return self._write('dossiers', record['key'], record)

    def _checked_dossier(self, key):
        record = self.read('dossiers', key)
        expected, data = self._dossier_record(**record['sources'])
        if record != expected or key != expected['key']:
            raise ConfigurationError('Dossiê não reproduz as fontes escolhidas')
        return record, data

    def dossier(self, key):
        return self._checked_dossier(key)[0]

    def dossier_archive(self, key):
        return self._checked_dossier(key)[1]

    def export_homologation(self,narrative_key):
        from .homologation import export_preview
        record=self.narrative(narrative_key);base=self.action_plan(record['base_plan_key'])
        review=self.action_review(record['review_key']) if record['review_key'] else None
        plan=review['effective_plan'] if review else base['action_plan']
        candidate=self.candidate(base['candidate_key'])
        return export_preview(candidate,plan,record['narrative'],self._plan_snapshot(plan),
            {'candidate_key':base['candidate_key'],'action_plan_key':base['key'],'review_key':record['review_key'],'narrative_key':narrative_key})

    def narrative_history(self,base_plan_key,review_key=None):
        """List validated immutable narratives for exactly the inspected source."""
        base=self.action_plan(base_plan_key)
        if review_key is not None:
            review=self.action_review(review_key)
            if review['review']['base_plan_key']!=base_plan_key:raise ConfigurationError('Revisão narrativa deve pertencer ao plano indicado')
        rows=[];issues=[]
        for path in sorted((self.root/'narratives').glob('*.json')):
            try:
                raw=json.loads(path.read_text(encoding='utf-8'))
                if not isinstance(raw,dict):raise ConfigurationError('Registro narrativo inválido')
                if raw.get('base_plan_key')!=base_plan_key or raw.get('review_key')!=review_key:continue
                record=self.narrative(path.stem);story=record['narrative']
                rows.append({'key':record['key'],'sha256':record['sha256'],'method_version':story['method_version'],
                    'route_count':len(story['routes']),'events_without_text':sum(not e.get('text') for r in story['routes'] for e in r['events']),
                    'departure_handoff_count':len(story.get('departure_handoffs',[]))})
            except (ValueError,OSError,KeyError,TypeError,AttributeError,IndexError):
                issues.append({'file':path.name,'issue':'narrative_record_requires_review'})
        rows.sort(key=lambda r:(r['events_without_text'],-r['departure_handoff_count'],r['key']))
        return {'source':{'candidate_key':base['candidate_key'],'base_plan_key':base_plan_key,'review_key':review_key},
                'narratives':rows,'issues':issues,'sources_modified':False,'approval_granted':False}

    def _narrative_sources(self,key):
        # This material is scoped to one operation, never a persistent cache.
        record=self.read('narratives',key)
        base,candidate=self._action_plan_material(record['base_plan_key'])
        review=self._action_review_record(record['review_key'],(base,candidate)) if record['review_key'] is not None else None
        if review and review['review']['base_plan_key']!=base['key']:
            raise ConfigurationError('Fonte narrativa não pertence ao plano')
        plan=review['effective_plan'] if review else base['action_plan']
        if record.get('candidate_key')!=base['candidate_key'] or record['key']!=key or record['sha256']!=digest(record['narrative']) or key!=digest({'narrative':record['narrative'],'base_plan_key':base['key'],'review_key':record['review_key']}):
            raise ConfigurationError('Narrativa difere das fontes congeladas')
        return record,base,candidate,plan

    def _validated_narrative_sources(self,key):
        record,base,candidate,plan=self._narrative_sources(key)
        expected=compose_narrative(candidate,plan,method_version=record['narrative'].get('method_version'),departure_handoffs=record['narrative'].get('departure_handoffs'))
        if record['narrative']!=expected:
            raise ConfigurationError('Narrativa difere das fontes congeladas')
        return record,base,candidate,plan

    def narrative(self,key):
        return self._validated_narrative_sources(key)[0]

    def cut_history(self,candidate_key):
        base=self.prepare_sections(candidate_key)
        with self.lock:
            rows=[];parent=None
            for path in sorted((self.root/'cut_reviews').glob(base['key']+'-r*.json'),key=lambda p:int(p.stem.rsplit('-r',1)[1])):
                record=self.cut_review(path.stem)
                if record['revision']!=len(rows)+1 or record['parent_sha256']!=parent:
                    raise ConfigurationError('Histórico dos cortes incompleto ou divergente')
                parent=record['sha256']
                rows.append({k:record[k] for k in ('key','revision','sha256','actor','reason','created_at','action_plan_key','editorial_key')})
            return {'base_key':base['key'],'latest_revision':len(rows),'revisions':rows}

    def cut_review(self,key):
        record=self.read('cut_reviews',key)
        if record['sha256']!=digest({k:v for k,v in record.items() if k!='sha256'}):
            raise ConfigurationError('Revisão dos cortes difere do hash salvo')
        base=self.prepare_sections(record['candidate_key'])
        if key!=base['key']+f"-r{record['revision']}" or record['key']!=key or record['base_sha256']!=base['sha256']:
            raise ConfigurationError('Identidade da revisão dos cortes inválida')
        candidate=self.candidate(record['candidate_key'])
        provenance=candidate['package']['map']
        snapshot=self.read('maps',digest(provenance['id'])[:32]+f"-r{provenance['revision']}")['snapshot']
        expected=prepare_section_draft(candidate,snapshot,record['cuts'])
        if expected!=record['preparation']:
            raise ConfigurationError('Revisão não reproduz a divisão dos trechos')
        plan=self.action_plan(record['action_plan_key'])
        editorial=self.editorial(record['editorial_key'])
        if plan['action_plan']['section_draft_sha256']!=digest(expected) or editorial['editorial']['section_draft_sha256']!=digest(expected):
            raise ConfigurationError('Dependências não correspondem aos cortes')
        return record

    def revise_cuts(self,candidate_key,expected_revision,route_id,offset,operation,actor,reason):
        if type(expected_revision) is not int or expected_revision<0 or type(offset) is not int:
            raise ConfigurationError('Revisão e posição do corte devem ser inteiros')
        if operation not in ('insert','remove','restore_route'):
            raise ConfigurationError('Operação de corte: insert, remove ou restore_route')
        if not isinstance(actor,str) or not actor.strip() or len(actor)>120 or not isinstance(reason,str) or not reason.strip() or len(reason)>2000:
            raise ConfigurationError('Informe responsável e justificativa (até 120/2000 caracteres)')
        with self.lock:
            base=self.prepare_sections(candidate_key);history=self.cut_history(candidate_key)
            if expected_revision!=history['latest_revision']:
                raise Conflict('Os cortes foram alterados; recarregue o histórico antes de salvar')
            prior=self.cut_review(history['revisions'][-1]['key']) if history['revisions'] else None
            cuts=copy.deepcopy(prior['cuts']) if prior else {}
            current=(prior or base)['preparation']
            divided=next((r for r in current['routes'] if r['route_id']==route_id),None)
            if divided is None:raise ConfigurationError('Trajeto não pertence ao candidato')
            positions=[divided['sections'][0]['start_offset']]+[s['end_offset'] for s in divided['sections']]
            if operation=='restore_route':
                if route_id not in cuts:raise ConfigurationError('Trajeto já usa a divisão original')
                del cuts[route_id]
            else:
                if not 0<offset<positions[-1]:raise ConfigurationError('Corte deve estar em um nó interno do trajeto')
                if operation=='insert':
                    if offset in positions:raise ConfigurationError('Já existe corte neste nó')
                    positions.append(offset)
                else:
                    if offset not in positions:raise ConfigurationError('Não existe corte neste nó')
                    positions.remove(offset)
                cuts[route_id]=sorted(positions)
            candidate=self.candidate(candidate_key);provenance=candidate['package']['map']
            snapshot=self.read('maps',digest(provenance['id'])[:32]+f"-r{provenance['revision']}")['snapshot']
            preparation=prepare_section_draft(candidate,snapshot,cuts)
            editorial=prepare_editorial_draft(candidate,snapshot,cuts,native_selection_version=2)
            plan=prepare_action_plan(candidate,snapshot,cuts,native_selection_version=2)
            # New content-addressed bases have their own manual history. Old reviews
            # are never copied implicitly across a changed partition.
            action_key=digest({'cut_action_plan':plan})
            editorial_key=digest({'cut_editorial':editorial})
            if self._path('action_plans',action_key).exists():
                if self.action_plan(action_key)['sha256']!=digest(plan):raise Conflict('Plano recomposto divergente')
            else:
                self._write('action_plans',action_key,{'key':action_key,'id':action_key,'revision':1,'candidate_key':candidate_key,
                    'name':'Plano recomposto após edição dos cortes','sha256':digest(plan),'action_plan':plan})
            if self._path('editorials',editorial_key).exists():
                if self.editorial(editorial_key)['sha256']!=digest(editorial):raise Conflict('Editorial recomposto divergente')
            else:
                self._write('editorials',editorial_key,{'key':editorial_key,'id':editorial_key,'revision':1,'candidate_key':candidate_key,
                    'name':'Editorial recomposto após edição dos cortes','sha256':digest(editorial),'editorial':editorial})
            revision=expected_revision+1;key=base['key']+f'-r{revision}'
            record={'format':'sigabem.cut-review/1','key':key,'candidate_key':candidate_key,'base_sha256':base['sha256'],
                'revision':revision,'parent_sha256':prior['sha256'] if prior else None,
                'actor':actor.strip(),'reason':reason.strip(),'created_at':datetime.now(timezone.utc).isoformat(),
                'operation':{'kind':operation,'route_id':route_id,'offset':offset},'cuts':cuts,'preparation':preparation,
                'editorial_key':editorial_key,'action_plan_key':action_key,
                'dependency_status':'recomputed_requires_review','manual_adjustments':'not_automatically_reapplied',
                'audio_synthesized':False,'publication_performed':False}
            record['sha256']=digest(record)
            return self._write('cut_reviews',key,record)

    def prepare_sections(self, candidate_key):
        candidate = self.candidate(candidate_key)
        key = digest({'candidate':digest(candidate),'method':SECTION_METHOD})
        if self._path('preparations',key).exists():
            return self.preparation(key)
        provenance = candidate['package']['map']
        map_key = digest(provenance['id'])[:32]+f"-r{provenance['revision']}"
        record = self.read('maps',map_key)
        if digest(record['snapshot']) != record['sha256']:
            raise ConfigurationError('Snapshot salvo difere do hash')
        draft = prepare_section_draft(candidate,record['snapshot'])
        result = {'key':key,'id':key,'revision':1,'name':'Divisão em trechos para revisão',
                  'candidate_key':candidate_key,'sha256':digest(draft),'preparation':draft}
        return self._write('preparations',key,result)

    def preparation(self, key):
        record = self.read('preparations',key)
        if digest(record['preparation']) != record['sha256']:
            raise ConfigurationError('Preparação difere do hash salvo')
        return record

    def prepare_editorial(self, candidate_key, native_selection_version=2):
        if type(native_selection_version) is not int or native_selection_version not in (1,2):raise ConfigurationError("Versão de seleção territorial inválida")
        candidate=self.candidate(candidate_key)
        key=digest({'candidate':digest(candidate),'method':EDITORIAL_METHOD,**({'native_selection_version':2} if native_selection_version==2 else {})})
        if self._path('editorials',key).exists():return self.editorial(key)
        provenance=candidate['package']['map']
        map_key=digest(provenance['id'])[:32]+f"-r{provenance['revision']}"
        record=self.read('maps',map_key)
        if digest(record['snapshot'])!=record['sha256']:raise ConfigurationError('Snapshot salvo difere do hash')
        draft=prepare_editorial_draft(candidate,record['snapshot'],native_selection_version=native_selection_version)
        result={'key':key,'id':key,'revision':1,'name':'Rascunho editorial para revisão',
                'candidate_key':candidate_key,'sha256':digest(draft),'editorial':draft}
        return self._write('editorials',key,result)

    def editorial(self,key):
        record=self.read('editorials',key)
        if digest(record['editorial'])!=record['sha256']:raise ConfigurationError('Rascunho editorial difere do hash salvo')
        return record

    def prepare_actions(self,candidate_key,native_selection_version=2):
        if type(native_selection_version) is not int or native_selection_version not in (1,2):raise ConfigurationError("Versão de seleção territorial inválida")
        candidate=self.candidate(candidate_key)
        has_gap_geometry=candidate['package']['configuration']['effective']['configuration'].get('guidance',{}).get('tactile_gaps',{}).get('enabled') is True
        key=digest({'candidate':digest(candidate),'method':ACTION_METHOD,**({'native_selection_version':2} if native_selection_version==2 else {}),**({'tactile_gap_geometry':1} if has_gap_geometry else {})})
        if self._path('action_plans',key).exists():return self.action_plan(key)
        provenance=candidate['package']['map'];map_key=digest(provenance['id'])[:32]+f"-r{provenance['revision']}"
        record=self.read('maps',map_key)
        if digest(record['snapshot'])!=record['sha256']:raise ConfigurationError('Snapshot salvo difere do hash')
        plan=prepare_action_plan(candidate,record['snapshot'],native_selection_version=native_selection_version)
        result={'key':key,'id':key,'revision':1,'name':'Plano orientado para revisão','candidate_key':candidate_key,'sha256':digest(plan),'action_plan':plan}
        return self._write('action_plans',key,result)

    def _action_plan_material(self,key):
        record=self.read('action_plans',key)
        if digest(record['action_plan'])!=record['sha256']:raise ConfigurationError('Plano de ações difere do hash salvo')
        candidate=self.candidate(record['candidate_key'])
        validate_action_plan(record['action_plan'],candidate)
        return record,candidate

    def action_plan(self,key):
        return self._action_plan_material(key)[0]

    def _action_review_record(self,key,sources=None):
        record=self.read('action_reviews',key)
        if key!=record['review']['base_plan_key']+f"-r{record['review']['revision']}" or record['key']!=key or record['revision']!=record['review']['revision']:raise ConfigurationError('Identidade da revisão manual inválida')
        if record['sha256']!=digest({'review':record['review'],'effective_plan':record['effective_plan']}):raise ConfigurationError('Revisão manual difere do hash salvo')
        base,candidate=sources if sources is not None else self._action_plan_material(record['review']['base_plan_key'])
        if record['review']['base_plan_key']!=base['key']:raise ConfigurationError('Revisão narrativa deve pertencer ao plano indicado')
        if materialize_review(base['action_plan'],candidate,record['review'])!=record['effective_plan']:raise ConfigurationError('Revisão manual não reproduz o plano efetivo')
        return record

    def action_review(self,key):
        return self._action_review_record(key)

    def action_review_history(self,base_plan_key):
        base=self.action_plan(base_plan_key)
        with self.lock:
            rows=[];checked={}
            for path in (self.root/'action_reviews').glob(base_plan_key+'-r*.json'):
                record=self.action_review(path.stem);review=record['review']
                checked[record['key']]=record
                if review['base_plan_key']!=base_plan_key:raise ConfigurationError('Revisão fora da série')
                rows.append({'key':record['key'],'revision':review['revision'],'sha256':record['sha256'],
                             'actor':review['actor'],'reason':review['reason'],'created_at':review['created_at']})
            rows.sort(key=lambda r:r['revision'])
            if [r['revision'] for r in rows]!=list(range(1,len(rows)+1)):raise ConfigurationError('Histórico de revisões incompleto')
            parent_hash=None
            for row in rows:
                record=checked[row['key']]
                if record['review']['parent_sha256']!=parent_hash:raise ConfigurationError('Encadeamento das revisões não confere')
                parent_hash=record['sha256']
            return {'base_plan_key':base_plan_key,'latest_revision':len(rows),'revisions':rows,'options':review_options(base['action_plan'])}

    def narrative_review_queue(self,narrative_key):
        from .review_queue import build
        story=self.narrative(narrative_key);base=self.action_plan(story['base_plan_key'])
        review=self.action_review(story['review_key']) if story['review_key'] else None
        plan=review['effective_plan'] if review else base['action_plan']
        return {'source':{'narrative_key':narrative_key,'candidate_key':base['candidate_key'],
                          'base_plan_key':base['key'],'review_key':story['review_key']},
                **build(self.candidate(base['candidate_key']),plan,story['narrative'])}

    def checkpoint_suggestions(self,source_key):
        from .checkpoint_suggestions import suggest
        if isinstance(source_key,str) and re.fullmatch(r'[a-f0-9]{64}-r[1-9][0-9]*',source_key):
            record=self.action_review(source_key);plan=record['effective_plan']
        else:
            record=self.action_plan(source_key);plan=record['action_plan']
        return {'source_key':source_key,**suggest(plan)}

    def revise_actions(self,base_plan_key,expected_revision,changes,actor,reason,*,reapplication_provenance=None):
        if type(expected_revision) is not int or expected_revision<0:raise ConfigurationError('Revisão esperada inválida')
        if not isinstance(actor,str) or not actor.strip() or len(actor)>120 or not isinstance(reason,str) or not reason.strip() or len(reason)>2000:raise ConfigurationError('Informe responsável e motivo da revisão (até 120/2000 caracteres)')
        limit=2000 if reapplication_provenance is not None else 100
        if not isinstance(changes,list) or not 1<=len(changes)<=limit:raise ConfigurationError(f'Envie de 1 a {limit} ajustes')
        with self.lock:
            base=self.action_plan(base_plan_key);plan=base['action_plan']
            history=self.action_review_history(base_plan_key)
            if expected_revision!=history['latest_revision']:raise Conflict('Há uma revisão mais recente. Carregue-a antes de salvar novos ajustes.')
            previous=self.action_review(history['revisions'][-1]['key']) if history['revisions'] else None
            current={e['key']:copy.deepcopy(e) for e in previous['review']['edits']} if previous else {}
            revision=expected_revision+1;at=datetime.now(timezone.utc).isoformat();operations=[];touched=set()
            for raw in changes:
                if isinstance(raw,dict) and raw.get('kind')=='remove':
                    if set(raw)!={'kind','edit_key'} or raw['edit_key'] not in current:raise ConfigurationError('Ajuste a restaurar não existe nesta revisão')
                    key=raw['edit_key'];before=current.pop(key);operations.append({'operation':'remove','before':before})
                else:
                    change=normalize_change(plan,raw);key=edit_key(change)
                    before=current.get(key);current[key]={'key':key,'change':change,'actor':actor.strip(),'reason':reason.strip(),'created_at':at,'introduced_revision':revision}
                    if reapplication_provenance is not None:
                        if key not in reapplication_provenance:raise ConfigurationError('Ajuste sem proveniência de reaplicação')
                        current[key]['reapplication']=copy.deepcopy(reapplication_provenance[key])
                    operations.append({'operation':'set','before':copy.deepcopy(before),'after':copy.deepcopy(current[key])})
                if key in touched:raise ConfigurationError('O mesmo ajuste foi enviado mais de uma vez')
                touched.add(key)
            review={'format':REVIEW_METHOD,'base_plan_key':base_plan_key,'base_plan_sha256':digest(plan),
                    'candidate_sha256':plan['candidate_sha256'],'revision':revision,'parent_revision':expected_revision,
                    'parent_sha256':previous['sha256'] if previous else None,'actor':actor.strip(),'reason':reason.strip(),
                    'created_at':at,'operations':operations,'edits':sorted(current.values(),key=lambda e:e['key'])}
            candidate=self.candidate(base['candidate_key']);effective=materialize_review(plan,candidate,review)
            key=base_plan_key+f'-r{revision}'
            record={'key':key,'id':base_plan_key,'revision':revision,'name':'Revisão manual do plano',
                    'review':review,'effective_plan':effective,'sha256':digest({'review':review,'effective_plan':effective})}
            return self._write('action_reviews',key,record)

    def review_sources(self):
        rows=[]
        with self.lock:
            for path in (self.root/'action_reviews').glob('*.json'):
                record=self.read('action_reviews',path.stem)
                if record['sha256']!=digest({'review':record['review'],'effective_plan':record['effective_plan']}):raise ConfigurationError('Fonte de ajustes tem hash inválido')
                r=record['review'];plan=record['effective_plan']
                rows.append({'key':record['key'],'base_plan_key':r['base_plan_key'],'revision':r['revision'],'actor':r['actor'],
                             'reason':r['reason'],'created_at':r['created_at'],'active_edits':len(r['edits']),
                             'map_id':plan['map']['id'],'map_revision':plan['map']['revision']})
        newest={}
        for row in rows:newest[row['base_plan_key']]=max(newest.get(row['base_plan_key'],0),row['revision'])
        for row in rows:row['is_latest']=row['revision']==newest[row['base_plan_key']]
        return sorted(rows,key=lambda r:(r['created_at'],r['revision']),reverse=True)

    def _plan_snapshot(self,plan):
        p=plan['map'];key=digest(p['id'])[:32]+f"-r{p['revision']}";record=self.read('maps',key)
        checksum=digest(record['snapshot'])
        if checksum!=record['sha256'] or checksum!=p.get('source_snapshot_sha256'):raise ConfigurationError('Snapshot integral da reaplicação não confere')
        return record['snapshot']

    def preview_reapplication(self,source_review_key,destination_plan_key):
        with self.lock:
            source=self.action_review(source_review_key);source_base=self.action_plan(source['review']['base_plan_key'])
            destination=self.action_plan(destination_plan_key)
            if source_base['key']==destination['key']:raise ConfigurationError('Escolha um plano de outro candidato como destino')
            history=self.action_review_history(destination_plan_key)
            target_review=self.action_review(history['revisions'][-1]['key']) if history['revisions'] else None
            snapshot=self._plan_snapshot(source_base['action_plan'])
            other=snapshot if source_base['action_plan']['map']==destination['action_plan']['map'] else self._plan_snapshot(destination['action_plan'])
            report=analyze_reapplication(source,source_base['action_plan'],self.candidate(source_base['candidate_key']),snapshot,
                destination['action_plan'],self.candidate(destination['candidate_key']),other,target_review)
            report['destination_plan_key']=destination_plan_key
            key=digest(report);record={'key':key,'id':key,'revision':1,'sha256':digest(report),'report':report}
            return self._write('reapplications',key,record)

    def reapplication(self,key):
        record=self.read('reapplications',key)
        if record['sha256']!=digest(record['report']):raise ConfigurationError('Prévia de reaplicação difere do hash salvo')
        return record

    def apply_reapplication(self,report_key,row_ids,actor,reason):
        if not isinstance(row_ids,list) or not row_ids or any(not isinstance(x,str) for x in row_ids) or len(set(row_ids))!=len(row_ids):raise ConfigurationError('Selecione ajustes compatíveis, sem duplicações')
        with self.lock:
            saved=self.reapplication(report_key);report=saved['report']
            source=self.action_review(report['source_review_key'])
            if source['sha256']!=report['source_review_sha256']:raise Conflict('A fonte não corresponde à prévia')
            destination=self.action_plan(report['destination_plan_key'])
            if digest(destination['action_plan'])!=report['destination_plan_sha256']:raise Conflict('O plano de destino mudou; refaça a prévia')
            history=self.action_review_history(destination['key'])
            expected=report['expected_destination_revision']
            latest=history['revisions'][-1]['sha256'] if history['revisions'] else None
            if history['latest_revision']!=expected or latest!=report['expected_destination_review_sha256']:raise Conflict('O destino tem uma revisão mais recente. Refaça a prévia antes de aplicar.')
            verified=self.preview_reapplication(source['key'],destination['key'])
            if verified['sha256']!=saved['sha256']:raise Conflict('As dependências da prévia mudaram. Confira uma nova prévia antes de aplicar.')
            rows={r['id']:r for r in report['rows']}
            if any(key not in rows or rows[key]['status']!='compatible' for key in row_ids):raise ConfigurationError('Há ajuste inexistente, já presente ou em conflito na seleção')
            changes=[];provenance={}
            for key in row_ids:
                row=rows[key];change=row['destination_change'];changes.append(change);entry=row['source_edit']
                provenance[edit_key(change)]={'report_key':report_key,'report_sha256':saved['sha256'],
                    'source_review_key':source['key'],'source_review_sha256':source['sha256'],'source_edit_key':entry['key'],
                    'source_actor':entry['actor'],'source_reason':entry['reason']}
            return self.revise_actions(destination['key'],expected,changes,actor,reason,reapplication_provenance=provenance)

    def _check_persistent_sources(self,config):
        if persistent_sources(config.adjustments):
            from .sectioning import validate_settings
            from .scripting import validate_settings as validate_editorial
            validate_settings(config.document.get('sections'));validate_editorial(config.document,required=True)
        for source in persistent_sources(config.adjustments):
            record=self.action_review(source['source_review_key'])
            if record['sha256']!=source['source_review_sha256']:raise ConfigurationError('A fonte manual não confere com o hash fixado na configuração: '+source['id'])

    def _next_adjustments_configuration(self,base,adjustments_text,reason):
        parsed=tomllib.loads(adjustments_text);revision=parsed['revision']
        text=set_toml(base['toml'],'','revision',base['revision']+1)
        text=set_toml(text,'','change_note',reason.strip())
        text=set_toml(text,'adjustments','revision',revision)
        text=set_toml(text,'adjustments','file',f"ajustes/{digest(parsed['id'])[:16]}-r{revision}.toml")
        return self.import_configuration(text,adjustments_text)

    def configure_manual_source(self,base_key,reason,*,source_review_key=None,entry_id=None,enabled=True):
        if not isinstance(reason,str) or not reason.strip() or len(reason)>2000 or type(enabled) is not bool:raise ConfigurationError('Informe motivo e ativação válidos')
        if (source_review_key is None)==(entry_id is None):raise ConfigurationError('Informe uma revisão para vincular OU uma fonte existente para ativar/desativar')
        with self.lock:
            base,config=self.configuration(base_key)
            latest=max(r['revision'] for r in self.catalogue(kinds=('configurations',))['configurations'] if r['id']==base['id'])
            if base['revision']!=latest:raise Conflict('Há uma configuração mais recente. Carregue-a antes de alterar o vínculo.')
            if source_review_key is not None:
                review=self.action_review(source_review_key)
                identifier='manual-'+digest(review['review']['base_plan_key'])[:24]
                entry={'kind':'manual_review_source','id':identifier,'enabled':enabled,'source_review_key':source_review_key,
                       'source_review_sha256':review['sha256'],'reason':reason.strip()}
            else:
                matches=[e for e in persistent_sources(config.adjustments,False) if e['id']==entry_id]
                if len(matches)!=1:raise ConfigurationError('Fonte manual não pertence à configuração')
                entry=matches[0];entry.update(enabled=enabled,reason=reason.strip())
            previous=config.adjustments
            text=base.get('adjustments_toml') or ('# Conjunto versionado de ajustes do projeto.\nschema_version = 1\nid = '+json.dumps('ajustes-'+digest(base['id'])[:16])+'\nrevision = 0\n')
            parsed=tomllib.loads(text)
            if parsed.get('schema_version',1)!=1:raise ConfigurationError('Esquema do conjunto de ajustes não suportado')
            if not isinstance(parsed.get('id'),str) or not parsed['id']:
                text=set_toml(text,'','id','ajustes-'+digest(base['id'])[:16]);parsed=tomllib.loads(text)
            maximum=parsed['revision']
            for row in self.catalogue(kinds=('configurations',))['configurations']:
                archived=self.read('configurations',row['key']).get('adjustments_toml')
                other=tomllib.loads(archived) if archived else {}
                if other.get('id')==parsed['id']:maximum=max(maximum,other['revision'])
            text=set_toml(text,'','revision',maximum+1)
            text=update_entry(text,entry,set_toml)
            return self._next_adjustments_configuration(base,text,reason)

    def _generate_persistent(self,candidate_key,config):
        sources=persistent_sources(config.adjustments)
        result={'status':'completed','sources':sources,'comparisons':[],'rows':[],
                'counts':{'applied':0,'already_present':0,'conflict':0},'action_plan_key':None,'review_key':None}
        if not sources:return result
        self._check_persistent_sources(config)
        destination=self.prepare_actions(candidate_key);result['action_plan_key']=destination['key']
        for source in sources:
            comparison=self.preview_reapplication(source['source_review_key'],destination['key'])
            result['comparisons'].append({'source_id':source['id'],'report_key':comparison['key'],'sha256':comparison['sha256']})
            for row in comparison['report']['rows']:
                result['rows'].append({'source_id':source['id'],'report_key':comparison['key'],'report_sha256':comparison['sha256'],
                                       'row':copy.deepcopy(row)})
        grouped={}
        for item in result['rows']:
            row=item['row']
            if row['status']=='compatible':grouped.setdefault(edit_key(row['destination_change']),[]).append(item)
        for group in grouped.values():
            if len(group)>1:
                for item in group:item['row'].update(status='conflict',reason_code='overlapping_configured_sources')
        compatible=[i for i in result['rows'] if i['row']['status']=='compatible']
        history=self.action_review_history(destination['key'])
        if compatible:
            changes=[];provenance={}
            for item in compatible:
                row=item['row'];report=self.reapplication(item['report_key'])['report'];entry=row['source_edit'];change=row['destination_change']
                changes.append(change);provenance[edit_key(change)]={'report_key':item['report_key'],'report_sha256':item['report_sha256'],
                    'source_review_key':report['source_review_key'],'source_review_sha256':report['source_review_sha256'],
                    'source_edit_key':entry['key'],'source_actor':entry['actor'],'source_reason':entry['reason']}
            with self.lock:
                # Replay every source/dependency immediately before the one atomic
                # revision; never apply sequential sources with hidden precedence.
                self._check_persistent_sources(config)
                for source,reference in zip(sources,result['comparisons']):
                    fresh=self.preview_reapplication(source['source_review_key'],destination['key'])
                    if fresh['sha256']!=reference['sha256']:raise Conflict('O destino ou as dependências mudaram durante a consolidação')
                saved=self.revise_actions(destination['key'],history['latest_revision'],changes,'novo_empacotador:auto',
                    'Reaplicação das fontes fixadas na configuração '+config.document['id']+' r'+str(config.document['revision']),reapplication_provenance=provenance)
            result['review_key']=saved['key'];result['counts']['applied']=len(compatible)
        elif history['revisions']:result['review_key']=history['revisions'][-1]['key']
        result['counts']['already_present']=sum(i['row']['status']=='already_present' for i in result['rows'])
        result['counts']['conflict']=sum(i['row']['status']=='conflict' for i in result['rows'])
        if result['counts']['conflict']:result['status']='completed_with_conflicts'
        return result

    def generation(self,candidate_key):
        candidate=self.candidate(candidate_key)
        if not self._path('generations',candidate_key).exists():return {'generation':{'status':'not_recorded','candidate_key':candidate_key},'sha256':None}
        record=self.read('generations',candidate_key)
        if record['sha256']!=digest(record['generation']) or record['generation']['candidate_sha256']!=digest(candidate):raise ConfigurationError('Manifesto de geração não confere')
        return record
