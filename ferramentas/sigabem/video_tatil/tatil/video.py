"""Bounded local video decoding with rotation, HDR conversion and disk cache."""
import hashlib,json,re,subprocess,time,os
from pathlib import Path
import cv2
import imageio_ffmpeg

CREATE_NO_WINDOW = 0x08000000 if os.name == 'nt' else 0


def atomic_json(path, value):
    path=Path(path);tmp=path.with_suffix(path.suffix+'.tmp')
    tmp.write_text(json.dumps(value,ensure_ascii=False,indent=2),encoding='utf-8')
    tmp.replace(path)


def file_hash(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda:stream.read(1024*1024),b''):h.update(block)
    return h.hexdigest()


def probe(path):
    path=Path(path).resolve()
    if not path.is_file():raise ValueError('Arquivo de vídeo não encontrado.')
    ffmpeg=imageio_ffmpeg.get_ffmpeg_exe()
    proc=subprocess.run([ffmpeg,'-hide_banner','-i',str(path)],capture_output=True,encoding='utf-8',errors='replace',timeout=25,creationflags=CREATE_NO_WINDOW)
    log=proc.stderr
    stream=next((line for line in log.splitlines() if 'Video:' in line and 'attached pic' not in line),'')
    duration=re.search(r'Duration: (\d+):(\d+):(\d+(?:\.\d+)?)',log)
    size=re.search(r'\b(\d{2,5})x(\d{2,5})\b',stream)
    fps=re.search(r'([\d.]+) fps',stream)
    if not size:raise ValueError('Formato não reconhecido ou vídeo sem imagem válida.')
    duration_source='container'
    if duration:
        seconds=int(duration[1])*3600+int(duration[2])*60+float(duration[3])
    else:
        # MediaRecorder/WebKit WebM streams often omit the duration header.
        # Inspect packet timestamps without decoding, transcoding or editing evidence.
        scan=subprocess.run([ffmpeg,'-hide_banner','-loglevel','error','-nostdin','-i',str(path),
            '-map','0:v:0','-c','copy','-t','1801','-progress','pipe:1','-f','null','-'],
            capture_output=True,encoding='utf-8',errors='replace',timeout=60,creationflags=CREATE_NO_WINDOW)
        times=[int(v)/1_000_000 for v in re.findall(r'^out_time_us=(\d+)$',scan.stdout,re.MULTILINE)]
        if scan.returncode or not times or max(times)<=0:raise ValueError('Não foi possível determinar a duração pelos quadros do vídeo.')
        seconds=max(times);duration_source='packet_timestamps'
    width,height=map(int,size.groups())
    rotation=re.search(r'rotation of ([-\d.]+)',log)
    if rotation and int(round(float(rotation[1])))%180:width,height=height,width
    if seconds<=0 or seconds>1800:raise ValueError('Use um vídeo entre 1 segundo e 30 minutos; divida gravações maiores.')
    if width*height>40_000_000:raise ValueError('Resolução acima do limite de 40 megapixels.')
    return {'source_name':path.name,'source_bytes':path.stat().st_size,'duration_seconds':seconds,'duration_source':duration_source,'width':width,'height':height,'fps':float(fps[1]) if fps else None,'hdr':any(s in stream for s in ['arib-std-b67','smpte2084']),'codec_description':stream.strip()}


def validate_window(meta,interval_ms,expected_duration_ms=None):
    if interval_ms is None:return
    if not (isinstance(interval_ms,(list,tuple)) and len(interval_ms)==2 and all(type(x) is int for x in interval_ms) and 0<=interval_ms[0]<interval_ms[1]):raise ValueError('Intervalo de vídeo inválido; use [início,fim] em milissegundos inteiros.')
    actual=meta['duration_seconds']*1000
    if interval_ms[1]>actual+250:raise ValueError('Sincronização pendente: o intervalo ultrapassa a duração real do vídeo.')
    if expected_duration_ms is not None and (type(expected_duration_ms) is not int or abs(expected_duration_ms-actual)>250):raise ValueError('Sincronização pendente: a duração da tomada diverge do arquivo em mais de 250 ms.')


def decode(path, directory, meta, fps=2., progress=lambda *a:None, cancel=None,interval_ms=None):
    validate_window(meta,interval_ms)
    directory=Path(directory);directory.mkdir(parents=True,exist_ok=True)
    manifest=directory/'decoded.json'
    if manifest.exists():
        old=json.loads(manifest.read_text(encoding='utf-8'))
        files=sorted(directory.glob('frame-*.jpg'))
        if old['sample_fps']==fps and len(files)==old['frames'] and old.get('interval_ms')==interval_ms:return files,old
    ffmpeg=imageio_ffmpeg.get_ffmpeg_exe()
    # fps drops unused frames before expensive HDR conversion. Rotation is automatic.
    vf=f'fps={fps},scale=trunc(iw*min(1\\,1024/max(iw\\,ih))/2)*2:trunc(ih*min(1\\,1024/max(iw\\,ih))/2)*2'
    if meta['hdr']:vf+=',zscale=t=linear:npl=100,format=gbrpf32le,tonemap=tonemap=hable:desat=0,zscale=p=bt709:t=bt709:m=bt709:r=tv'
    vf+=',format=yuv420p'
    command=[ffmpeg,'-y','-nostdin','-hide_banner','-loglevel','error','-threads','2','-filter_threads','2','-i',str(Path(path).resolve()),'-an','-sn','-vf',vf,'-start_number','0','-q:v','3',str(directory/'frame-%06d.jpg')]
    if interval_ms is not None:
        # Accurate input seeking decodes from the preceding keyframe but drops
        # pre-window frames; output is only analysis JPEGs, never a replacement video.
        idx=command.index('-i');command[idx:idx]=['-ss',f'{interval_ms[0]/1000:.3f}']
        idx=command.index('-an');command[idx:idx]=['-t',f'{(interval_ms[1]-interval_ms[0])/1000:.3f}']
    started=time.perf_counter()
    with (directory/'decoder.log').open('wb') as log:
        process=subprocess.Popen(command,stdout=subprocess.DEVNULL,stderr=log,creationflags=CREATE_NO_WINDOW)
        try:
            while process.poll() is None:
                if cancel and cancel.is_set():raise InterruptedError('Processamento cancelado.')
                n=len(list(directory.glob('frame-*.jpg')))
                duration=(interval_ms[1]-interval_ms[0])/1000 if interval_ms else meta['duration_seconds']
                progress('Extraindo quadros',min(.25,n/max(1,duration*fps)*.25))
                time.sleep(.3)
            if process.returncode:raise ValueError('Falha ao decodificar o vídeo. Consulte decoder.log.')
        finally:
            if process.poll() is None:process.terminate();process.wait(timeout=5)
    files=sorted(directory.glob('frame-*.jpg'))
    if len(files)<2:raise ValueError('Vídeo muito curto para acompanhar o piso.')
    manifest_data={'frames':len(files),'sample_fps':fps,'decode_seconds':round(time.perf_counter()-started,3),'filter':vf}
    if interval_ms is not None:manifest_data['interval_ms']=interval_ms
    atomic_json(manifest,manifest_data)
    return files,manifest_data
