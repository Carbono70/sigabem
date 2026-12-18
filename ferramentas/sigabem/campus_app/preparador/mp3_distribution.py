"""MP3 delivery cache: original synthesis WAVs and their approvals are untouched."""
import io,json,subprocess
from pathlib import Path
import soundfile as sf
from core import digest,encoded,require,save_json
PROFILE={'format':'mp3','codec':'MPEG Layer III','mode':'CONSTANT','compression_level':0.9,'profile_version':1,'encoder':'libsndfile-'+sf.__libsndfile_version__}

COMPACT_PROFILE={**PROFILE,'profile_version':2,'sample_rate':22050,'resampler':'ffmpeg-swresample','purpose':'speech-compact','encoder':'ffmpeg-7.1-libmp3lame','bitrate_kbps':24}
HIGH_PROFILE={**PROFILE,'profile_version':3,'sample_rate':44100,'purpose':'speech-high-quality','encoder':'ffmpeg-7.1-libmp3lame','bitrate_kbps':96}
A2_PROFILE={**HIGH_PROFILE,'profile_version':4,'purpose':'speech-a2','bitrate_kbps':32}
A3_PROFILE={**HIGH_PROFILE,'profile_version':4,'purpose':'speech-a3','bitrate_kbps':48}

def convert(entry,source,cache,profile=None):
    profile=profile or PROFILE
    raw=source.read_bytes();require(digest(raw)==entry['sha256'],'WAV de origem com hash divergente.')
    key=digest(encoded({'source_sha256':entry['sha256'],'profile':profile}))
    cache.mkdir(parents=True,exist_ok=True);target=cache/(key+'.mp3');meta=cache/(key+'.json')
    saved=None
    if target.is_file() and meta.is_file():
        try:
            candidate=json.loads(meta.read_text(encoding='utf-8'));data=target.read_bytes()
            if candidate['sha256']==digest(data) and candidate['profile']==profile:saved=candidate
        except (ValueError,KeyError):pass
    if saved is None:
        samples,rate=sf.read(io.BytesIO(raw),dtype='float32',always_2d=True)
        require(samples.shape[1]==1 and rate==44100,'Perfil MP3 aprovado exige fonte mono 44100 Hz.')
        output_rate=profile.get('sample_rate',rate)
        temp=target.with_suffix('.pending.mp3')
        try:
            if output_rate!=rate or profile.get('bitrate_kbps'):
                from core import BASE
                ffmpeg=BASE.parents[3]/'runtime/packages/vistoria/imageio_ffmpeg/binaries/ffmpeg-win-x86_64-v7.1.exe'
                subprocess.run([str(ffmpeg),'-v','error','-i',str(source),'-ar',str(output_rate),'-ac','1','-c:a','libmp3lame','-b:a',str(profile.get('bitrate_kbps',24))+'k',str(temp)],capture_output=True,check=True)
            else:sf.write(temp,samples,output_rate,format='MP3',compression_level=.9,bitrate_mode='CONSTANT')
            decoded,decoded_rate=sf.read(temp,dtype='float32',always_2d=True)
            require(decoded_rate==output_rate and decoded.shape[1]==samples.shape[1] and abs(len(decoded)/output_rate-len(samples)/rate)<=1/output_rate,'Conversão mudou duração ou canais.')
            data=temp.read_bytes();require(bool(data),'MP3 vazio.')
            saved={'sha256':digest(data),'source_sha256':entry['sha256'],'profile':profile,'bytes':len(data),'duration_seconds':len(decoded)/output_rate}
            temp.replace(target);save_json(meta,saved)
        finally:temp.unlink(missing_ok=True)
    result={**entry,'path':'audio/'+key+'.mp3','mime_type':'audio/mpeg','sha256':saved['sha256'],'source_sha256':saved['source_sha256'],'duration_seconds':saved['duration_seconds'],'distribution_encoding':profile}
    return result,target.read_bytes()

def encode_manifest(m,audio_dir,cache,compact=False,quality=None):
    files={};entries=[]
    for entry in m['audio']:
        profile={'A2':A2_PROFILE,'A3':A3_PROFILE,'high-96':HIGH_PROFILE}.get(quality,COMPACT_PROFILE if compact else PROFILE)
        converted,data=convert(entry,audio_dir/Path(entry['path']).name,cache,profile)
        files[converted['path']]=data;entries.append(converted)
    m['audio']=entries
    # Agreed consumer capability; older apps must reject instead of misreading MP3.
    cap='mp3-audio-v1'
    if cap not in m['compatibility']['required_features']:m['compatibility']['required_features'].append(cap)
    version=m['compatibility']['min_app_version']
    if tuple(map(int,version.split('.')))<(0,10,0):m['compatibility']['min_app_version']='0.10.0'
    return files
