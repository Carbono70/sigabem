"""Explicit offline Supertonic-2 adapter; no legacy producer imports."""
import copy
import hashlib
import json
import math
from pathlib import Path
import sys
import threading
import wave

from .config import ConfigurationError, digest
from .model_inventory import inventory_files, verify_inventory
from .recording_identity import recording_identity
from .speech_text import prepare_speech_text

METHOD = 'supertonic2-renderer/1'
REVISION = '75e6727618a02f323c720cba9478152d4bc16ca4'
MODEL_FILES = ('config.json', 'LICENSE', 'voice_styles/F3.json',
    'onnx/duration_predictor.onnx', 'onnx/text_encoder.onnx',
    'onnx/vector_estimator.onnx', 'onnx/vocoder.onnx',
    'onnx/tts.json', 'onnx/unicode_indexer.json')
LOCK = threading.Lock()


def _require(ok, message):
    if not ok: raise ConfigurationError(message)


def validate_settings(audio):
    _require(isinstance(audio, dict), 'Audio settings must be explicit')
    for field, value in (('engine','supertonic-2'), ('voice','ana'),
                         ('provider_voice_id','F3'), ('model_revision',REVISION)):
        _require(audio.get(field)==value, 'Unsupported explicit setting: '+field)
    speed=audio.get('speed')
    _require(type(speed) in (int,float) and math.isfinite(speed) and .75<=speed<=1.5,
             'Speed must be between 0.75 and 1.50')
    _require(type(audio.get('steps')) is int and audio['steps']==10,
             'This adapter supports exactly 10 synthesis steps')
    _require(type(audio.get('seed')) is int and 0<=audio['seed']<=4294967295,
             'Seed must be an explicit unsigned 32-bit integer')
    _require(audio.get('numbers_to_words') is False,
             'This adapter requires the explicit dictionary-only configuration')
    return copy.deepcopy(audio)


def _runtime():
    import numpy as np
    import soundfile as sf
    import onnxruntime as ort
    import supertonic
    from supertonic import TTS
    package=Path(supertonic.__file__).resolve().parent
    sources=inventory_files(package,[p.relative_to(package).as_posix() for p in package.rglob('*.py')])
    binaries={}
    for label, module in (('numpy',np),('onnxruntime',ort)):
        directory=Path(module.__file__).resolve().parent
        paths=[p.relative_to(directory).as_posix() for p in directory.rglob('*') if p.is_file() and p.suffix.lower() in ('.dll','.pyd')]
        if paths: binaries[label]=inventory_files(directory,paths)
        extra=directory.parent/(label+'.libs')
        if extra.is_dir():
            paths=[p.relative_to(extra).as_posix() for p in extra.rglob('*') if p.is_file() and p.suffix.lower() in ('.dll','.pyd')]
            if paths:binaries[label+'.libs']=inventory_files(extra,paths)
    import _soundfile_data
    directory=Path(_soundfile_data.__file__).resolve().parent
    paths=[p.relative_to(directory).as_posix() for p in directory.rglob('*') if p.is_file() and p.suffix.lower() in ('.dll','.so','.dylib')]
    if paths:binaries['libsndfile']=inventory_files(directory,paths)
    body={'adapter':METHOD, 'adapter_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
          'python':sys.version, 'numpy':np.__version__, 'soundfile':sf.__version__,
          'libsndfile':sf.__libsndfile_version__, 'onnxruntime':ort.__version__,
          'supertonic':supertonic.__version__, 'supertonic_sources':sources, 'runtime_binaries':binaries,
          'intra_op_num_threads':4, 'inter_op_num_threads':1,
          'language':'pt', 'max_chunk_length':300, 'silence_duration':.3}
    return np, TTS, body



def prepare_request(text, audio, model_root, expected_inventory, *, runtime_factory=None):
    """Resolve current identity without constructing/loading the TTS engine."""
    audio=validate_settings(audio)
    prepared=prepare_speech_text(text,audio)
    _require(len(prepared['synthesis_text'])<=12000, 'Speech text exceeds 12000 characters')
    _require(isinstance(expected_inventory,dict) and set(expected_inventory)==set(MODEL_FILES),
             'Explicit complete inventory required for this adapter')
    model_root=Path(model_root).resolve()
    with LOCK:
        inventory=verify_inventory(model_root,expected_inventory)
        try:
            _, _, runtime=(runtime_factory or _runtime)()
            config=json.loads((model_root/'onnx/tts.json').read_text(encoding='utf-8'))
            rate=config['ae']['sample_rate']
            _require(type(rate) is int and rate>0, 'Model sample rate invalid')
            identity=recording_identity(prepared['display_text'],prepared['synthesis_text'],audio,
                model_inventory=inventory,normalizer_revision=prepared['normalizer_revision'],
                renderer_fingerprint=digest(runtime),pcm_format=dict(container='wav',sample_rate_hz=rate,channels=1,sample_format='pcm_s16le'))
            verify_inventory(model_root,expected_inventory)
            return {'identity':identity,'prepared_text':prepared,'sample_rate':rate}
        except (OSError,ValueError,KeyError,TypeError,ImportError,RuntimeError) as error:
            if isinstance(error,ConfigurationError):raise
            raise ConfigurationError('Speech request preparation failed: '+str(error)) from error


def render(text, audio, model_root, expected_inventory, output_directory, *, runtime_factory=None):
    """Generate one short original WAV and provenance, without package approval.

    No persistent loaded-model cache, downloads, alternate voices or overwrites.
    runtime_factory is solely a dependency seam for deterministic unit tests.
    """
    audio=validate_settings(audio)
    prepared=prepare_speech_text(text,audio)
    _require(len(prepared['synthesis_text'])<=12000, 'Speech text exceeds 12000 characters')
    _require(isinstance(expected_inventory,dict) and set(expected_inventory)==set(MODEL_FILES),
             'Explicit complete inventory required for this adapter')
    model_root=Path(model_root).resolve()
    output=Path(output_directory).resolve()
    _require(not output.is_relative_to(model_root), 'Output cannot be inside the model directory')
    with LOCK:
        inventory=verify_inventory(model_root,expected_inventory)
        try:
            np, factory, runtime=(runtime_factory or _runtime)()
            config=json.loads((model_root/'onnx/tts.json').read_text(encoding='utf-8'))
            rate=config['ae']['sample_rate']
            _require(type(rate) is int and rate>0, 'Model sample rate invalid')
            pcm=dict(container='wav',sample_rate_hz=rate,channels=1,sample_format='pcm_s16le')
            renderer_fingerprint=digest(runtime)
            identity=recording_identity(prepared['display_text'],prepared['synthesis_text'],audio,
                model_inventory=inventory,normalizer_revision=prepared['normalizer_revision'],
                renderer_fingerprint=renderer_fingerprint,pcm_format=pcm)
            engine=factory(model='supertonic-2',model_dir=model_root,auto_download=False,
                           intra_op_num_threads=4,inter_op_num_threads=1)
            _require(engine.sample_rate==rate, 'Loaded model rate differs from inventory metadata')
            style=engine.get_voice_style(voice_name=audio['provider_voice_id'])
            # Verify bytes again after loading. No old in-memory model survives a run.
            verify_inventory(model_root,expected_inventory)
            state=np.random.get_state()
            try:
                np.random.seed(audio['seed'])
                samples,_=engine.synthesize(prepared['synthesis_text'],voice_style=style,
                    lang='pt',total_steps=audio['steps'],speed=audio['speed'],
                    max_chunk_length=300,silence_duration=.3,verbose=False)
            finally: np.random.set_state(state)
            samples=np.asarray(samples,dtype=np.float32).reshape(-1)
            _require(samples.size>0 and np.isfinite(samples).all(), 'Empty or nonfinite synthesis')
            peak=float(np.max(np.abs(samples)))
            _require(peak>.00001, 'Silent synthesis')
            gain=min(1.0,.98/peak)
            encoded=np.rint(np.clip(samples*gain,-1.0,1.0)*32767).astype('<i2').tobytes()
            verify_inventory(model_root,expected_inventory)
            # Reserve a new caller-selected directory; never replace previous output.
            output.mkdir(parents=True,exist_ok=False)
            path=output/'original.wav'
            try:
                with wave.open(str(path),'wb') as writer:
                    writer.setnchannels(1);writer.setsampwidth(2);writer.setframerate(rate)
                    writer.writeframes(encoded)
                result={'format':'sigabem.speech-render/1','method_version':METHOD,
                    'identity':identity,'prepared_text':prepared,'runtime':runtime,
                    'file_name':'original.wav','file_sha256':hashlib.sha256(path.read_bytes()).hexdigest(),
                    'bytes':path.stat().st_size,'frames':len(samples),'duration_seconds':len(samples)/rate,
                    'peak_before_encoding':peak,'gain_applied':gain,'reviewed':False,
                    'approval_granted':False,'downloads_allowed':False}
                (output/'render.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
                return result
            except Exception:
                # An incomplete caller-owned directory is diagnostic evidence, not a cache hit.
                raise
        except (OSError,ValueError,KeyError,TypeError,ImportError,RuntimeError) as error:
            if isinstance(error,ConfigurationError): raise
            raise ConfigurationError('Local speech generation failed: '+str(error)) from error
