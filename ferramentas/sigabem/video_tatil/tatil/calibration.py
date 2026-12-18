"""Optional, user-supplied appearance hints. These never assign a tile class."""
import hashlib,io,json,math,re
from pathlib import Path
import cv2,numpy as np
from PIL import Image,ImageOps,UnidentifiedImageError
from .video import atomic_json

KINDS=('direcional','alerta')
COLOURS={'auto':'Não informar','amarelo':'Amarelo','vermelho':'Vermelho','preto':'Preto','cinza':'Cinza','branco':'Branco','azul':'Azul','verde':'Verde'}
REF_RE=re.compile(r'^[0-9a-f]{64}$')
MAX_PHOTO_BYTES=16*1024**2


def crop_box(value):
    if not isinstance(value,(list,tuple)) or len(value)!=4 or any(type(v) not in (int,float) or not math.isfinite(v) for v in value):raise ValueError('Área da foto inválida.')
    x0,y0,x1,y1=map(float,value)
    if not 0<=x0<x1<=1 or not 0<=y0<y1<=1 or min(x1-x0,y1-y0)<.06:raise ValueError('Selecione uma área maior dentro da foto.')
    return [round(v,6) for v in [x0,y0,x1,y1]]


def texture(image):
    gray=cv2.cvtColor(image,cv2.COLOR_BGR2GRAY);gray=cv2.resize(gray,(160,160));gray=cv2.GaussianBlur(gray,(0,0),1.)
    dx=cv2.Sobel(gray,cv2.CV_32F,1,0);dy=cv2.Sobel(gray,cv2.CV_32F,0,1);energy=dx*dx+dy*dy
    mass=float(energy.sum());coherence=float(np.hypot((dx*dx-dy*dy).sum(),(2*dx*dy).sum())/max(1.,mass))
    return {'coherence':round(coherence,4),'contrast':round(float(gray.std()),3)}


def reference_image(directory,reference_id):
    if not isinstance(reference_id,str) or not REF_RE.fullmatch(reference_id):raise ValueError('Referência inválida.')
    path=Path(directory)/(reference_id+'.png')
    if not path.is_file():raise FileNotFoundError('Foto de referência não encontrada no catálogo.')
    return path


def read_reference(directory,reference_id):
    reference_image(directory,reference_id)
    return json.loads((Path(directory)/(reference_id+'.json')).read_text(encoding='utf-8'))


def descriptor(directory,item):
    with Image.open(reference_image(directory,item['id'])) as image:
        rgb=np.asarray(image.convert('RGB'));h,w=rgb.shape[:2]
    x0,y0,x1,y1=crop_box(item['crop']);crop=cv2.cvtColor(rgb[int(y0*h):int(y1*h),int(x0*w):int(x1*w)],cv2.COLOR_RGB2BGR)
    if min(crop.shape[:2])<32:raise ValueError('A área selecionada precisa ter pelo menos 32 pixels de cada lado.')
    sample=cv2.resize(crop,(96,96));lab=cv2.cvtColor(sample,cv2.COLOR_BGR2LAB).reshape(-1,3).astype(float)
    # Deterministic colour prototypes, learned from the selected photo area.
    # Chroma is weighted more than luminance to tolerate catalog lighting.
    cells=(lab//np.array([48,16,16])).astype(int);keys,inverse,count=np.unique(cells,axis=0,return_inverse=True,return_counts=True)
    prototypes=[np.median(lab[inverse==i],axis=0).tolist() for i in np.argsort(count)[::-1][:6] if count[i]>=len(lab)*.04]
    shape=texture(crop);warnings=[]
    if shape['contrast']<5:warnings.append('Foto com pouco contraste: use uma área em que o relevo esteja nítido.')
    if item['kind']=='direcional' and shape['coherence']<.25:warnings.append('A foto direcional não apresenta uma orientação de relevo bem definida. Confira a referência.')
    if item['kind']=='alerta' and shape['coherence']>.65:warnings.append('A foto de alerta apresenta formas muito alongadas. Confira se foi selecionado o tipo correto.')
    return {'id':item['id'],'label':item['label'],'kind':item['kind'],'crop':item['crop'],'prototypes':prototypes,'texture':shape,'warnings':warnings}


def store_reference(directory,raw,name,kind):
    if kind not in KINDS:raise ValueError('Tipo de referência inválido.')
    if not 0<len(raw)<=MAX_PHOTO_BYTES:raise ValueError('A foto deve ter até 16 MB.')
    try:
        with Image.open(io.BytesIO(raw)) as source:
            if source.format not in ('JPEG','PNG','WEBP'):raise ValueError('Use uma foto JPEG, PNG ou WebP.')
            if source.width*source.height>36_000_000 or min(source.size)<64:raise ValueError('Use uma foto de pelo menos 64 pixels por lado e até 36 megapixels.')
            image=ImageOps.exif_transpose(source).convert('RGB');image.thumbnail((1600,1600));out=io.BytesIO();image.save(out,format='PNG');data=out.getvalue()
    except (UnidentifiedImageError,OSError,Image.DecompressionBombError) as exc:raise ValueError('Foto ilegível. Use JPEG, PNG ou WebP.') from exc
    directory=Path(directory);directory.mkdir(parents=True,exist_ok=True);rid=hashlib.sha256(data+kind.encode()).hexdigest();path=directory/(rid+'.png')
    if path.exists() and (directory/(rid+'.json')).exists():return read_reference(directory,rid)
    path.write_bytes(data);label=Path(str(name).replace('\\','/')).stem[:80] or 'Referência'
    item={'id':rid,'kind':kind,'label':label,'width':image.width,'height':image.height,'crop':[0.,0.,1.,1.],'preview':f'/references/{rid}.png'}
    item['assessment']=descriptor(directory,item);atomic_json(directory/(rid+'.json'),item);return item


def update_reference(directory,rid,payload):
    item=read_reference(directory,rid);label=payload.get('label',item['label'])
    if not isinstance(label,str) or not label.strip() or len(label)>80:raise ValueError('Use um nome de referência entre 1 e 80 caracteres.')
    item['label']=label.strip();item['crop']=crop_box(payload.get('crop',item['crop']));item['assessment']=descriptor(directory,item)
    atomic_json(Path(directory)/(rid+'.json'),item);return item


def build_calibration(payload,directory):
    if payload is None:return {}
    if not isinstance(payload,dict) or set(payload)-set(KINDS):raise ValueError('Calibração inválida.')
    result={}
    for kind,entry in payload.items():
        if not isinstance(entry,dict):raise ValueError('Calibração inválida.')
        colour=entry.get('colour','auto');rid=entry.get('reference')
        if colour not in COLOURS:raise ValueError('Cor desconhecida.')
        item={'colour':colour}
        if rid:
            reference=read_reference(directory,rid)
            if reference['kind']!=kind:raise ValueError('A referência pertence a outro tipo de bloco.')
            item['reference']=descriptor(directory,reference)
        if colour!='auto' or rid:result[kind]=item
    if result:result['version']=1
    return result


def appearance(image,hint):
    """Soft similarity in [0,1]; no colour is excluded from counting."""
    if not hint:return None
    reference=hint.get('reference')
    if reference and reference['texture']['contrast']>=5:
        lab=cv2.cvtColor(image,cv2.COLOR_BGR2LAB).astype(np.float32);similarity=np.zeros(image.shape[:2],np.float32)
        for p in reference['prototypes']:
            difference=(lab-np.array(p,np.float32))/np.array([65,17,17],np.float32)
            similarity=np.maximum(similarity,np.exp(-.5*np.sum(difference*difference,axis=2)))
        return similarity
    colour=hint.get('colour','auto')
    if colour=='auto':return None
    hsv=cv2.cvtColor(image,cv2.COLOR_BGR2HSV).astype(np.float32);h,s,v=cv2.split(hsv)
    if colour=='preto':return np.clip((125-v)/85,0,1)
    if colour=='cinza':return np.clip((75-s)/65,0,1)
    if colour=='branco':return np.clip((v-130)/90,0,1)*np.clip((90-s)/70,0,1)
    center={'amarelo':28,'vermelho':0,'azul':110,'verde':60}[colour];delta=np.abs(h-center);delta=np.minimum(delta,180-delta)
    return np.exp(-.5*(delta/13)**2)*np.clip((s-20)/80,0,1)


def compare_reference(image,hint):
    reference=(hint or {}).get('reference')
    if not reference or reference['texture']['contrast']<5:return []
    measured=texture(image);expected=reference['texture'];reasons=[]
    if abs(measured['coherence']-expected['coherence'])>.55:reasons.append('O relevo difere da foto de referência; conferir o tipo e a área selecionada.')
    similarity=appearance(image,hint)
    if similarity is not None and float(np.mean(similarity))<.18:reasons.append('A aparência difere da foto de catálogo; iluminação, desgaste ou material podem explicar a diferença.')
    return reasons


def calibration_summary(calibration):
    parts=[]
    for kind in KINDS:
        hint=calibration.get(kind,{})
        if not hint:continue
        info=[]
        if hint.get('colour','auto')!='auto':info.append(COLOURS[hint['colour']].lower())
        if hint.get('reference'):info.append('foto: '+hint['reference']['label'])
        parts.append(kind+': '+', '.join(info))
    return '; '.join(parts) or 'Sem pistas adicionais'
