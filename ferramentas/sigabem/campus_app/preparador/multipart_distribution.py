"""Transport parts of ONE unchanged ZIP, never separate maps."""
import hashlib,json,re
from pathlib import Path
from core import require,encoded,digest
PART_SIZE=40*1024*1024
MAX_BUNDLE=256*1024*1024

def split(bundle,folder,package_id,package_version,part_size=PART_SIZE):
    require(type(part_size) is int and 1<=part_size<=PART_SIZE,'Tamanho de parte inválido.')
    require(0<bundle.stat().st_size<=MAX_BUNDLE,'Bundle acima do limite multipart proposto (256 MiB).')
    folder.mkdir(exist_ok=False,parents=True);parts=[];whole=hashlib.sha256();offset=0
    with bundle.open('rb') as source:
        while data:=source.read(part_size):
            index=len(parts);name=f'part-{index:05d}.bin';(folder/name).write_bytes(data);whole.update(data)
            parts.append({'index':index,'path':name,'offset':offset,'bytes':len(data),'sha256':digest(data)});offset+=len(data)
    result={'format':'sigabem-multipart','schema_version':1,'package_id':package_id,'package_version':package_version,'bundle':{'filename':bundle.name,'bytes':offset,'sha256':whole.hexdigest()},'part_size':part_size,'parts':parts}
    (folder/'distribution.json').write_bytes(encoded(result));return result

def verify(folder,*,expected_part_size=PART_SIZE):
    require((folder/'distribution.json').stat().st_size<=1024*1024,'Índice acima de 1 MiB.')
    m=json.loads((folder/'distribution.json').read_text(encoding='utf-8'))
    require(m.get('format')=='sigabem-multipart' and m.get('schema_version')==1,'Índice multipart inválido.')
    size=m.get('part_size');require(type(size) is int and size==expected_part_size,'Limite de parte inválido.')
    filename=m['bundle']['filename']
    require(isinstance(filename,str) and len(filename)<=255 and '..' not in filename and re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._-]*\.zip',filename),'Nome de bundle inválido.')
    total=m['bundle']['bytes'];require(type(total) is int and 0<total<=MAX_BUNDLE,'Limite de bundle inválido.')
    parts=m['parts'];require(isinstance(parts,list) and len(parts)==(total+size-1)//size,'Quantidade de partes inválida.')
    whole=hashlib.sha256();offset=0
    for i,p in enumerate(parts):
        require(type(p['index']) is int and type(p['offset']) is int and p['index']==i and p['path']==f'part-{i:05d}.bin' and p['offset']==offset,'Ordem, caminho ou offset inválido.')
        f=folder/p['path'];require(not f.is_symlink(),'Parte não pode ser link.')
        require(type(p['bytes']) is int and p['bytes']==min(size,total-offset) and f.stat().st_size==p['bytes'],'Tamanho divergente.')
        data=f.read_bytes();require(digest(data)==p['sha256'],'Hash de parte divergente.');whole.update(data);offset+=len(data)
    require(offset==total and whole.hexdigest()==m['bundle']['sha256'],'Hash/tamanho final divergente.')
    return m
