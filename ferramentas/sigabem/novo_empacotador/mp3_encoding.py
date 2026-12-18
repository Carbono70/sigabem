"""MP3 distribution cache, separate from original speech identity and approval."""
import copy
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile

from .config import ConfigurationError,digest
from .recording_library import _file_hash,RecordingLibrary,MAX_METADATA_BYTES
from .recording_identity import _require,_sha256
from .speech_jobs import _write_new

METHOD='mp3-distribution/1'
CONTRACT='sigabem.mp3-encoding/1'
PROFILES={name:{'id':name,'codec':'libmp3lame','format':'mp3','bitrate_kbps':rate,'sample_rate_hz':44100,'channels':1} for name,rate in [('A2',32),('A3',48),('high-96',96)]}


def _mpeg_info(path,profile):
    length=path.stat().st_size;frames=0;metadata_frames=0
    with path.open('rb') as stream:
        header=stream.read(10)
        if header[:3]==b'ID3':
            _require(len(header)==10 and all(b<128 for b in header[6:10]),'Invalid ID3 header')
            skip=sum(b<<(7*(3-i)) for i,b in enumerate(header[6:10]))
            stream.seek(10+skip+(10 if header[5]&16 else 0))
        else:stream.seek(0)
        while stream.tell()<length:
            start=stream.tell();head=stream.read(4)
            if head[:3]==b'TAG' and length-start==128:stream.seek(length);break
            _require(len(head)==4,'Truncated MP3 frame')
            bits=int.from_bytes(head,'big')
            _require(bits&0xffe00000==0xffe00000 and (bits>>19)&3==3 and (bits>>17)&3==1,'Expected MPEG-1 Layer III frame')
            index=(bits>>12)&15;rate_index=(bits>>10)&3
            _require(1<=index<=14 and rate_index<3,'Invalid MPEG rate')
            rate=(44100,48000,32000)[rate_index]
            bitrate=(0,32,40,48,56,64,80,96,112,128,160,192,224,256,320)[index]
            frame_size=144000*bitrate//rate+((bits>>9)&1)
            _require(start+frame_size<=length and frame_size>=25,'Truncated MP3 samples')
            _require(rate==profile['sample_rate_hz'] and (bits>>6)&3==3,'MP3 rate/channels differ from profile')
            stream.seek(start+4+(0 if bits&(1<<16) else 2)+17)
            tag=stream.read(4)
            metadata=frames==0 and tag in (b'Info',b'Xing')
            _require(bitrate==profile['bitrate_kbps'] or metadata,'MP3 bitrate differs from profile')
            if metadata:metadata_frames+=1
            frames+=1;stream.seek(start+frame_size)
    _require(frames>metadata_frames,'MP3 has no audio frames')
    return {'frames':frames,'metadata_frames':metadata_frames,'bitrate_kbps':profile['bitrate_kbps'],'sample_rate_hz':44100,'channels':1}


def _decode_info(path):
    import numpy as np
    import soundfile as sf
    frames=0
    with sf.SoundFile(str(path)) as stream:
        _require(stream.format=='MP3','Decoded file is not MP3')
        rate=stream.samplerate;channels=stream.channels
        while True:
            block=stream.read(65536,dtype='float32',always_2d=True)
            if not len(block):break
            _require(np.isfinite(block).all(),'Nonfinite decoded samples')
            frames+=len(block)
    _require(frames>0,'Decoded MP3 empty')
    return {'frames':frames,'sample_rate_hz':rate,'channels':channels,'duration_seconds':frames/rate}


class Mp3Cache:
    def __init__(self,root,encoder,*,runner=None,decoder=None):
        self.root=Path(root).resolve();self.encoder=Path(encoder).resolve()
        self.runner=runner or subprocess.run;self.decoder=decoder or _decode_info

    def _path(self,*parts):
        path=self.root.joinpath(*parts).resolve()
        _require(path.is_relative_to(self.root),'Encoding file outside cache')
        return path

    def _encoder_identity(self):
        checksum,size=_file_hash(self.encoder)
        result=self.runner([str(self.encoder),'-version'],capture_output=True,check=True,timeout=120)
        version=result.stdout.decode('utf-8',errors='replace').splitlines()
        _require(bool(version) and version[0].startswith('ffmpeg version '),'Unrecognized encoder executable')
        _require(_file_hash(self.encoder)==(checksum,size),'Encoder changed during inspection')
        return {'sha256':checksum,'bytes':size,'version':version[0]}

    def _validate(self,path,record,profile,original):
        before=path.stat()
        _require(_file_hash(path)==(record['file_sha256'],record['bytes']),'Encoded MP3 integrity differs')
        mpeg=_mpeg_info(path,profile);decoded=self.decoder(path)
        _require(decoded['sample_rate_hz']==profile['sample_rate_hz'] and decoded['channels']==1,'Decoded MP3 format differs')
        tolerance=1/profile['sample_rate_hz']+1/original['wave']['pcm_format']['sample_rate_hz']
        _require(abs(decoded['duration_seconds']-original['wave']['duration_seconds'])<=tolerance,'MP3 duration differs from original WAV')
        _require(mpeg==record['mpeg'] and decoded==record['decoded'],'MP3 measured facts differ from receipt')
        from .model_inventory import _signature
        _require(_signature(before)==_signature(path.stat()),'MP3 changed during validation')

    def encode(self,library,identity,record_key,profile_id):
        _require(isinstance(library,RecordingLibrary),'Original recording library required')
        _require(isinstance(profile_id,str) and profile_id in PROFILES,'Unsupported explicit encoding profile')
        original=library.get(identity,record_key)
        _require(original['wave']['pcm_format']['channels']==1,'Original must be mono')
        _require(not self.root.is_relative_to(library.root),'Distribution cache must be separate from originals')
        profile=copy.deepcopy(PROFILES[profile_id]);encoder=self._encoder_identity()
        options=['-map','0:a:0','-vn','-map_metadata','-1','-c:a',profile['codec'],'-b:a',str(profile['bitrate_kbps'])+'k','-ar','44100','-ac','1','-write_xing','1','-id3v2_version','3']
        spec={'contract':CONTRACT,'method_version':METHOD,'method_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
              'source_sha256':original['file_sha256'],'profile':profile,'encoder':encoder,'options':options}
        key=digest(spec);metadata=self._path('records',key+'.json');source='reused'
        try:
            if metadata.exists():
                with metadata.open('rb') as stream:raw=stream.read(MAX_METADATA_BYTES+1)
                _require(len(raw)<=MAX_METADATA_BYTES,'Encoding metadata too large')
                record=json.loads(raw)
                _require(isinstance(record,dict) and set(record)=={'key','specification','file_sha256','bytes','mpeg','decoded','reviewed','receipt_sha256'},'Invalid encoding receipt')
                _require(record['key']==key and record['specification']==spec and record['reviewed'] is False,'Encoding identity differs')
                _require(record['receipt_sha256']==digest({k:v for k,v in record.items() if k!='receipt_sha256'}),'Encoding receipt hash differs')
                _sha256(record['file_sha256'],'file_sha256')
                blob=self._path('blobs',record['file_sha256']+'.mp3')
                self._validate(blob,record,profile,original)
            else:
                source='encoded';staging=self._path('staging');staging.mkdir(parents=True,exist_ok=True)
                with tempfile.TemporaryDirectory(dir=staging) as temporary:
                    folder=Path(temporary).resolve();_require(folder.is_relative_to(staging),'Staging outside cache')
                    wav=folder/'original.wav';mp3=folder/'encoded.mp3'
                    library.copy_verified(identity,record_key,wav)
                    self.runner([str(self.encoder),'-nostdin','-hide_banner','-loglevel','error','-n','-i',str(wav),*options,str(mp3)],capture_output=True,check=True,timeout=120)
                    _require(_file_hash(wav)==(original['file_sha256'],original['bytes']),'Staged original changed during encoding')
                    _require(_file_hash(self.encoder)==(encoder['sha256'],encoder['bytes']),'Encoder changed during encoding')
                    sha,size=_file_hash(mp3)
                    record={'key':key,'specification':spec,'file_sha256':sha,'bytes':size,'mpeg':_mpeg_info(mp3,profile),'decoded':self.decoder(mp3),'reviewed':False}
                    record['receipt_sha256']=digest(record)
                    self._validate(mp3,record,profile,original)
                    blob=self._path('blobs',sha+'.mp3');RecordingLibrary._install(mp3,blob)
                    self._validate(blob,record,profile,original)
                    try:_write_new(metadata,record)
                    except FileExistsError:
                        _require(json.loads(metadata.read_text(encoding='utf-8'))==record,'Conflicting immutable encoding receipt')
            return {**record,'source_record_key':record_key,'source_identity_key':identity['key'],'source':source,'path':str(blob),'approval_granted':False}
        except (OSError,ValueError,KeyError,TypeError,RuntimeError,subprocess.SubprocessError) as error:
            if isinstance(error,ConfigurationError):raise
            raise ConfigurationError('MP3 encoding failed: '+str(error)) from error
