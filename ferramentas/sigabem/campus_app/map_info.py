"""Human-readable map information generated from the same manifest as the app.

Enrich an existing frozen ZIP without rebuilding the graph or synthesizing audio.
Usage: python map_info.py INPUT.zip OUTPUT.zip --version NEW_VERSION
"""
import argparse
import hashlib
import json
import zipfile
from datetime import datetime, timezone
from pathlib import Path


def describe(m):
    info = m.get('map_info') or {}
    rows = [
        ('Nome do mapa', m.get('map_name') or m.get('title') or m['package_id']),
        ('Local', info.get('location', 'Não informado')),
        ('Instituição', info.get('institution', 'Não informada')),
        ('Versão do pacote', m['package_version']),
        ('Criação deste pacote (ISO 8601)', info.get('created_at', m.get('generated_at', 'Não informada'))),
        ('Revisão do mapa de origem', m.get('source_revision', 'Não informada')),
        ('Situação', m.get('publication_status', 'Não informada')),
        ('Descrição', info.get('description', 'Não informada')),
    ]
    for label, key in [('Pontos de interesse', 'pois'), ('Rotas', 'routes'), ('Trechos com roteiro', 'sections'), ('Instruções', 'instructions'), ('Gravações', 'audio'), ('Segmentos da rede incluídos', 'segments')]:
        rows.append((label, len(m.get(key, []))))
    if m.get('compatibility'):
        rows.extend([('Formato do bundle', m['schema_version']), ('Aplicativo mínimo', 'SigaBem ' + m['compatibility']['min_app_version']), ('Recursos necessários', ', '.join(m['compatibility']['required_features']))])
    if m.get('voice_info'):
        voice = m['voice_info']
        rows.extend([('Voz', voice['name']), ('Idioma da voz', voice['locale']), ('Motor de síntese', voice['engine']), ('Licença do modelo', voice['license']), ('Atribuição', voice['attribution']), ('Uso da voz', voice['use_restriction']), ('Fonte da voz', voice['source_url'])])
    text = 'SigaBem — Informações do mapa\n\n' + '\n'.join(f'{k}: {v}' for k, v in rows)
    text += '\n\nROTAS INCLUÍDAS\n'
    for route in m['routes']:
        kind = ('Orientação' if route.get('status') == 'approved' and route.get('eligible')
                else 'Teste da interface' if m.get('publication_status') == 'interface_test' and route.get('interface_test') and route.get('instruction_ids')
                else 'Somente consulta')
        text += f"\n{route['id']} — {route['title']} — {kind}"
    return text + '\n\nAs contagens correspondem ao conteúdo deste pacote, não necessariamente ao campus inteiro.\nO status de teste não significa validação do percurso em campo.\n'


def enrich(source, target, version):
    if source.resolve() == target.resolve() or target.exists():
        raise ValueError('Use um novo arquivo de saída; versões existentes não são sobrescritas.')
    with zipfile.ZipFile(source) as z:
        if z.testzip() is not None:
            raise ValueError('ZIP de origem corrompido')
        m = json.loads(z.read('manifest.json'))
        if m['package_id'] != 'gragoata-interface-test-ab':
            raise ValueError('Este enriquecedor é específico do piloto A-B do Gragoatá.')
        if version == m['package_version']:
            raise ValueError('Nova versão obrigatória ao alterar o pacote')
        for a in m['audio']:
            if hashlib.sha256(z.read(a['path'])).hexdigest() != a['sha256']:
                raise ValueError('Hash do áudio inválido: ' + a['id'])
        now = datetime.now(timezone.utc).isoformat()
        m['package_version'] = version
        m['generated_at'] = now
        m['map_info'] = {
            'location': 'Campus do Gragoatá, Niterói — RJ, Brasil',
            'institution': 'Universidade Federal Fluminense (UFF)',
            'created_at': now,
            'description': 'Pacote de teste da interface entre as entradas dos Blocos A e B. Três alternativas para consulta; a rota A-B-1 contém roteiro e áudios para o teste. Base cartográfica preservada na revisão ' + str(m['source_revision']) + '.',
        }
        target.parent.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(target, 'x', zipfile.ZIP_DEFLATED) as out:
            for entry in z.infolist():
                if entry.filename not in ('manifest.json', 'MAPA.txt'):
                    out.writestr(entry, z.read(entry))
            out.writestr('manifest.json', json.dumps(m, ensure_ascii=False, indent=2))
            out.writestr('MAPA.txt', describe(m))
    with zipfile.ZipFile(target) as z:
        assert z.testzip() is None
        assert z.read('MAPA.txt').decode('utf-8') == describe(json.loads(z.read('manifest.json')))
    return {'file': str(target), 'version': version, 'bytes': target.stat().st_size, 'sha256': hashlib.sha256(target.read_bytes()).hexdigest()}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('target', type=Path)
    parser.add_argument('--version', required=True)
    args = parser.parse_args()
    print(json.dumps(enrich(args.source, args.target, args.version), ensure_ascii=False))
