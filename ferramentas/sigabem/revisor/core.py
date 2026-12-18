"""Acervo local do SigaBem. Sem dependências externas ou acesso à rede."""
from contracts import validate_scheme, semantic_digest, audio_presentation
import hashlib
import io
import json
import math
import re
import sqlite3
import zipfile
import unicodedata
from contextlib import contextmanager, closing
from datetime import datetime, timezone
from pathlib import Path

STATES = ['recebida', 'em análise', 'aceita', 'rejeitada', 'precisa de esclarecimento', 'correção realizada', 'verificada']
CATEGORIES = ['bueiro', 'falha', 'obstrução', 'evento', 'conectividade', 'bifurcação', 'rampa', 'trecho', 'roteiro', 'áudio', 'outro', 'poi_condition', 'map_error', 'script', 'audio', 'observation']
def now(): return datetime.now(timezone.utc).isoformat()
def dump(x): return json.dumps(x, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False)
def sha(x): return hashlib.sha256(x).hexdigest()
def require(test, message):
    if not test: raise ValueError(message)
def obj(x): return isinstance(x, dict)
def string(x): return isinstance(x, str) and bool(x.strip())
def hash_ok(x): return isinstance(x, str) and bool(re.fullmatch('[a-fA-F0-9]{64}', x))
def instant(x):
    try: return string(x) and datetime.fromisoformat(x.replace('Z','+00:00')).tzinfo is not None
    except ValueError: return False
def parse(b):
    def pairs(items):
        d = {}
        for k,v in items:
            require(k not in d, 'Chave JSON duplicada: '+k); d[k]=v
        return d
    return json.loads(b.decode('utf-8-sig'), object_pairs_hook=pairs, parse_constant=lambda x: (_ for _ in ()).throw(ValueError('Número não finito')))
def safe_path(p):
    return isinstance(p,str) and len(p)<=240 and not any(c in p for c in '\\:\x00') and all(s and s not in ('.','..') and not s.endswith((' ','.')) and not re.match(r'^(con|prn|aux|nul|com[0-9]|lpt[0-9])(?:\.|$)',s,re.I) for s in p.split('/'))
def unpack(raw):
    require(len(raw)<=50*1024**2, 'ZIP acima de 50 MiB.')
    files={}; seen=set(); total=0
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        require(len(z.infolist())<=2000, 'Mais de 2.000 arquivos.')
        for f in z.infolist():
            name=f.filename.rstrip('/') if f.is_dir() else f.filename
            require(safe_path(name), 'Caminho inseguro no ZIP.')
            require(name.casefold() not in seen, 'Caminho duplicado no ZIP.'); seen.add(name.casefold())
            require((f.external_attr>>16)&0o170000 != 0o120000, 'Link simbólico não permitido.')
            require(not f.flag_bits&1, 'ZIP criptografado não suportado.')
            total+=f.file_size; require(total<=200*1024**2, 'ZIP expandido acima de 200 MiB.')
            if not f.is_dir():
                with z.open(f) as stream: data=stream.read(min(f.file_size+1,200*1024**2+1))
                require(len(data)==f.file_size, 'Tamanho expandido divergente.'); files[name]=data
    return files

def location_check(loc, schemes):
    if loc is None: return
    require(obj(loc), 'location inválido.')
    if loc.get('method')=='text':
        require(string(loc.get('description')), 'Localização textual sem descrição.'); return
    require(loc.get('method') in ('cell','pointer','keyboard'), 'Método espacial desconhecido.')
    matches=[s for s in schemes if s['data'].get('scheme_id')==loc.get('scheme_id') and s['data'].get('scheme_version')==loc.get('scheme_version') and s['sha256']==loc.get('scheme_sha256')]
    require(len(matches)==1, 'Snapshot do esquema ausente ou divergente.')
    s=matches[0]['data']
    for k in ('coordinate_system','extent','orientation','grid'):
        expected=s.get(k); supplied=loc.get(k,expected)
        if k=='grid' and obj(supplied) and obj(expected):
            require(all(supplied.get(f)==expected.get(f) for f in ('columns','rows','fixed')), 'Grade divergente.')
        else: require(k in s and supplied==expected, 'Referencial espacial divergente: '+k)
    grid=s['grid']; cols=grid.get('columns'); rows=grid.get('rows')
    require(type(cols)==int and type(rows)==int and 1<=cols<=100 and 1<=rows<=100,'Grade inválida (limite 100 × 100).')
    extent=s['extent']; require(isinstance(extent,list) and len(extent)==4 and all(type(v) in (int,float) and math.isfinite(v) for v in extent) and extent[0]<extent[2] and extent[1]<extent[3], 'Extensão inválida.')
    m=re.fullmatch(r'([A-Z]+)([1-9][0-9]*)',str(loc.get('cell',''))); require(m is not None,'Célula inválida.')
    col=0
    for c in m[1]: col=col*26+ord(c)-64
    col-=1; row=int(m[2])-1; require(col<cols and row<rows,'Célula fora da grade.')
    u=loc.get('uncertainty',{}); p=loc.get('position_normalized')
    if loc['method']=='cell':
        expected=[col/cols,row/rows,(col+1)/cols,(row+1)/rows]
        require(p is None and u.get('kind')=='cell_area' and u.get('normalized_bounds')==expected,'Área de célula incoerente; não usar centro como ponto.')
    else:
        require(isinstance(p,list) and len(p)==2 and all(type(v) in (int,float) and math.isfinite(v) and 0<=v<=1 for v in p),'Posição normalizada inválida.')
        require(min(int(p[0]*cols),cols-1)==col and min(int(p[1]*rows),rows-1)==row and u.get('kind')=='approximate_point','Ponto/célula/incerteza incoerentes.')

def photo_mime(b):
    if b.startswith(b'\x89PNG\r\n\x1a\n'): return 'image/png'
    if b.startswith(b'\xff\xd8\xff'): return 'image/jpeg'
    if b[:6] in (b'GIF87a',b'GIF89a'): return 'image/gif'
    if b[:4]==b'RIFF' and b[8:12]==b'WEBP' and b[12:16] in (b'VP8 ',b'VP8L',b'VP8X'): return 'image/webp'
    return None

def validate_sender(envelope):
    if 'author' not in envelope: return None
    author=envelope['author']
    require(obj(author) and set(author)=={'display_name','verification','role'},'author deve conter somente display_name, verification e role.')
    name=author['display_name']
    require(string(name) and len(name)<=80 and unicodedata.normalize('NFC',name)==name and not any(unicodedata.category(c) in ('Cc','Cf') for c in name),'Nome do remetente inválido: até 80 caracteres NFC, sem controles/formatadores.')
    require(author['verification']=='declared/unverified' and author['role']=='sender','Remetente deve ser declarado/não verificado, com role sender.')
    return dict(author)

def sender_report(item):
    lines=[]
    for p in item.get('provenance',[]):
        name=p['author']['display_name'] if p.get('author') else 'não informado'
        lines.append('Remetente declarado: '+name+' — não verificado. Exportação: '+p['review_id'])
    return '\n'.join(lines)+'\nO remetente não comprova autoria original dos relatos.'

def validate_resource_index(r, files, schemes):
    if 'resources' not in r: return # Initial profile remains readable.
    resources=r['resources']; require(obj(resources), 'resources inválido.')
    refs=resources.get('schemes'); audio=resources.get('audio')
    require(isinstance(refs,list) and isinstance(audio,list),'Listas de recursos ausentes.')
    identities=[]
    for ref in refs:
        require(obj(ref) and safe_path(ref.get('path')) and hash_ok(ref.get('sha256')),'Referência de esquema inválida.')
        match=[s for s in schemes if s['path']==ref['path'] and s['sha256']==ref['sha256'].lower() and s['data']['scheme_id']==ref.get('scheme_id') and s['data']['scheme_version']==ref.get('scheme_version')]
        require(len(match)==1,'Recurso de esquema não corresponde aos bytes/identidade.')
        require(ref['path'] not in identities,'Esquema duplicado no índice.'); identities.append(ref['path'])
    require(set(identities)=={s['path'] for s in schemes},'Recursos não cobrem os esquemas incluídos.')
    if refs:
        require('review/index.json' in files,'Índice de esquemas ausente.')
        index=parse(files['review/index.json']); require(obj(index) and index.get('schema_version')==1 and index.get('schemes')==refs,'Índice e resources.schemes divergentes.')
    for ref in audio:
        require(obj(ref) and string(ref.get('audio_id')) and ref.get('status')=='not_included' and string(ref.get('reason')),'Referência de áudio inválida.')
        for k in ('sha256','text_hash'):
            if k in ref: require(hash_ok(ref[k]),'Hash de áudio inválido.')
    require(isinstance(r.get('limitations',[]),list) and all(isinstance(x,str) for x in r.get('limitations',[])),'Limitações inválidas.')

def validate(raw):
    files=unpack(raw)
    require('review.json' in files and 'integridade.json' in files,'Exige review.json e integridade.json.')
    integrity=parse(files['integridade.json']); require(obj(integrity),'Índice de integridade inválido.')
    if 'files' in integrity:
        require(integrity.get('schema_version')==1 and isinstance(integrity['files'],list),'Versão/arquivos do índice inválidos.')
        entries=integrity['files']; integrity={}
        for entry in entries:
            require(obj(entry) and safe_path(entry.get('path')) and entry['path'] not in integrity and type(entry.get('bytes'))==int and string(entry.get('mime')), 'Entrada de integridade inválida/duplicada.')
            integrity[entry['path']]=entry
    require(set(integrity)==set(files)-{'integridade.json'},'Índice de integridade deve cobrir todos os arquivos de conteúdo.')
    for path, meta in integrity.items():
        expected=meta.get('sha256') if obj(meta) else meta
        require(hash_ok(expected) and sha(files[path])==expected.lower(),'SHA-256 divergente: '+path)
        if obj(meta) and 'bytes' in meta: require(meta['bytes']==len(files[path]),'Tamanho divergente: '+path)
    r=parse(files['review.json'])
    require(obj(r) and r.get('format')=='sigabem-field-review' and r.get('schema_version')==1,'Formato/versão de revisão incompatível.')
    validate_sender(r)
    require(not r.get('required_features',[]), 'Capacidade obrigatória não suportada.')
    for k in ('review_id','created_at'): require(string(r.get(k)), 'Campo obrigatório: '+k)
    require('session_id' in r and (r['session_id'] is None or string(r['session_id'])), 'Sessão inválida.')
    require(instant(r['created_at']),'created_at exige instante ISO com fuso.')
    require(not any(k in r for k in ('part_id','part_index','part_count')), 'Pacotes divididos ainda não suportados. Exporte ZIPs completos por seleção de anotações, preservando seus IDs.')
    require(type(r.get('completed'))==bool,'completed deve ser booleano.')
    source=r.get('source_bundle'); require(obj(source),'source_bundle ausente.')
    for k in ('package_id','version'): require(string(source.get(k)),'Identidade da fonte ausente: '+k)
    require('sha256' in source and (source['sha256'] is None or hash_ok(source['sha256'])) and 'source_revision' in source,'Hash/revisão da fonte ausentes.')
    require('campus_id' in source and (source['campus_id'] is None or string(source['campus_id'])), 'campus_id inválido.')
    require(source['source_revision'] is None or type(source['source_revision'])==int and source['source_revision']>=0 or string(source['source_revision']),'Revisão da fonte inválida.')
    require(isinstance(r.get('annotations'),list) and len(r['annotations'])<=10000,'Lista de anotações inválida.')
    schemes=[]
    for path,b in files.items():
        if path.startswith('review/') and path.endswith('.json'):
            s=parse(b)
            if obj(s) and 'scheme_id' in s: schemes.append({'path':path,'sha256':sha(b),'data':s})
    scheme_ids=set()
    for entry in schemes:
        s=entry['data']; identity=(s.get('scheme_id'),s.get('scheme_version'),entry['sha256'])
        require(all(string(v) for v in identity) and identity not in scheme_ids,'Esquema sem identidade ou duplicado.'); scheme_ids.add(identity)
        src=s.get('source',{})
        require(src.get('package_id')==source['package_id'] and src.get('package_version')==source['version'] and all(source.get(k) is None or src.get(k)==source[k] for k in ('campus_id','source_revision')),'Esquema pertence a outra fonte.')
        validate_scheme(s)
    validate_resource_index(r,files,schemes)
    ids=set()
    for a in r['annotations']:
        require(obj(a),'Anotação inválida.')
        aid=a.get('annotation_id'); require(string(aid) and aid not in ids,'ID de anotação ausente/duplicado.'); ids.add(aid)
        require(string(a.get('description')) and a.get('category') in CATEGORIES,'Descrição/categoria inválida.')
        for k in ('created_at','updated_at'): require(instant(a.get(k)),'Instante ISO com fuso obrigatório: '+k)
        require(a.get('persistence','unknown') in ('temporary','permanent','unknown'),'Temporalidade inválida.')
        require(obj(a.get('context')),'Contexto textual obrigatório.')
        context=a['context']
        for field,expected in [('package_id',source['package_id']),('package_version',source['version'])]:
            require(field not in context or context[field]==expected,'Contexto pertence a outro pacote.')
        require(string(a['context'].get('route_id')),'Rota ausente.')
        require(isinstance(a['context'].get('instructions',[]),list),'Instruções inválidas.')
        for instruction in context.get('instructions',[]): require(obj(instruction) and string(instruction.get('id')) and isinstance(instruction.get('text'),str),'Instrução sem identidade/texto.')
        if context.get('section') is not None: require(obj(context['section']) and string(context['section'].get('id')),'Trecho sem identidade.')
        if context.get('scheme') is not None:
            ref=context['scheme']; require(obj(ref), 'Referência de esquema inválida.')
            matches=[e for e in schemes if e['data']['scheme_id']==ref.get('scheme_id') and e['data']['scheme_version']==ref.get('scheme_version') and e['sha256']==ref.get('scheme_sha256')]
            require(len(matches)==1 and matches[0]['data'].get('route_id')==context['route_id'], 'Esquema do contexto ausente/divergente.')
        location_check(a.get('location'),schemes)
        if a.get('location') and a['location'].get('method')!='text':
            s=next(e['data'] for e in schemes if e['sha256']==a['location']['scheme_sha256'])
            require(s.get('route_id')==context['route_id'],'Esquema de outra rota.')
        for field in ('photo_refs','audio_refs'):
            refs=a.get(field,[]); require(isinstance(refs,list),'Lista de anexos inválida.')
            ref_ids=set()
            for original_ref in refs:
                require(obj(original_ref),'Referência de mídia inválida.')
                ref=dict(original_ref)
                if field=='photo_refs' and 'availability' not in ref: ref['availability']='included'
                require(obj(ref) and string(ref.get('id')) and ref.get('availability') in ('included','omitted','unavailable','pending'),'Referência de mídia inválida.')
                require(ref['id'] not in ref_ids,'ID de mídia duplicado.'); ref_ids.add(ref['id'])
                if ref['availability']=='included':
                    path=ref.get('path'); require(path in files and hash_ok(ref.get('sha256')) and sha(files[path])==ref['sha256'].lower(),'Mídia ausente ou hash divergente.')
                    b=files[path]
                    if field=='photo_refs':
                        mime=photo_mime(b); require(mime is not None,'Foto deve ser PNG/JPEG/WebP/GIF.')
                        if 'mime' in ref: require(ref['mime']==mime, 'MIME da foto divergente.')
                        if 'bytes' in ref: require(type(ref['bytes'])==int and ref['bytes']==len(b), 'Tamanho da foto divergente.')
                        meta=integrity[path]
                        if obj(meta) and 'mime' in meta: require(meta['mime']==mime,'MIME do índice divergente.')
                    else: require(b[:4]==b'RIFF' and b[8:12]==b'WAVE','Áudio original deve ser WAV.')
                else: require(string(ref.get('reason')),'Mídia ausente exige motivo explícito.')
                if field=='audio_refs':
                    require(hash_ok(ref.get('text_hash')) and string(ref.get('text')) and sha(ref['text'].encode())==ref['text_hash'].lower(),'Texto/hash de áudio inválido.')
    return r,files,schemes

class Archive:
    def __init__(self,path):
        self.path=Path(path); self.path.parent.mkdir(parents=True,exist_ok=True)
        with self.connect() as db:
            db.executescript('''CREATE TABLE IF NOT EXISTS imports(hash TEXT PRIMARY KEY, review_id TEXT, part_id TEXT, name TEXT, received TEXT, raw BLOB);
            CREATE TABLE IF NOT EXISTS annotations(key TEXT PRIMARY KEY, aid TEXT, campus TEXT, digest TEXT, original TEXT, source TEXT, import_hash TEXT, conflict INTEGER DEFAULT 0);
            CREATE TABLE IF NOT EXISTS provenance(key TEXT, import_hash TEXT, PRIMARY KEY(key,import_hash));
            CREATE TABLE IF NOT EXISTS decisions(key TEXT PRIMARY KEY, data TEXT);
            CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY, key TEXT, at TEXT, data TEXT);''')
    @contextmanager
    def connect(self):
        db=sqlite3.connect(self.path); db.row_factory=sqlite3.Row
        try:
            with db: yield db
        finally: db.close()
    def import_zip(self,raw,name):
        r,files,schemes=validate(raw); h=sha(raw); added=duplicate=conflicts=0
        with self.connect() as db:
            if db.execute('SELECT 1 FROM imports WHERE hash=?',(h,)).fetchone(): return {'new':0,'duplicates':len(r['annotations']),'conflicts':0,'message':'Arquivo já recebido.'}
            # Keep alternate evidence intact, never overwrite an earlier export.
            collision=db.execute('SELECT 1 FROM imports WHERE review_id=? AND part_id=?',(r['review_id'],str(r.get('part_id','')))).fetchone()
            db.execute('INSERT INTO imports VALUES(?,?,?,?,?,?)',(h,r['review_id'],str(r.get('part_id','')),name,now(),raw))
            for a in r['annotations']:
                digest=semantic_digest(a,r['source_bundle']); campus=r['source_bundle']['campus_id']; key=sha(dump([r['source_bundle']['package_id'],a['annotation_id'],digest]).encode())
                candidates=db.execute('SELECT * FROM annotations WHERE aid=?',(a['annotation_id'],)).fetchall()
                existing=next((old for old in candidates if semantic_digest(json.loads(old['original']),json.loads(old['source']))==digest),None)
                exists=existing is not None
                if existing: key=existing['key']
                if exists: duplicate+=1
                else:
                    old=[entry for entry in candidates if json.loads(entry['source'])['package_id']==r['source_bundle']['package_id']]
                    conflict=bool(old or collision); conflicts+=int(conflict)
                    for entry in old: db.execute('UPDATE annotations SET conflict=1 WHERE key=?',(entry['key'],))
                    db.execute('INSERT INTO annotations VALUES(?,?,?,?,?,?,?,?)',(key,a['annotation_id'],campus,digest,dump(a),dump(r['source_bundle']),h,int(conflict))); added+=1
                db.execute('INSERT OR IGNORE INTO provenance VALUES(?,?)',(key,h))
        return {'new':added,'duplicates':duplicate,'conflicts':conflicts,'message':'Importação concluída.'}
    def list(self):
        with self.connect() as db:
            rows=db.execute('SELECT a.*,d.data AS decision FROM annotations a LEFT JOIN decisions d ON d.key=a.key ORDER BY a.rowid DESC').fetchall()
            return [dict(key=r['key'],annotation=parse(r['original'].encode()),source=parse(r['source'].encode()),conflict=bool(r['conflict']),decision=json.loads(r['decision']) if r['decision'] else {'status':'recebida'}) for r in rows]
    def detail(self,key):
        item=next((a for a in self.list() if a['key']==key),None); require(item is not None,'Anotação não encontrada.')
        with self.connect() as db:
            row=db.execute('SELECT raw FROM imports JOIN annotations ON imports.hash=annotations.import_hash WHERE key=?',(key,)).fetchone()
            envelope,_,schemes=validate(row['raw']); item['schemes']=schemes
            item['limitations']=envelope.get('limitations',[])
            item['audio_presentation']=audio_presentation(item['annotation'],envelope.get('resources',{}))
            item['provenance']=[]
            for received in db.execute('SELECT i.* FROM imports i JOIN provenance p ON p.import_hash=i.hash WHERE p.key=? ORDER BY i.received,i.hash',(key,)):
                metadata=parse(unpack(received['raw'])['review.json'])
                item['provenance'].append({'review_id':received['review_id'],'received':received['received'],'created_at':metadata['created_at'],'sha256':received['hash'],'author':validate_sender(metadata)})
            item['history']=[dict(at=r['at'],**json.loads(r['data'])) for r in db.execute('SELECT * FROM events WHERE key=? ORDER BY id',(key,))]
        return item
    def media(self,key,path):
        item=self.detail(key); refs=item['annotation'].get('photo_refs',[])+item['annotation'].get('audio_refs',[])
        require(any(r.get('path')==path and r.get('availability','included')=='included' for r in refs),'Mídia não referenciada.')
        with self.connect() as db:
            row=db.execute('SELECT raw FROM imports JOIN annotations ON imports.hash=annotations.import_hash WHERE key=?',(key,)).fetchone()
        return unpack(row['raw'])[path]
    def save(self,key,d):
        item=self.detail(key); require(obj(d) and d.get('status') in STATES,'Situação inválida.')
        require(string(d.get('reviewer')) and string(d.get('reason')),'Informe revisor e justificativa.')
        for field in ('notes','proposal','evidence','reviewer','reason'): require(isinstance(d.get(field,''),str) and len(d.get(field,''))<=100000,'Texto inválido.')
        require(d.get('target') in ('mapa','roteiro','áudio'),'Destino inválido.')
        previous=item['decision']['status']; status=d['status']
        transitions={'recebida':['em análise'],'em análise':['aceita','rejeitada','precisa de esclarecimento'],'aceita':['correção realizada','em análise'],'rejeitada':['em análise'],'precisa de esclarecimento':['em análise'],'correção realizada':['verificada','em análise'],'verificada':['em análise']}
        require(status==previous or status in transitions[previous],'Transição inválida. Inicie a análise antes de decidir.')
        if status in ('correção realizada','verificada'): require(string(d.get('evidence')),'Informe evidência e versão do resultado.')
        if status=='verificada':
            missing=[r for field in ('photo_refs','audio_refs') for r in item['annotation'].get(field,[]) if r.get('availability')=='pending']
            require(not missing,'Evidência pendente: verificação bloqueada.')
        if item['conflict']: require(status not in ('correção realizada','verificada'),'Conflito de identidade: conclusão bloqueada; preserve as variantes.')
        event={**d,'previous':previous}
        with self.connect() as db:
            db.execute('INSERT OR REPLACE INTO decisions VALUES(?,?)',(key,dump(d)))
            db.execute('INSERT INTO events(key,at,data) VALUES(?,?,?)',(key,now(),dump(event)))
    def export(self,keys):
        require(isinstance(keys,list) and keys,'Selecione anotações.')
        items=[self.detail(k) for k in dict.fromkeys(keys)]; payload={'format':'sigabem-review-decisions','schema_version':1,'created_at':now(),'automatic_application':False,'items':items}
        out=io.BytesIO()
        with zipfile.ZipFile(out,'w',zipfile.ZIP_DEFLATED) as z:
            blobs={'decisoes.json':dump(payload).encode(),'relatorio.txt':('\n\n'.join(i['annotation']['description']+'\n'+sender_report(i)+'\nSituação: '+i['decision']['status']+'\nProposta: '+i['decision'].get('proposal','') for i in items)).encode()}
            with self.connect() as db:
                for k in keys:
                    for row in db.execute('SELECT i.hash,i.raw FROM imports i JOIN provenance p ON p.import_hash=i.hash WHERE p.key=?',(k,)): blobs['originais/'+row['hash']+'.zip']=row['raw']
            for path,b in blobs.items(): z.writestr(path,b)
            z.writestr('integridade.json',dump({p:sha(b) for p,b in blobs.items()}))
        return out.getvalue()
    def backup(self):
        import tempfile
        with tempfile.TemporaryDirectory() as folder:
            p=Path(folder)/'revisor.sqlite3'
            with self.connect() as source, closing(sqlite3.connect(p)) as dest: source.backup(dest)
            return p.read_bytes()

def compare(item,current):
    require(obj(current) and isinstance(current.get('segments'),list),'Fonte atual deve conter segments (manifesto ou snapshot).')
    source=item['source']; same=string(source.get('campus_id')) and current.get('campus_id')==source['campus_id']
    require(same,'Identidade campus_id ausente ou diferente; comparação recusada.')
    a=item['annotation']; refs=set()
    if a.get('segment_id'): refs.add(a['segment_id'])
    for i in a['context'].get('instructions',[]):
        if i.get('segment_id'): refs.add(i['segment_id'])
    scheme_ref=a.get('location') or a['context'].get('scheme') or {}
    selected=[s for s in item['schemes'] if s['sha256']==scheme_ref.get('scheme_sha256')]
    originals={s['segment_id']:s for scheme in selected for s in scheme['data'].get('segments',[]) if 'segment_id' in s}
    rows=[]
    for sid in sorted(refs):
        matches=[s for s in current['segments'] if s.get('id',s.get('segment_id'))==sid]
        children=[s.get('id',s.get('segment_id')) for s in current['segments'] if s.get('parent_segment')==sid]
        if children: status='Possível divisão: linhagem declarada; correspondência humana necessária.'
        elif not matches: status='Ausente nesta fonte; remoção ou exportação parcial não distinguíveis.'
        elif sid not in originals: status='Presente; sem geometria original suficiente para comparar.'
        else:
            old=originals[sid].get('original_geometry'); new=matches[0].get('geometry',matches[0].get('original_geometry'))
            status='Geometria igual; conferir atributos, nós, texto e áudio.' if old is not None and old==new else 'Geometria alterada ou não comparável; conflito aberto.'
        rows.append({'segment_id':sid,'status':status,'children':children})
    return {'base_revision':source['source_revision'],'current_revision':current.get('source_revision',current.get('revision')),'segments':rows,'notice':'Comparação informativa; não altera localização ou decisão. Ausência de referência não comprova ausência de conflitos.'}
