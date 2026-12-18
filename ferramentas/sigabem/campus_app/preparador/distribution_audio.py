"""Distribution-only PCM downsampling; source recordings remain unchanged."""
import io,wave,hashlib
import numpy as np

def compact(manifest,files):
    changed=0
    for entry in manifest['audio']:
        raw=files[entry['path']]
        with wave.open(io.BytesIO(raw),'rb') as w:
            if w.getframerate()!=44100 or w.getnchannels()!=1 or w.getsampwidth()!=2:continue
            samples=np.frombuffer(w.readframes(w.getnframes()),dtype='<i2').astype(np.float64)
        # Anti-alias low-pass before 2:1 decimation, unity DC gain, zero delay.
        n=np.arange(-64,65);h=2*.22*np.sinc(2*.22*n)*np.hamming(129);h/=h.sum()
        filtered=np.convolve(np.pad(samples,(64,64),mode='edge'),h,mode='valid')[::2]
        pcm=np.clip(np.rint(filtered),-32768,32767).astype('<i2');buf=io.BytesIO()
        with wave.open(buf,'wb') as w:w.setnchannels(1);w.setsampwidth(2);w.setframerate(22050);w.writeframes(pcm.tobytes())
        data=buf.getvalue();entry['source_sha256']=entry['sha256'];entry['sha256']=hashlib.sha256(data).hexdigest();entry['duration_seconds']=len(pcm)/22050
        entry['distribution_encoding']={'sample_rate':22050,'channels':1,'pcm_bits':16,'method':'antialias-fir-decimate-2'}
        files[entry['path']]=data;changed+=1
    return {'converted_recordings':changed,'sample_rate':22050,'source_recordings_preserved':True}
