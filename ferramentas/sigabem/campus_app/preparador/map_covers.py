"""Explicit cover selection from the matching local Editor or a portable source."""
import hashlib,json,re,zipfile
from urllib.request import Request,urlopen
import map_media

EDITOR='http://127.0.0.1:8765'
LIMIT=10*1024*1024

def require(ok,message):
    if not ok:raise ValueError(message)

def request(path,body=None,token=None,limit=50*1024*1024):
    headers={'Origin':EDITOR}
    if token:headers['X-Local-Token']=token
    data=None if body is None else json.dumps(body).encode()
    if data is not None:headers['Content-Type']='application/json'
    with urlopen(Request(EDITOR+path,data=data,headers=headers),timeout=15) as response:
        payload=response.read(limit+1);require(len(payload)<=limit,'Resposta do acervo acima do limite.')
    return payload

def live(project,refresh=False):
    pid=(project.get('source') or {}).get('snapshot',{}).get('project_id')
    require(pid,'Importe o mapa para consultar suas capas.')
    result=json.loads(request('/api/media-repository/covers'))
    require(result.get('contract_version')=='sigabem.cover-images/1' and result.get('project_id')==pid,'O Editor aberto pertence a outro mapa.')
    if refresh:
        session=json.loads(request('/api/state'))
        require(session.get('project',{}).get('id')==pid,'O mapa aberto no Editor mudou. Atualize o seletor.')
        request('/api/media-repository/covers/scan',{'expected_project_id':pid},session['token'])
        result=json.loads(request('/api/media-repository/covers'))
        require(result.get('project_id')==pid,'O mapa aberto no Editor mudou.')
    require(isinstance(result.get('items'),list),'Catálogo de capas inválido.')
    return result

def source_archive(project,root):
    sha=(project.get('source') or {}).get('sha256','')
    if not re.fullmatch('[a-f0-9]{64}',sha):return None
    file=root/'sources'/(sha+'.source')
    if file.is_file():
        with file.open('rb') as stream:
            if stream.read(2)==b'PK':return file

def catalog(project,root,refresh=False):
    try:result=live(project,refresh);result['origin']='editor';return result
    except (OSError,ValueError,KeyError) as error:
        rows=(project.get('source') or {}).get('snapshot',{}).get('cover_images',[])
        archive=source_archive(project,root);names=set()
        if archive:
            with zipfile.ZipFile(archive) as z:names=set(z.namelist())
        items=[]
        for row in rows:
            h=row.get('media_hash','')
            if re.fullmatch('[a-f0-9]{64}',h):items.append({**row,'available':(root/'map-cover-originals'/h).is_file() or 'media/'+h in names})
        return {'contract_version':'sigabem.cover-images/1','project_id':(project.get('source') or {}).get('snapshot',{}).get('project_id'),'origin':'source','items':items,'warning':'Acervo ao vivo indisponível. Exibindo capas disponíveis na fonte importada. '+str(error)}

def image(project,root,source_id):
    require(isinstance(source_id,str) and bool(source_id),'Escolha uma capa do acervo.')
    data=catalog(project,root);row=next((r for r in data['items'] if r.get('source_id')==source_id),None)
    require(row is not None,'Esta capa não pertence ao acervo deste mapa. Atualize a lista.')
    require(row.get('category')=='capas','A imagem não está na categoria Capas.')
    h=row.get('media_hash','');require(re.fullmatch('[a-f0-9]{64}',h),'Identificação de imagem inválida.')
    cached=root/'map-cover-originals'/h
    if cached.is_file():
        require(cached.stat().st_size<=LIMIT,'A capa deve ter até 10 MiB.');raw=cached.read_bytes()
    elif data['origin']=='editor':raw=request('/media/'+h,limit=LIMIT)
    else:
        archive=source_archive(project,root);require(archive is not None,'Arquivo da capa indisponível. Abra o Editor ou importe o ZIP com imagens.')
        with zipfile.ZipFile(archive) as z:
            info=z.getinfo('media/'+h);require(info.file_size<=LIMIT,'A capa deve ter até 10 MiB.');raw=z.read(info)
    require(hashlib.sha256(raw).hexdigest()==h,'A imagem do acervo mudou ou está corrompida. Atualize a lista.')
    return row,raw

def import_image(project,root,source_id):
    row,raw=image(project,root,source_id)
    metadata={'alt':row.get('caption') or row.get('name') or 'Capa do mapa','credit':row.get('credit') or '', 'license':row.get('license') or ''}
    provenance={'project_id':project['source']['snapshot']['project_id'],'source_id':row['source_id'],'source_revision':row.get('source_revision'),'media_hash':row['media_hash'],'category':'capas'}
    entry=map_media.add(root,'photo',raw,metadata,source_cover=provenance)
    folder=root/'map-cover-originals';folder.mkdir(exist_ok=True);file=folder/row['media_hash']
    if not file.exists():file.write_bytes(raw)
    return entry


def preview(raw):
    import io,warnings
    from PIL import Image,ImageOps
    with warnings.catch_warnings():
        warnings.simplefilter('error',Image.DecompressionBombWarning)
        with Image.open(io.BytesIO(raw)) as original:
            require(original.format in ('JPEG','PNG','WEBP') and getattr(original,'n_frames',1)==1,'Use uma capa JPEG, PNG ou WebP estática.')
            require(original.width*original.height<=30_000_000,'A capa deve ter até 30 milhões de pixels.')
            im=ImageOps.exif_transpose(original);im.thumbnail((640,360));out=io.BytesIO();im.convert('RGB').save(out,'JPEG',quality=80)
    return out.getvalue()
