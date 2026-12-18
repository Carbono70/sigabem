"""Local new-packager workspace; independent of legacy servers and stores."""
from __future__ import annotations
import argparse
import base64
import json
import math
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import sys
import tomllib
from urllib.parse import urlsplit

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from novo_empacotador import __version__
from novo_empacotador.config import ConfigurationError
from novo_empacotador.workspace import Workspace, Conflict
from novo_empacotador.model import graph_from_snapshot
from novo_empacotador.editor_library import EditorLibrary, configured_editor_directory
from novo_empacotador.consumer_testing import TestBusy

BASE = Path(__file__).resolve().parent
ROOT = BASE.parents[2]
MAX_BODY = 32*1024*1024


def parse_request_json(raw):
    """Reject ambiguous objects and constants outside the JSON standard."""
    def object_pairs(pairs):
        value = {}
        for key, item in pairs:
            if key in value:
                raise ConfigurationError('JSON contém campo duplicado: '+key)
            value[key] = item
        return value

    def invalid_constant(value):
        raise ConfigurationError('JSON contém número inválido: '+value)

    def finite_float(value):
        number = float(value)
        if not math.isfinite(number):
            raise ConfigurationError('JSON contém número fora da faixa finita')
        return number

    return json.loads(raw, object_pairs_hook=object_pairs, parse_constant=invalid_constant, parse_float=finite_float)


def make_server(workspace, port=0, editor_library=None, audio_builds=None):
    from novo_empacotador.audio_builds import AudioBuilds
    def recorded_builds():
        nonlocal audio_builds
        if audio_builds is None: audio_builds = AudioBuilds(workspace)
        return audio_builds
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def send(self, status, value, content_type="application/json; charset=utf-8",connect_origin=None):
            data = json.dumps(value, ensure_ascii=False, allow_nan=False).encode() if content_type.startswith("application/json") else value
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Security-Policy", "default-src 'self'; script-src 'self'; style-src 'self'; connect-src 'self'"+(' '+connect_origin if connect_origin else '')+"; img-src 'self' data:; object-src 'none'; base-uri 'none'; frame-ancestors 'none'")
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            if self.headers.get('Host') not in {f'127.0.0.1:{self.server.server_port}',f'localhost:{self.server.server_port}'}:
                return self.send(403, {'error':'Host local não autorizado'})
            path = urlsplit(self.path).path
            try:
                if path in ('/publicar','/publisher.js'):
                    from novo_empacotador.publisher_page import assets
                    bundle=assets()
                    return self.send(200,bundle['html'] if path=='/publicar' else bundle['script'],'text/html; charset=utf-8' if path=='/publicar' else 'text/javascript; charset=utf-8',connect_origin=bundle['origin'])
                static = {"/": ("index.html", "text/html; charset=utf-8"),
                          "/gerar-audios": ("audio-builds.html", "text/html; charset=utf-8"),
                          "/audio-builds.js": ("audio-builds.js", "text/javascript; charset=utf-8"),
                          "/documentacao": ("documentation.html", "text/html; charset=utf-8"),
                          "/documentation.js": ("documentation.js", "text/javascript; charset=utf-8"),
                          "/app.js": ("app.js", "text/javascript; charset=utf-8"),
                          "/review-queue.js": ("review-queue.js", "text/javascript; charset=utf-8"),
                          "/saved-narratives.js": ("saved-narratives.js", "text/javascript; charset=utf-8"),
                          "/saved-inspections.js": ("saved-inspections.js", "text/javascript; charset=utf-8"),
                          "/saved-dossiers.js": ("saved-dossiers.js", "text/javascript; charset=utf-8"),
                          "/style.css": ("style.css", "text/css; charset=utf-8")}
                if path in static:
                    filename, mime = static[path]
                    return self.send(200, (BASE/"web"/filename).read_bytes(), mime)
                release_parts=path.strip('/').split('/')
                if len(release_parts)==4 and release_parts[:2]==['api','screen-reader-packages'] and release_parts[3] in ('archive','report'):
                    from novo_empacotador.screen_reader_archive import build_from_workspace
                    receipt,data=build_from_workspace(workspace,release_parts[2])
                    return self.send(200,data,'application/zip') if release_parts[3]=='archive' else self.send(200,receipt)
                if len(release_parts)==3 and release_parts[:2]==['api','audio-builds']:
                    return self.send(200,recorded_builds().get(release_parts[2]))
                if len(release_parts)==4 and release_parts[:2]==['api','audio-builds'] and release_parts[3]=='report':
                    return self.send(200,recorded_builds().report(release_parts[2]))
                if len(release_parts)==4 and release_parts[:2]==['api','audio-builds'] and release_parts[3]=='archive':
                    return self.send(200,recorded_builds().archive(release_parts[2]),'application/zip')

                if len(release_parts)==3 and release_parts[:2]==['api','release-candidates']:
                    return self.send(200,workspace.release_candidate(release_parts[2]))
                if len(release_parts)==3 and release_parts[:2]==['api','release-checks']:
                    return self.send(200,workspace.release_check(release_parts[2]))
                if len(release_parts)==3 and release_parts[:2]==['api','release-test-jobs']:
                    return self.send(200,workspace.release_tests.job(release_parts[2]))
                if len(release_parts)==4 and release_parts[:2]==['api','release-candidates'] and release_parts[3]=='checks':
                    return self.send(200,workspace.release_check_history(release_parts[2]))
                if len(release_parts)==5 and release_parts[:2]==['api','release-checks'] and release_parts[3]=='evidence':
                    return self.send(200,workspace.release_evidence(release_parts[2],release_parts[4]),'image/png')
                if len(release_parts)==4 and release_parts[:2]==['api','release-candidates'] and release_parts[3]=='archive':
                    return self.send(200,workspace.release_candidate_bytes(release_parts[2]),'application/zip')
                if len(release_parts)==4 and release_parts[:2]==['api','release-candidates'] and release_parts[3]=='status':
                    return self.send(200,workspace.release_status(release_parts[2]))
                if path == '/api/documentation':
                    from novo_empacotador.documentation import catalogue
                    return self.send(200,catalogue())
                if path.startswith('/api/documentation/'):
                    from novo_empacotador.documentation import document
                    return self.send(200,document(path[len('/api/documentation/'):]))
                if path == "/api/health":
                    return self.send(200, {"service": "novo-empacotador", "version": __version__, "workspace": str(workspace.root), "target": "homologation"})
                if path == "/api/catalogue":
                    return self.send(200, workspace.catalogue())
                if path == '/api/editor/versions':
                    if editor_library is None:
                        raise ConfigurationError('Origem do Editor não configurada nesta instância')
                    return self.send(200, editor_library.versions())
                if path == "/api/template":
                    folder = ROOT/"dados/documentacao/novo-empacotador"
                    text = (folder/"Exemplo-configuracao-apoio-visual-v5.toml").read_text(encoding="utf-8-sig")
                    ref = tomllib.loads(text)["adjustments"]["file"]
                    return self.send(200, {"toml": text, "adjustments_toml": (folder/ref).read_text(encoding="utf-8-sig")})
                parts = path.strip("/").split("/")
                if len(parts)==3 and parts[:2]==['api','access-suitability']:
                    return self.send(200,workspace.access_suitability(parts[2]))
                if len(parts)==3 and parts[:2]==['api','access-choices']:
                    return self.send(200,workspace.access_choices(parts[2]))
                if len(parts)==3 and parts[:2]==['api','configuration-migrations']:
                    return self.send(200,workspace.configuration_migration(parts[2]))
                if len(parts)==3 and parts[:2]==['api','editorial-review-context']:
                    from urllib.parse import parse_qs
                    query=parse_qs(urlsplit(self.path).query)
                    return self.send(200,workspace.editorial_review_context(parts[2],int(query.get('offset',['0'])[0]),int(query.get('limit',['50'])[0])))
                if len(parts)==3 and parts[:2]==['api','editorial-reviews']:
                    return self.send(200,workspace.editorial_review(parts[2]))
                if len(parts)==3 and parts[:2]==['api','package-review-context']:
                    from urllib.parse import parse_qs
                    query=parse_qs(urlsplit(self.path).query)
                    return self.send(200,workspace.package_review_context(parts[2],int(query.get('offset',['0'])[0]),int(query.get('limit',['30'])[0])))
                if len(parts)==3 and parts[:2]==['api','package-reviews']:
                    return self.send(200,workspace.package_review(parts[2]))
                if len(parts)==3 and parts[:2]==['api','non-audio-finalization']:
                    from urllib.parse import parse_qs
                    query=parse_qs(urlsplit(self.path).query)
                    if set(query)-{'review_key'} or len(query.get('review_key',[]))>1:raise ConfigurationError('Informe uma única revisão salva')
                    return self.send(200,workspace.non_audio_finalization(parts[2],query.get('review_key',[None])[0]))
                if len(parts)==3 and parts[:2]==['api','package-files']:
                    return self.send(200,workspace.package_files(parts[2]))
                if len(parts)==3 and parts[:2]==['api','distribution-plan']:
                    return self.send(200,workspace.distribution_plan(parts[2]))
                if len(parts)==3 and parts[:2]==['api','manifest-validation']:
                    return self.send(200,workspace.manifest_validation(parts[2]))
                if len(parts)==3 and parts[:2]==['api','package-readiness']:

                    from novo_empacotador.package_readiness import report
                    return self.send(200,report(workspace.package_preparation(parts[2])))
                if len(parts)==3 and parts[:2]==['api','guidance-review-context']:
                    return self.send(200,workspace.guidance_review_context(parts[2]))
                if len(parts)==3 and parts[:2]==['api','guidance-reviews']:
                    return self.send(200,workspace.guidance_review(parts[2]))
                if len(parts)==3 and parts[:2]==['api','map-assets']:
                    return self.send(200,workspace.map_assets(parts[2]))
                if len(parts)==4 and parts[:2]==['api','map-assets'] and parts[3]=='photo':
                    return self.send(200,workspace.map_photo_bytes(parts[2]),'image/jpeg')
                if len(parts)==3 and parts[:2]==['api','package-preparations']:
                    return self.send(200,workspace.package_preparation(parts[2]))
                if len(parts)==3 and parts[:2]==['api','package-history']:
                    return self.send(200,workspace.package_history(parts[2]))
                if len(parts)==3 and parts[:2]==['api','adaptations']:
                    return self.send(200,workspace.adaptation(parts[2]))
                if len(parts)==3 and parts[:2]==['api','operational-contract']:
                    from novo_empacotador.operational_metadata import contract_plan
                    return self.send(200,contract_plan(workspace.candidate(parts[2])))
                if len(parts)==3 and parts[:2]==['api','generations']:
                    return self.send(200,workspace.generation(parts[2]))
                if len(parts)==3 and parts[:2]==['api','configuration-adjustments']:
                    record,_=workspace.configuration(parts[2])
                    if not record.get('adjustments_toml'):raise ConfigurationError('Esta configuração não possui conjunto de ajustes')
                    return self.send(200,record['adjustments_toml'].encode('utf-8'),'application/toml; charset=utf-8')
                if path=='/api/reapplication-sources':
                    return self.send(200,workspace.review_sources())
                if len(parts)==3 and parts[:2]==['api','reapplications']:
                    return self.send(200,workspace.reapplication(parts[2]))
                if len(parts)==3 and parts[:2]==['api','checkpoint-suggestions']:
                    return self.send(200,workspace.checkpoint_suggestions(parts[2]))
                if len(parts)==3 and parts[:2]==['api','action-review-history']:
                    return self.send(200,workspace.action_review_history(parts[2]))
                if len(parts)==3 and parts[:2]==['api','action-reviews']:
                    return self.send(200,workspace.action_review(parts[2]))
                if len(parts)==3 and parts[:2]==['api','action-plans']:
                    return self.send(200,workspace.action_plan(parts[2]))
                if len(parts)==3 and parts[:2]==['api','narrative-review-queue']:
                    return self.send(200,workspace.narrative_review_queue(parts[2]))
                if len(parts)==3 and parts[:2]==['api','narrative-history']:
                    from urllib.parse import parse_qs
                    query=parse_qs(urlsplit(self.path).query,keep_blank_values=True)
                    if set(query)-{'review_key'} or 'review_key' in query and (len(query['review_key'])!=1 or not query['review_key'][0]):
                        raise ConfigurationError('Consulta de narrativas inválida')
                    return self.send(200,workspace.narrative_history(parts[2],query.get('review_key',[None])[0]))
                if len(parts)==3 and parts[:2]==['api','narratives']:
                    return self.send(200,workspace.narrative(parts[2]))
                if len(parts)==3 and parts[:2]==['api','inspection-history']:
                    return self.send(200,workspace.inspection_history(parts[2]))
                if len(parts)==3 and parts[:2]==['api','dossier-history']:
                    from urllib.parse import parse_qs
                    query=parse_qs(urlsplit(self.path).query,keep_blank_values=True)
                    if set(query)-{'assessment_key','comparison_key'} or any(len(v)!=1 or not v[0] for v in query.values()):raise ConfigurationError('Consulta de dossiês inválida')
                    return self.send(200,workspace.dossier_history(parts[2],query.get('assessment_key',[None])[0],query.get('comparison_key',[None])[0]))
                if len(parts)==3 and parts[:2]==['api','inspections']:
                    return self.send(200,workspace.inspection(parts[2]))
                if len(parts)==3 and parts[:2]==['api','inspection-disposition']:
                    from urllib.parse import parse_qs
                    query=parse_qs(urlsplit(self.path).query)
                    if set(query)-{'assessment_key'} or len(query.get('assessment_key',[]))>1:
                        raise ConfigurationError('Informe uma única avaliação salva para a inspeção')
                    return self.send(200,workspace.inspection_disposition(parts[2],query.get('assessment_key',[None])[0]))
                if len(parts)==3 and parts[:2]==['api','inspection-review-history']:
                    return self.send(200,workspace.inspection_review_history(parts[2]))
                if len(parts)==3 and parts[:2]==['api','inspection-reviews']:
                    return self.send(200,workspace.inspection_review(parts[2]))
                if path == '/api/inspection-sources':
                    return self.send(200,workspace.inspection_sources())
                if len(parts)==3 and parts[:2]==['api','inspection-comparisons']:
                    return self.send(200,workspace.inspection_comparison(parts[2]))
                if len(parts)==3 and parts[:2]==['api','dossiers']:
                    return self.send(200,workspace.dossier(parts[2]))
                if len(parts)==4 and parts[:2]==['api','dossiers'] and parts[3]=='archive':
                    return self.send(200,workspace.dossier_archive(parts[2]),'application/zip')
                if path == '/api/consumer-test-environment':
                    return self.send(200,workspace.consumer_tests.environment())
                if len(parts)==3 and parts[:2]==['api','consumer-tests']:
                    return self.send(200,workspace.consumer_tests.job(parts[2]))
                if len(parts)==3 and parts[:2]==['api','consumer-test-runs']:
                    return self.send(200,workspace.consumer_tests.record(parts[2]))
                if len(parts)==3 and parts[:2]==['api','consumer-test-history']:
                    return self.send(200,workspace.consumer_tests.history(parts[2]))
                if len(parts)==4 and parts[:2]==['api','consumer-test-evidence']:
                    return self.send(200,workspace.consumer_tests.evidence(parts[2],parts[3]),'image/png')
                if len(parts)==3 and parts[:2]==['api','homologation-preview']:
                    return self.send(200,workspace.export_homologation(parts[2]))
                if len(parts)==3 and parts[:2]==['api','cut-history']:
                    return self.send(200,workspace.cut_history(parts[2]))
                if len(parts)==3 and parts[:2]==['api','cut-reviews']:
                    return self.send(200,workspace.cut_review(parts[2]))
                if len(parts)==3 and parts[:2]==['api','editorials']:
                    return self.send(200,workspace.editorial(parts[2]))
                if len(parts) == 3 and parts[:2] == ['api','preparations']:
                    return self.send(200,workspace.preparation(parts[2]))
                if len(parts) == 3 and parts[:2] == ['api', 'map-view']:
                    record = workspace.read('maps', parts[2])
                    record['snapshot'] = {k:record['snapshot'][k] for k in
                        ('project_id','project_name','revision','nodes','segments','pois','localities','access_services','import_issues','locality_relations')
                        if k in record['snapshot']}
                    record['view_only'] = True
                    return self.send(200, record)
                if len(parts) == 3 and parts[:2] == ["api", "jobs"]:
                    return self.send(200, workspace.job(parts[2]))
                if len(parts) == 3 and parts[:2] == ["api", "candidate-download"]:
                    return self.send(200, workspace.candidate(parts[2]))
                if len(parts) == 3 and parts[0] == "api" and parts[1] in {"maps", "configurations", "candidates"}:
                    record = workspace.read(parts[1], parts[2])
                    if parts[1] == "configurations":
                        record,_=workspace.configuration(parts[2])
                    elif parts[1] == "candidates":
                        workspace.candidate(parts[2])
                    return self.send(200, record)
                self.send(404, {"error": "Recurso não encontrado"})
            except (ConfigurationError, ValueError, KeyError) as exc:
                self.send(400, {"error": str(exc)})
            except OSError:
                self.send(500, {"error": "Não foi possível ler o arquivo local"})

        def do_POST(self):
            try:
                origin = self.headers.get("Origin")
                host = self.headers.get('Host')
                address = 'http://'+(host or '')
                if host not in {f'127.0.0.1:{self.server.server_port}',f'localhost:{self.server.server_port}'} or self.headers.get("X-SigaBem-Local") != "1" or (origin is not None and origin != address):
                    return self.send(403, {"error": "Use a interface local desta instância"})
                length = int(self.headers.get("Content-Length", "0"))
                request_url=urlsplit(self.path)
                if request_url.path=='/api/release-candidates':
                    from urllib.parse import parse_qs
                    from novo_empacotador.archive_import import MAX_BYTES
                    if not 0<length<=MAX_BYTES:return self.send(413,{'error':'Envie um ZIP de até 50 MiB'})
                    if self.headers.get('Content-Type')!='application/zip':return self.send(415,{'error':'Envie application/zip'})
                    query=parse_qs(request_url.query,strict_parsing=True)
                    if set(query)-{'preparation_key','review_key'} or any(len(v)!=1 for v in query.values()):raise ConfigurationError('Parâmetros de recebimento inválidos')
                    data=self.rfile.read(length)
                    if len(data)!=length:raise ConfigurationError('Envio incompleto do ZIP')
                    return self.send(201,workspace.register_release_candidate(query['preparation_key'][0],query.get('review_key',[None])[0],data))
                if not 0 < length <= MAX_BODY:
                    return self.send(413, {"error": "Arquivo vazio ou acima do limite de 32 MiB"})
                value = parse_request_json(self.rfile.read(length))
                if not isinstance(value, dict):
                    raise ConfigurationError("Envie um objeto JSON")
                path = urlsplit(self.path).path
                if path=='/api/audio-builds':
                    if set(value)!={'preparation_key'}:raise ConfigurationError('Informe somente a preparação registrada')
                    return self.send(202,recorded_builds().start(value['preparation_key']))
                if path=='/api/configurations/manual-source':
                    return self.send(201,workspace.configure_manual_source(value['base_key'],value['reason'],
                        source_review_key=value.get('source_review_key'),entry_id=value.get('entry_id'),enabled=value.get('enabled',True)))
                if path=='/api/reapplications/preview':
                    return self.send(201,workspace.preview_reapplication(value['source_review_key'],value['destination_plan_key']))
                if path=='/api/reapplications/apply':
                    return self.send(201,workspace.apply_reapplication(value['report_key'],value['row_ids'],value['actor'],value['reason']))
                if path == '/api/revise-actions':
                    return self.send(201,workspace.revise_actions(value['base_plan_key'],value['expected_revision'],value['changes'],value['actor'],value['reason']))
                if path == '/api/prepare-narrative':
                    if 'departure_handoffs' in value:
                        return self.send(201,workspace.prepare_narrative(value['base_plan_key'],value.get('review_key'),
                            departure_handoffs=value['departure_handoffs']))
                    return self.send(201,workspace.prepare_narrative(value['base_plan_key'],value.get('review_key')))
                if path == '/api/prepare-adaptation':
                    return self.send(201,workspace.prepare_adaptation(value['narrative_key']))
                if path == '/api/revise-package-review':
                    return self.send(201,workspace.revise_package_review(value['preparation_key'],value['expected_revision'],value['changes'],value['actor'],value['reason']))
                if path == '/api/check-release-candidate':
                    return self.send(202,workspace.release_tests.start(value['release_key'],value.get('consumer_target','homologation')))
                if path == '/api/cancel-release-test':
                    return self.send(200,workspace.release_tests.cancel(value['key']))
                if path == '/api/approve-release':
                    return self.send(201,workspace.approve_release(value['release_key'],value['check_key'],value['expected_revision'],value['status'],value['checks'],value['evidence'],value['actor'],value['reason']))
                if path == '/api/prepare-package':
                    return self.send(201,workspace.prepare_package(value['adaptation_key'],value['package_id'],value['package_version'],value['purpose'],value.get('asset_set_key'),value.get('guidance_review_key'),value.get('editorial_review_key')))
                if path == '/api/capture-map-assets':
                    return self.send(201,workspace.capture_map_assets(value['adaptation_key'],editor_library))
                if path == '/api/save-guidance-review':
                    return self.send(201,workspace.save_guidance_review(value['adaptation_key'],value['expected_revision'],value['changes'],value['actor'],value['reason']))
                if path == '/api/save-editorial-review':
                    return self.send(201,workspace.save_editorial_review(value['adaptation_key'],value['expected_revision'],value['changes'],value['actor'],value['reason']))
                if path == '/api/configuration-migrations/prepare':
                    return self.send(201,workspace.prepare_configuration_migration(value['source_toml'],value.get('adjustments_toml'),value.get('target_id'),value.get('target_revision')))
                if path == '/api/configuration-migrations/accept':
                    return self.send(201,workspace.accept_configuration_migration(value['migration_key']))
                if path == '/api/prepare-inspection':
                    return self.send(201,workspace.prepare_inspection(value['narrative_key']))
                if path == '/api/revise-inspection':
                    return self.send(201,workspace.revise_inspection(value['report_key'], value['expected_revision'],
                        value['changes'], value['actor'], value['reason']))
                if path == '/api/compare-inspections':
                    return self.send(201,workspace.prepare_inspection_comparison(value['source_key'], value['destination_key']))
                if path == '/api/prepare-dossier':
                    return self.send(201,workspace.prepare_dossier(value['inspection_key'], value.get('assessment_key'), value.get('comparison_key')))
                if path == '/api/check-dossier':
                    from novo_empacotador.dossier import validate, MAX_ARCHIVE
                    if not isinstance(value.get('base64'),str) or len(value['base64']) > (MAX_ARCHIVE+2)//3*4:
                        raise ConfigurationError('Informe ZIP de até 20 MiB codificado em base64')
                    return self.send(200,validate(base64.b64decode(value['base64'],validate=True)))
                if path == '/api/consumer-tests':
                    if set(value) != {'dossier_key'}: raise ConfigurationError('Teste aceita somente dossier_key; o alvo é a homologação local')
                    return self.send(202,workspace.consumer_tests.start(value['dossier_key']))
                if path == '/api/consumer-tests/cancel':
                    return self.send(200,workspace.consumer_tests.cancel(value['key']))
                if path == '/api/revise-cuts':
                    return self.send(201,workspace.revise_cuts(value['candidate_key'],value['expected_revision'],value['route_id'],value['offset'],value['operation'],value['actor'],value['reason']))
                if path == '/api/prepare-actions':
                    return self.send(201,workspace.prepare_actions(value['candidate_key']))
                if path == '/api/prepare-editorial':
                    return self.send(201,workspace.prepare_editorial(value['candidate_key']))
                if path == '/api/prepare-sections':
                    return self.send(201,workspace.prepare_sections(value['candidate_key']))
                if path == "/api/configurations":
                    return self.send(201, workspace.import_configuration(value["toml"], value.get("adjustments_toml")))
                if path == "/api/configurations/revise":
                    return self.send(201, workspace.revise_configuration(value["base_key"], value["changes"], value["reason"]))
                if path == "/api/maps":
                    return self.send(201, workspace.import_map(value["snapshot"]))
                if path == '/api/editor/import':
                    if editor_library is None:
                        raise ConfigurationError('Origem do Editor não configurada nesta instância')
                    snapshot = editor_library.import_snapshot(value['version_id'], value['expected_revision'])
                    record = workspace.import_map(snapshot)
                    return self.send(201, {k:v for k,v in record.items() if k != 'snapshot'})
                if path == "/api/maps/check":
                    record = workspace.read("maps", value["map_key"])
                    _, config = workspace.configuration(value["configuration_key"])
                    graph = graph_from_snapshot(record["snapshot"], config)
                    return self.send(200, {"nodes": len(graph.nodes), "segments": len(graph.edges), "issues": graph.issues,
                                          "meaning": "Conferência cartográfica; não é homologação de campo"})
                if path == "/api/jobs":
                    return self.send(202, workspace.start(value["map_key"], value["configuration_key"], value["pairs"]))
                if path == '/api/configured-pairs':
                    return self.send(200, workspace.preview_configured_pairs(value['map_key'], value['configuration_key']))
                if path == '/api/jobs/configured':
                    return self.send(202, workspace.start_configured(value['map_key'], value['configuration_key'], value['expected_plan_key']))
                if path == "/api/jobs/cancel":
                    return self.send(200, workspace.cancel(value["key"]))
                if path == "/api/choose":
                    return self.send(200, workspace.choose(value["candidate_key"], value["pair_id"], value.get("persistent"), value.get("temporary")))
                self.send(404, {"error": "Operação não encontrada"})
            except (Conflict, TestBusy) as exc:
                self.send(409, {"error": str(exc)})
            except (ConfigurationError, ValueError, KeyError, TypeError) as exc:
                self.send(400, {"error": str(exc)})
            except OSError:
                self.send(500, {"error": "Não foi possível gravar a revisão local"})
    return ThreadingHTTPServer(("127.0.0.1", port), Handler)


def main():
    parser = argparse.ArgumentParser(description="Novo Empacotador local, isolado da produção")
    parser.add_argument("--workspace", type=Path, default=ROOT/"dados/novo-empacotador")
    parser.add_argument("--port", type=int, default=0)
    parser.add_argument("--address-file", type=Path)
    parser.add_argument('--editor-directory', type=Path)
    args = parser.parse_args()
    workspace = Workspace(args.workspace)
    editor = EditorLibrary(args.editor_directory or configured_editor_directory(ROOT))
    server = make_server(workspace, args.port, editor)
    url = f"http://127.0.0.1:{server.server_address[1]}"
    if args.address_file:
        args.address_file.parent.mkdir(parents=True, exist_ok=True)
        args.address_file.write_text(json.dumps({"url": url, "workspace": str(workspace.root)}), encoding="utf-8")
    print(url, flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        workspace.consumer_tests.close()
        workspace.release_tests.close()
        server.server_close()


if __name__ == "__main__":
    main()
