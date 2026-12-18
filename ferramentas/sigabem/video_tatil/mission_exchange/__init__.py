"""Shared, domain-independent mission envelope. No network or map mutations."""
import hashlib
import io
import json
import re
import stat
import uuid
import zipfile
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath

FORMAT = 'gragoata-field'
VERSION = 2
MAX_PACKAGE = 200 * 1024**2
MAX_EXPANDED = 256 * 1024**2


def require(condition, message):
    if not condition:
        raise ValueError(message)


def now():
    return datetime.now(timezone.utc).isoformat()


def uid():
    return str(uuid.uuid4())


def encode(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False).encode('utf-8')


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def decode(raw):
    def pairs(items):
        result = {}
        for key, value in items:
            require(key not in result, 'Chave JSON repetida: ' + key)
            result[key] = value
        return result
    def invalid(value):
        raise ValueError('Número JSON inválido: ' + value)
    return json.loads(raw, object_pairs_hook=pairs, parse_constant=invalid)


def identifier(value):
    require(isinstance(value, str) and bool(re.fullmatch(r'[A-Za-z0-9_.:-]{1,180}', value)), 'Identificador inválido.')
    return value


def timestamp(value):
    require(isinstance(value, str) and len(value) <= 64, 'Data de coleta inválida.')
    try:
        parsed = datetime.fromisoformat(value.replace('Z', '+00:00'))
        require(parsed.tzinfo is not None, 'Informe o fuso horário da coleta.')
    except (ValueError, TypeError):
        raise ValueError('Data inválida; use ISO 8601 com fuso horário.') from None
    return value


def safe_name(name):
    require(isinstance(name, str) and 0 < len(name) <= 240, 'Nome de arquivo inválido.')
    require(not any(ord(c) < 32 for c in name), 'Nome de arquivo inválido.')
    p = PurePosixPath(name)
    require(not p.is_absolute() and '\\' not in name and ':' not in name and all(v not in ('', '.', '..') for v in name.split('/')), 'Caminho inseguro no ZIP.')
    return name


def pack(project_id, kind, module_id, files, package_id=None, created_at=None, module_version=1):
    require(kind in ('missions', 'results', 'review'), 'Tipo de pacote inválido.')
    identifier(project_id); identifier(module_id)
    require('manifest.json' not in files, 'Manifesto é reservado ao intercâmbio.')
    for name in files:
        safe_name(name)
    require(len(files) <= 4000 and sum(len(b) for b in files.values()) <= MAX_EXPANDED, 'Divida o pacote em missões menores.')
    require(type(module_version) is int and module_version in (1, 2, 3), 'Versão de módulo não suportada.')
    manifest = dict(format=FORMAT, schema_version=VERSION, module_id=module_id, module_version=module_version,
                    project_id=project_id, package_id=package_id or uid(), kind=kind,
                    created_at=created_at or now(), checksums={k:digest(v) for k,v in files.items()})
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w') as z:
        # Fixed ZIP timestamps/order make repeated exports byte-identical.
        for name, raw in [('manifest.json', encode(manifest)), *sorted(files.items())]:
            info = zipfile.ZipInfo(name, (2020, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED if name.endswith(('.json','.txt','.geojson')) else zipfile.ZIP_STORED
            z.writestr(info, raw)
    raw = buf.getvalue()
    require(len(raw) <= MAX_PACKAGE, 'O pacote excede 200 MB; divida por missão ou captura.')
    return raw


def unpack(source):
    if isinstance(source, Path):
        require(source.stat().st_size <= MAX_PACKAGE, 'O pacote excede 200 MB.')
    else:
        require(isinstance(source, bytes) and len(source) <= MAX_PACKAGE, 'O pacote excede 200 MB.')
        source = io.BytesIO(source)
    try:
        with zipfile.ZipFile(source) as z:
            infos = z.infolist()
            require(0 < len(infos) <= 4001, 'ZIP vazio ou com arquivos demais.')
            names = [i.filename for i in infos if not i.is_dir()]
            require(len(names) == len(set(names)), 'ZIP contém arquivos duplicados.')
            require(sum(i.file_size for i in infos) <= MAX_EXPANDED, 'Conteúdo descompactado excede 256 MB.')
            for i in infos:
                safe_name(i.filename.rstrip('/') if i.is_dir() else i.filename)
                require(not i.flag_bits & 1 and not stat.S_ISLNK(i.external_attr >> 16), 'ZIP criptografado ou com links não é aceito.')
            require('manifest.json' in names and z.getinfo('manifest.json').file_size <= 1024**2, 'Manifesto ausente ou grande demais.')
            manifest = decode(z.read('manifest.json'))
            require(isinstance(manifest, dict) and manifest.get('format') == FORMAT and manifest.get('schema_version') == VERSION, 'Use o contrato de missões v2. ZIPs legados de fotos/validação continuam no importador do Mapa.')
            require(type(manifest.get('module_version')) is int and manifest['module_version'] in (1,2,3) and manifest.get('kind') in ('missions','results','review'), 'Versão ou tipo de pacote não suportado.')
            for key in ('project_id','package_id','module_id'):
                identifier(manifest.get(key))
            timestamp(manifest.get('created_at'))
            checks = manifest.get('checksums')
            require(isinstance(checks,dict) and set(checks) == set(names)-{'manifest.json'}, 'O manifesto deve listar exatamente todos os arquivos.')
            files = {}
            for name, sha in checks.items():
                require(isinstance(sha,str) and re.fullmatch('[a-f0-9]{64}',sha), 'Hash inválido no manifesto.')
                data = z.read(name)
                require(digest(data) == sha, 'Arquivo danificado: ' + name)
                files[name] = data
            return manifest, files
    except (zipfile.BadZipFile, UnicodeError, json.JSONDecodeError, NotImplementedError) as exc:
        raise ValueError('Pacote inválido: ' + str(exc)) from exc
