"""Explicit one-shot draft ingestion. SQLite is read-only; all map writes use guarded API."""
import argparse,copy,hashlib,io,json,re,sqlite3,uuid,zipfile
from pathlib import Path
from urllib.request import Request,urlopen
from xml.etree import ElementTree as ET
import navigation_texts as nt

ROOT=Path(__file__).resolve().parents[4]
BLOCKS=dict(zip('ABCDEFGHMNOP',[f'final/GRG-FINAL-POI-GRA-NO-{i:03}' for i in (3,4,5,6,7,8,9,10,11,12,13,14)]))
IACS='final/GRG-FINAL-REF-GRG-PMN-493023'
NS={'w':'http://schemas.openxmlformats.org/wordprocessingml/2006/main'}
_local_token=None
def read_doc(path):
    raw=path.read_bytes();sha=hashlib.sha256(raw).hexdigest()
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        ps=ET.fromstring(z.read('word/document.xml')).findall('.//w:body/w:p',NS)
        paragraphs=[''.join(t.text or '' for t in p.findall('.//w:t',NS)).strip() for p in ps]
        comments=[]
        if 'word/comments.xml' in z.namelist():
            comments=[''.join(t.text or '' for t in c.findall('.//w:t',NS)) for c in ET.fromstring(z.read('word/comments.xml'))]
    return raw,sha,paragraphs,comments
def extract(path,entities):
    raw,sha,ps,comments=read_doc(path);groups={};examples=[];variant='original';block=None;purpose=None;section='blocks';iacs=[]
    for index,line in enumerate(ps,1):
        if not line:continue
        if line.startswith('Exemplos de introdução'):section='examples';block=None;purpose=None;continue
        if line.startswith('3. Versão revisada'):section='blocks';variant='revised';block=None;purpose=None;continue
        if line=='IACS':section='iacs';continue
        if section=='iacs':iacs.append((index,line));continue
        if section=='examples':
            if line.startswith('- ') or line.startswith('...'):examples.append((index,line.removeprefix('- ')))
            continue
        match=re.match(r'Ponto de interesse: Entrada do Bloco ([A-Z])',line)
        if match:block=match[1];purpose=None;continue
        if re.match(r'^Bloco [A-Z](?:$|\s)',line):block=None;purpose=None;continue
        if line=='IACS:':block=None;purpose=None;continue
        if line.startswith('Sentido:'):
            purpose='entry_guidance' if 'Entrando' in line else 'exit_guidance';continue
        if block and purpose and not line.startswith(('destino/origem:','Locais vinculados:')):
            groups.setdefault((variant,block,purpose),[]).append((index,line))
    mapped=[];templates=[]
    evidence={'file_name':path.name,'sha256':sha,'comments':comments}
    for (variant,block,purpose),lines in groups.items():
        target=BLOCKS[block];require_target(entities,target)
        notes=['Rascunho documental; revisar fatos, portas, orientação e versões antes de usar.']
        if block in 'NO':notes.append('Decisão posterior: acessos pelos pilotis pretendidos. Caminhos/conexões do mapa ainda pendentes; não habilitar por este texto.')
        if any('XX' in t for _,t in lines):notes.append('Marcador XX ainda não resolvido.')
        if block in 'EG' and any('bloco B' in t for _,t in lines):notes.append('Possível cópia incorreta do Bloco B; preservar para revisão.')
        prose=[]
        for _,line in lines:
            if line.startswith(('Nota de revisão:','Recomendação:')):notes.append(line)
            else:prose.append(line)
        identifier='navigation-text/'+sha[:12]+'/'+variant+'/'+block+'/'+purpose
        e=nt.draft(identifier,'access',target,purpose,'\n\n'.join(prose),evidence=[{**evidence,'paragraphs':[i for i,_ in lines],'variant':variant}],notes=notes,orientation='facing_into_access' if purpose=='entry_guidance' else 'facing_out_of_access')
        e['target_revision']=entities[target]['rev'];mapped.append(e)
    if iacs:
        require_target(entities,IACS)
        e=nt.draft('navigation-text/'+sha[:12]+'/iacs-description','locality',IACS,'place_description','\n'.join(t for _,t in iacs),evidence=[{**evidence,'paragraphs':[i for i,_ in iacs]}],notes=['Descrição do IACS incompleta no documento; revisar.'])
        e['target_revision']=entities[IACS]['rev'];mapped.append(e)
    for index,line in examples:
        templates.append(nt.draft('navigation-example/'+sha[:12]+'/'+str(index),'template','trajectory-template','departure_preparation' if line.startswith('...') else 'journey_overview',line,evidence=[{**evidence,'paragraphs':[index]}],notes=['Exemplo para adaptação; não afirmar distâncias, continuidade ou exclusividade de acesso sem fonte.']))
    for e in mapped+templates:nt.validate_record(e)
    return raw,sha,mapped,templates
def require_target(entities,target):
    nt.require(target in entities and not entities[target]['deleted'],'Alvo explícito ausente: '+target)
def read_map():
    with sqlite3.connect((ROOT/'dados/editor/project.sqlite3').resolve().as_uri()+'?mode=ro',uri=True) as db:
        db.execute('BEGIN');revision=db.execute('SELECT revision FROM project').fetchone()[0]
        entities={i:{'id':i,'rev':r,'deleted':d,'data':json.loads(data)} for i,r,d,data in db.execute('SELECT id,rev,deleted,data FROM entities')}
    return revision,entities
def post(path,data):
    global _local_token
    if _local_token is None:
        with urlopen('http://127.0.0.1:8765/api/state',timeout=30) as response:state=json.load(response)
        nt.require(Path(state['data_path']).resolve()==(ROOT/'dados/editor').resolve(),'Serviço do Editor aponta para outra base.')
        _local_token=state['token']  # Memory only; never persist or include in the receipt.
    request=Request('http://127.0.0.1:8765'+path,data=json.dumps(data,ensure_ascii=False).encode(),headers={'Content-Type':'application/json','X-Local-Token':_local_token})
    with urlopen(request,timeout=90) as response:return json.load(response)
def run(document,explanation,apply=False):
    revision,entities=read_map();raw,sha,mapped,templates=extract(document,entities)
    changes=[{'id':e['id'],'kind':'source','layer_id':None,'expected_rev':0,'data':{'type':'navigation_text','contract_version':nt.CONTRACT,'record':e}} for e in mapped if e['id'] not in entities]
    result={'source_sha256':sha,'before_revision':revision,'map_drafts':len(mapped),'template_drafts':len(templates),'new_map_records':len(changes),'applied':False}
    if not apply:return result
    # Recheck immediately before mutation. API also compares the expected project revision.
    current,_=read_map();nt.require(current==revision,'O mapa mudou durante a preparação. Refaça a prévia.')
    backup=post('/api/backup',{}) if changes else None
    if backup:nt.require(backup.get('status')=='verificado' and backup.get('revision')==revision,'Backup verificado da revisão esperada é obrigatório.')
    receipt=post('/api/operations',{'id':str(uuid.uuid4()),'actor':'Ricardo / incorporação autorizada','session':'navigation-texts-v1','description':'Incorporar textos-base como rascunhos sem alterar acessos ou geometria','expected_project_revision':revision,'changes':changes}) if changes else {'revision':revision,'duplicate':True}
    after_revision,after_entities=read_map()
    nt.require(after_revision==receipt['revision'] and all(after_entities.get(i)==e for i,e in entities.items()),'Revisão ou objetos existentes mudaram; não sobrescrever. Examine o recibo e o histórico.')
    root=ROOT/'dados/empacotador';file=root/'navigation-texts-library.json'
    old=file.read_bytes() if file.exists() else None;library=json.loads(old) if old else nt.empty()
    # Preserve every existing record/approval. New drafts are appended only.
    known={e['id'] for e in library['entries']}
    for e in mapped+templates:
        if e['id'] not in known:
            value=copy.deepcopy(e)
            if value['target_type']!='template':value['source_refs'].append({'map_text_id':e['id'],'revision':e['revision'],'map_revision':receipt['revision'],'target_revision':e['target_revision']})
            library['entries'].append(value);known.add(value['id'])
    nt.validate(library)
    nt.require((file.read_bytes() if file.exists() else None)==old,'A biblioteca mudou durante a incorporação; mapa preservado, concilie a biblioteca.')
    if old:
        b=root/'backups'/('navigation-texts-library-before-'+hashlib.sha256(old).hexdigest()[:16]+'.json');b.parent.mkdir(exist_ok=True)
        if not b.exists():b.write_bytes(old)
    sources=root/'text-sources';sources.mkdir(exist_ok=True)
    archive=sources/(sha+'.docx')
    if not archive.exists():archive.write_bytes(raw)
    if explanation:
        data=explanation.read_bytes();target=sources/(hashlib.sha256(data).hexdigest()+'.txt')
        if not target.exists():target.write_bytes(data)
    encoded=json.dumps(library,ensure_ascii=False,sort_keys=True,indent=2).encode();tmp=file.with_suffix('.pending.json');tmp.write_bytes(encoded);tmp.replace(file)
    result.update(applied=True,after_revision=receipt['revision'],existing_entities_preserved=True,backup=backup,receipt=receipt)
    report=root/'navigation-texts-incorporation.json';report.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    return {k:v for k,v in result.items() if k not in {'receipt','backup'}}
if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--document',type=Path,required=True);parser.add_argument('--explanation',type=Path);parser.add_argument('--apply',action='store_true');args=parser.parse_args()
    print(json.dumps(run(args.document,args.explanation,args.apply),ensure_ascii=True))
