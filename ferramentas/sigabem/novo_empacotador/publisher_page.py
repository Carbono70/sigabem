"""Serve the separately built publisher only while its sources still match."""
import hashlib,json,re
from pathlib import Path
from .config import ConfigurationError

BASE=Path(__file__).resolve().parent

def assets():
    folder=BASE/'web/publisher';body=json.loads((folder/'build.json').read_text(encoding='utf-8'))
    artifact=(folder/'publisher.js').read_bytes()
    if body.get('format')!='sigabem.publisher-build/1' or hashlib.sha256(artifact).hexdigest()!=body.get('artifact_sha256'):raise ConfigurationError('Refaça o build do publicador separado')
    allowed=[BASE/'publisher',BASE.parent/'campus_app/homologacao-novo-empacotador/src/lib']
    sources=set()
    for source in body['sources']:
        path=Path(source['path']).resolve()
        if not any(path.is_relative_to(root.resolve()) for root in allowed) or str(path) in sources or hashlib.sha256(path.read_bytes()).hexdigest()!=source['sha256']:raise ConfigurationError('As fontes do publicador mudaram; refaça seu build')
        sources.add(str(path))
    if not {str((BASE/'publisher/entry.ts').resolve()),str((BASE/'publisher/production-config.ts').resolve())}.issubset(sources):raise ConfigurationError('Build do publicador sem procedência completa')
    config=(BASE/'publisher/production-config.ts').read_text(encoding='utf-8')
    match=re.search(r'export const DISTRIBUTION_CLOUD_URL = "(https://[a-z0-9]+\.supabase\.co)";',config)
    if not match:raise ConfigurationError('Destino do publicador inválido')
    return {'script':artifact,'html':(BASE/'web/publisher.html').read_bytes(),'origin':match[1]}
