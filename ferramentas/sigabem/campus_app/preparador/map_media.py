"""Optional map artwork. Normalized local library; no effect on navigation/audio."""
import hashlib,io,json,re,warnings
from pathlib import Path
from urllib.parse import urlsplit
from PIL import Image,ImageOps

SPECS={'icon':(512,512,'PNG','image/png','png',1024*1024),'photo':(1600,900,'JPEG','image/jpeg','jpg',2*1024*1024)}

def require(ok,message):
    if not ok:raise ValueError(message)

def metadata(body):
    result={}
    for key in ['alt','source_url','credit','license']:
        value=body.get(key,'')
        require(isinstance(value,str) and len(value)<=2000,'Metadado de imagem inválido: '+key)
        if value.strip():result[key]=value.strip()
    require(result.get('alt'),'Preencha a descrição alternativa da imagem.')
    if result.get('source_url'):
        url=urlsplit(result['source_url'])
        require(url.scheme=='https' and url.hostname and not url.username and not url.password and not url.fragment and not any(c.isspace() for c in result['source_url']),'Use uma URL HTTPS sem credenciais ou fragmento para a fonte.')
    return result

def add(root,kind,data,body,*,source_cover=None):
    require(kind in SPECS,'Escolha ícone ou foto.')
    require(0<len(data)<=10*1024*1024,'A imagem deve ter até 10 MiB.')
    meta=metadata(body);w,h,fmt,mime,ext,limit=SPECS[kind]
    with warnings.catch_warnings():
        warnings.simplefilter('error',Image.DecompressionBombWarning)
        with Image.open(io.BytesIO(data)) as original:
            require(original.format in ['PNG','JPEG','WEBP'],'Use PNG, JPEG ou WebP estático.')
            require(getattr(original,'n_frames',1)==1,'Use uma imagem estática.')
            require(original.width*original.height<=30_000_000,'A imagem deve ter até 30 milhões de pixels.')
            picture=ImageOps.exif_transpose(original).convert('RGBA')
            # Contain, not stretch/crop: preserve the complete logo/buildings.
            picture.thumbnail((w-40,h-40) if kind=='icon' else (w,h),Image.Resampling.LANCZOS)
            canvas=Image.new('RGBA',(w,h),(255,255,255,0) if kind=='icon' else (255,255,255,255))
            canvas.alpha_composite(picture,((w-picture.width)//2,(h-picture.height)//2))
            output=io.BytesIO()
            if kind=='photo':canvas.convert('RGB').save(output,fmt,quality=88,optimize=True)
            else:canvas.save(output,fmt,optimize=True)
    payload=output.getvalue();require(len(payload)<=limit,'A imagem normalizada ultrapassa o limite; use uma imagem mais simples.')
    sha=hashlib.sha256(payload).hexdigest()
    entry={**meta,'kind':kind,'mime_type':mime,'bytes':len(payload),'sha256':sha,'width':w,'height':h}
    if source_cover is not None:entry['source_cover']=source_cover
    identifier=hashlib.sha256(json.dumps(entry,sort_keys=True).encode()).hexdigest()
    entry.update(id=identifier,filename=sha+'.'+ext)
    folder=root/'map-media';folder.mkdir(parents=True,exist_ok=True)
    asset=folder/entry['filename']
    if not asset.exists():asset.write_bytes(payload)
    index=folder/(identifier+'.json')
    if not index.exists():index.write_text(json.dumps(entry,ensure_ascii=False,indent=2),encoding='utf-8')
    return entry

def get(root,identifier):
    require(isinstance(identifier,str) and re.fullmatch('[a-f0-9]{64}',identifier),'Imagem da biblioteca inválida.')
    entry=json.loads((root/'map-media'/(identifier+'.json')).read_text(encoding='utf-8'))
    require(entry['id']==identifier and entry['kind'] in SPECS,'Registro de imagem inválido.')
    return entry

def library(root):
    return [get(root,f.stem) for f in sorted((root/'map-media').glob('*.json'))]

def attach(project,manifest,files,root):
    selected=project.get('map_media_selection',{})
    if not selected:return
    media={'schema_version':1}
    for kind,identifier in selected.items():
        require(kind in SPECS,'Tipo de imagem inválido.')
        entry=get(root,identifier);require(entry['kind']==kind,'Tipo de imagem incompatível.')
        w,h,fmt,mime,ext,limit=SPECS[kind]
        require(re.fullmatch('[a-f0-9]{64}\\.'+ext,entry['filename']),'Arquivo de imagem inválido.')
        data=(root/'map-media'/entry['filename']).read_bytes()
        require(len(data)==entry['bytes'] and len(data)<=limit and hashlib.sha256(data).hexdigest()==entry['sha256'],'Imagem da biblioteca alterada; importe novamente.')
        with Image.open(io.BytesIO(data)) as im:
            require(im.size==(w,h) and im.format==fmt,'Dimensões ou formato da imagem inválidos.')
            im.verify()
        path='assets/map-'+kind+'.'+ext
        media[kind]={**metadata(entry),'path':path,'mime_type':mime,'bytes':len(data),'sha256':entry['sha256'],'width':w,'height':h}
        files[path]=data
    manifest['map_media']=media

def seed(root):
    originals=Path(__file__).resolve().parents[1]/'media-library'/'uff'
    definitions=[('icon','logo-uff-vertical-azul-original.png',{'alt':'Logotipo da Universidade Federal Fluminense','source_url':'https://www.uff.br/comunicacao/logotipos-da-uff/','credit':'Universidade Federal Fluminense','license':'Marca institucional da UFF; observar o manual de identidade visual.'}),('photo','campus-uff-iguacuano94-cc0-original.jpg',{'alt':'Vista dos prédios da UFF a partir da Baía de Guanabara','source_url':'https://commons.wikimedia.org/wiki/File:Campus_da_UFF.jpg','credit':'Iguaçuano94, 16/10/2016','license':'CC0 1.0'})]
    marker=root/'map-media'/'uff-seeded-v1.json.done'
    if marker.exists():return
    for kind,name,meta in definitions:
        if (originals/name).exists():add(root,kind,(originals/name).read_bytes(),meta)
        else:return
    marker.write_text('Originals retained in campus_app/media-library/uff',encoding='utf-8')
