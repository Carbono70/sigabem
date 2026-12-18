"""Offline speech worker in a dedicated environment; JSON protocol for the Editor."""
import argparse
from datetime import datetime, timezone
import json
import os
import re
from pathlib import Path
import sys

os.environ['HF_HUB_OFFLINE'] = '1'
os.environ['HF_HUB_DISABLE_TELEMETRY'] = '1'

def metadata(path):
    import av
    result={}
    with av.open(str(path)) as container:
        result['duration_s']=(container.duration or 0)/av.time_base
        tags=dict(container.metadata)
        for stream in container.streams:tags.update(stream.metadata)
        for key,value in tags.items():
            if 'location' not in key.lower():continue
            match=re.search(r'([+-]\d{1,2}(?:\.\d+)?)([+-]\d{1,3}(?:\.\d+)?)',str(value))
            if match:
                lat,lon=map(float,match.groups())
                if -90<=lat<=90 and -180<=lon<=180:result.update(geometry={'type':'Point','coordinates':[lon,lat]},location_source=key)
    return result

def transcribe(path, model_path, model=None):
    import av
    geo=metadata(path)
    with av.open(str(path)) as container:
        if not container.streams.audio:
            return {**geo,'status': 'no_audio', 'transcript': '', 'segments': [], 'audio_streams': 0}, model
        duration = (container.duration or 0) / av.time_base
    if model is None:
        from faster_whisper import WhisperModel
        model = WhisperModel(str(model_path), device='cpu', compute_type='int8', cpu_threads=min(8, os.cpu_count() or 4), local_files_only=True)
    segments, info = model.transcribe(str(path), language='pt', beam_size=5, vad_filter=True, condition_on_previous_text=False, word_timestamps=True)
    parts = [{'start': round(s.start, 2), 'end': round(s.end, 2), 'text': s.text.strip(), 'words':[{'word':w.word,'start':round(w.start,2),'end':round(w.end,2)} for w in (s.words or [])], 'avg_logprob': round(s.avg_logprob, 4), 'no_speech_prob': round(s.no_speech_prob, 4)} for s in segments]
    retried = not parts
    if retried:
        segments, info = model.transcribe(str(path), language='pt', beam_size=5, vad_filter=False, condition_on_previous_text=False, no_speech_threshold=0.5, log_prob_threshold=-0.8, word_timestamps=True)
        parts = [{'start': round(s.start, 2), 'end': round(s.end, 2), 'text': s.text.strip(), 'words':[{'word':w.word,'start':round(w.start,2),'end':round(w.end,2)} for w in (s.words or [])], 'avg_logprob': round(s.avg_logprob, 4), 'no_speech_prob': round(s.no_speech_prob, 4)} for s in segments if s.avg_logprob >= -0.8 and s.no_speech_prob < 0.5]
    text = ' '.join(s['text'] for s in parts).strip()
    return {**geo,'status': 'transcribed' if text else 'no_speech', 'transcript': text, 'segments': parts, 'vad_retry': retried, 'audio_streams': 1, 'duration_s': duration, 'language': info.language, 'model': 'Systran/faster-whisper-small', 'device': 'cpu/int8', 'at': datetime.now(timezone.utc).isoformat()}, model

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--model', required=True, type=Path)
    parser.add_argument('--file', type=Path)
    parser.add_argument('--jobs', type=Path)
    parser.add_argument('--output', type=Path)
    parser.add_argument('--metadata-only',action='store_true')
    args = parser.parse_args()
    if args.metadata_only:
        print(json.dumps(metadata(args.file)));return
    if args.file:
        result, _ = transcribe(args.file, args.model)
        print(json.dumps(result, ensure_ascii=True)); return
    jobs = json.loads(args.jobs.read_text(encoding='utf-8'))
    args.output.mkdir(parents=True, exist_ok=True)
    model = None
    for i, job in enumerate(jobs, 1):
        target = args.output / (job['id'].split('/')[-1] + '.json')
        if target.exists() and json.loads(target.read_text(encoding='utf-8')).get('status') not in ('error', 'no_speech'):
            print(f'{i}/{len(jobs)} already processed: {job["name"]}', flush=True); continue
        print(f'{i}/{len(jobs)} processing: {job["name"]}', flush=True)
        try: result, model = transcribe(Path(job['path']), args.model, model)
        except Exception as error: result = {'status': 'error', 'error': str(error), 'transcript': '', 'segments': []}
        result.update(id=job['id'], name=job['name'])
        temporary = target.with_suffix('.tmp')
        temporary.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8'); temporary.replace(target)
        print(json.dumps({'status': result['status'], 'characters': len(result['transcript']), 'error': result.get('error')}, ensure_ascii=True), flush=True)

if __name__ == '__main__': main()
