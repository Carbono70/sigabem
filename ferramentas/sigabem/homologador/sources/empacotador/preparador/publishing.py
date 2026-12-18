"""Local-only ZIP validation and secret-free receipts. No Cloud credentials here."""
import base64, hashlib, json, re, subprocess, tempfile
from pathlib import Path
from datetime import datetime, timezone
from core import BASE, require, save_json
MAX_BYTES=50*1024*1024

def exported(root,name):
    require(isinstance(name,str) and name==Path(name).name and '/' not in name and '\\' not in name and name.endswith('.zip'),'Escolha um ZIP exportado.')
    file=(root/'exports'/name).resolve()
    require(file.parent==(root/'exports').resolve() and file.is_file(),'ZIP exportado não encontrado.')
    return file

def inspect_zip(root,name,include_data=False):
    file=exported(root,name)
    require(0<file.stat().st_size<=MAX_BYTES,'O limite de envio é 50 MiB.')
    data=file.read_bytes();require(0<len(data)<=MAX_BYTES,'O limite de envio é 50 MiB.')
    # Validate an immutable snapshot of precisely the bytes hashed, never a moving file.
    with tempfile.TemporaryDirectory(prefix='sigabem-validate-') as folder:
        snap=Path(folder)/'bundle.zip';snap.write_bytes(data)
        run=subprocess.run(['node',str(BASE/'validate-app.cjs'),str(snap),'--manifest'],capture_output=True,text=True,encoding='utf-8',timeout=90)
    require(run.returncode==0,'ZIP recusado pelo importador real do SigaBem: '+run.stderr[:1800])
    result=json.loads(run.stdout);m=result['manifest'];sha=hashlib.sha256(data).hexdigest()
    release={'package_id':m['package_id'],'package_version':m['package_version'],'sha256':sha,'bytes':len(data),'publication_status':m['publication_status'],'map_name':(m.get('map_name') or '').strip() or (m.get('title') or '').strip() or re.sub(r'[_-]',' ',m['campus_id'])}
    require(re.fullmatch(r'[a-z0-9][a-z0-9._-]{0,127}',release['package_id']) is not None,'Identificador incompatível com o repositório.')
    require(re.fullmatch(r'[0-9A-Za-z][0-9A-Za-z.+_-]{0,63}',release['package_version']) is not None,'Versão incompatível com o repositório.')
    require(release['publication_status'] in ['interface_test','draft','guidance'] and 0<len(release['map_name'])<=200,'Metadados incompatíveis com o repositório.')
    description=m.get('map_info',{}).get('description','')
    if description:release['description']=description[:1000]
    return {**({'zip_base64':base64.b64encode(data).decode('ascii')} if include_data else {}),'filename':name,'release':release,'location':m.get('map_info',{}).get('location','Não informado'),'voice':m.get('voice_info',{}),'counts':{k:len(m.get(k,[])) for k in ['routes','sections','instructions','audio','pois']},'route_states':{'eligible':sum(bool(r.get('eligible')) for r in m['routes']),'interface_test':sum(bool(r.get('interface_test')) for r in m['routes'])},'validation':{'ok':True,'verified_audio':result['verified_audio']}}

def receipt(root,body):
    # Explicit whitelist: neither arbitrary response fields nor tokens/URLs can be saved.
    r=body['receipt'];release=body['release']
    require(r.get('status') in ['finalized','already_published'],'Publicação não confirmada.')
    for key in ['package_id','package_version','sha256']:require(r.get(key)==release.get(key),'Recibo divergente.')
    require(re.fullmatch(r'[a-z0-9][a-z0-9._-]{0,127}',r['package_id']) and re.fullmatch(r'[0-9A-Za-z][0-9A-Za-z.+_-]{0,63}',r['package_version']) and re.fullmatch(r'[0-9a-f]{64}',r['sha256']),'Recibo inválido.')
    require(type(r.get('release_sequence')) is int and r['release_sequence']>0 and type(release.get('bytes')) is int and 0<release['bytes']<=MAX_BYTES,'Recibo inválido.')
    safe={k:r[k] for k in ['status','package_id','package_version','sha256','release_sequence']}
    safe.update(bytes=release['bytes'],confirmed_at=datetime.now(timezone.utc).isoformat())
    path=r.get('object_path')
    if path:
        require(re.fullmatch(r'packages/'+re.escape(r['package_id'])+r'/u-[0-9a-f-]{36}\.zip',path),'Caminho de recibo inválido.');safe['object_path']=path
    folder=root/'receipts';folder.mkdir(exist_ok=True)
    name=r['sha256']+'-'+str(r['release_sequence'])+'.json';save_json(folder/name,safe)
    return {'filename':name,'receipt':safe}
