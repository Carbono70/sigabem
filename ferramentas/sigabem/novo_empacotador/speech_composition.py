"""Exact-text clip planning and existing SigaBem playlist contract assembly."""
import copy
import hashlib
import math
import re

from .config import ConfigurationError,digest

PLAN='sigabem.speech-plan/1'
METHOD='sentence-plan/1'
PLAYLISTS='recorded-audio-playlists-v1'
ABBREVIATIONS={'sr','sra','dr','dra','prof','profa','av','rod','etc','ex','aprox','tel','n','núm','art','pág'}


def _require(ok,message):
    if not ok:raise ConfigurationError(message)


def _sha(text):return hashlib.sha256(text.encode('utf-8')).hexdigest()


def split_sentences(text):
    _require(isinstance(text,str) and bool(text.strip()),'Nonempty narration text required')
    parts=[];start=0
    for match in re.finditer(r'(?<=[.!?])[ \t\r\n]+(?=\S)',text):
        if text[match.start()-1]=='.':
            prefix=text[:match.start()-1]
            token=re.search(r'([^\s]+)$',prefix)
            token=token.group(1) if token else ''
            if token.casefold() in ABBREVIATIONS or token.isdigit():continue
            if len(token)==1 and token.isalpha():
                context=prefix[:-len(token)]
                if not re.search(r'(?:bloco|setor|ala|acesso|porta)\s+$',context,re.I):continue
        parts.append({'text':text[start:match.start()],'separator_after':match.group()});start=match.end()
    parts.append({'text':text[start:],'separator_after':''})
    _require(''.join(p['text']+p['separator_after'] for p in parts)==text,'Sentence reconstruction differs')
    return parts


def plan(catalog,concatenate_sentences):
    _require(type(concatenate_sentences) is bool,'Explicit concatenate_sentences boolean required')
    _require(isinstance(catalog,list) and bool(catalog),'Nonempty narration catalog required')
    clips={};entries=[];ids=set()
    for item in catalog:
        _require(isinstance(item,dict) and set(item)=={'id','text'},'Catalog entries require only id/text')
        identifier=item['id'];text=item['text']
        _require(isinstance(identifier,str) and identifier.strip() and identifier not in ids,'Narration IDs must be unique')
        _require(isinstance(text,str) and bool(text.strip()) and len(text)<=12000,'Narration text requires 1 to 12000 characters')
        ids.add(identifier)
        pieces=split_sentences(text) if concatenate_sentences else [{'text':text,'separator_after':''}]
        parts=[]
        for piece in pieces:
            key='clip-request:'+_sha(piece['text'])
            clips.setdefault(key,{'id':key,'text':piece['text']})
            parts.append({'request_id':key,'separator_after':piece['separator_after']})
        entries.append({'id':identifier,'text':text,'text_hash':_sha(text),'parts':parts})
    body={'format':PLAN,'method_version':METHOD,'concatenate_sentences':concatenate_sentences,'clips':list(clips.values()),'entries':entries}
    return {'key':digest(body),**body}


def assemble(planned,receipts,encodings):
    _require(isinstance(planned,dict) and isinstance(planned.get('entries'),list),'Speech plan required')
    expected=plan([{'id':e['id'],'text':e['text']} for e in planned['entries']],planned.get('concatenate_sentences'))
    _require(planned==expected,'Speech plan changed or was rehashed inconsistently')
    _require(isinstance(receipts,list) and isinstance(encodings,dict),'Receipts/encodings required')
    by_request={}
    for receipt in receipts:
        _require(isinstance(receipt,dict) and receipt.get('status')=='ready' and isinstance(receipt.get('request_id'),str),'Only ready recording receipts are accepted')
        _require(receipt['request_id'] not in by_request,'Duplicate recording receipt')
        by_request[receipt['request_id']]=receipt
    required={c['id'] for c in planned['clips']}
    _require(set(by_request)==required and set(encodings)==required,'Missing or foreign clip result')
    physical={};bindings={};files={};durations={}
    core=('key','specification','file_sha256','bytes','mpeg','decoded','reviewed')
    for clip in planned['clips']:
        request_id=clip['id'];record=by_request[request_id];encoded=encodings[request_id]
        _require(record['prepared_text']['display_text']==clip['text'],'Recorded clip text differs from plan')
        _require(isinstance(encoded,dict) and all(k in encoded for k in core),'Encoding receipt incomplete')
        spec=encoded['specification']
        _require(spec.get('contract')=='sigabem.mp3-encoding/1' and encoded['key']==digest(spec),'Encoding identity invalid')
        _require(encoded.get('receipt_sha256')==digest({k:encoded[k] for k in core}),'Encoding receipt altered')
        _require(encoded.get('source_record_key')==record['record_key'] and encoded.get('source_identity_key')==record['identity_key'] and spec['source_sha256']==record['file_sha256'],'Encoding belongs to another original recording')
        duration=encoded['decoded']['duration_seconds']
        _require(type(duration) in (int,float) and math.isfinite(duration) and duration>0,'Invalid clip duration')
        key=digest({'identity_key':record['identity_key'],'encoding_key':encoded['key']})
        identifier='clip:'+key;path='audio/'+key+'.mp3'
        descriptor={'id':identifier,'path':path,'text':clip['text'],'text_hash':_sha(clip['text']),
            'sha256':encoded['file_sha256'],'source_sha256':record['file_sha256'],
            'mime_type':'audio/mpeg','duration_seconds':duration,'distribution_encoding':copy.deepcopy(spec['profile']),
            'original_record':{'identity_key':record['identity_key'],'record_key':record['record_key'],'encoding_key':encoded['key']}}
        _require(identifier not in physical or physical[identifier]==descriptor,'Conflicting physical clip identity')
        physical[identifier]=descriptor;bindings[request_id]=identifier;durations[identifier]=duration
        files[path]={'path':path,'local_path':encoded['path'],'sha256':encoded['file_sha256'],'bytes':encoded['bytes']}
    playlists=[]
    _require(not set(physical).intersection(e['id'] for e in planned['entries']),'Physical and logical audio IDs overlap')
    for entry in planned['entries']:
        parts=[{'audio_id':bindings[p['request_id']],'separator_after':p['separator_after']} for p in entry['parts']]
        rebuilt=''.join(physical[p['audio_id']]['text']+p['separator_after'] for p in parts)
        _require(rebuilt==entry['text'],'Playlist text differs from clips/separators')
        playlists.append({'id':entry['id'],'text':entry['text'],'text_hash':entry['text_hash'],
            'parts':parts,'duration_seconds':sum(durations[p['audio_id']] for p in parts)})
    body={'format':'sigabem.speech-composition/1','plan_key':planned['key'],'audio':list(physical.values()),
        'audio_playlists':{'contract_version':PLAYLISTS,'schema_version':1,'entries':playlists},
        'files':list(files.values()),'required_features':[PLAYLISTS,'mp3-audio-v1'],
        'min_app_version':'0.17.1','reviewed':False,'approval_granted':False,'package_generated':False}
    return {'key':digest(body),**body}


def produce(catalog,audio,jobs,encoding_cache):
    """Produce exact playlists in memory; job/cache evidence remains on disk."""
    _require(isinstance(audio,dict),'Explicit audio configuration required')
    planned=plan(catalog,audio.get('concatenate_sentences'))
    receipts=[];reports=[];encodings={}
    for start in range(0,len(planned['clips']),1000):
        report=jobs.run(planned['clips'][start:start+1000],audio)
        _require(report['status']=='completed','Speech job failed: '+report['id']+'; inspect its recorded failure/pending requests')
        reports.append(report['id']);receipts.extend(report['receipts'])
    for receipt in receipts:
        # get the original identity from the immutable library record via its path.
        path=jobs.library._record_path(receipt['identity_key'],receipt['record_key'])
        import json
        record=json.loads(path.read_text(encoding='utf-8'))
        original=jobs.library.get(record['identity'],receipt['record_key'])
        _require(original['identity']['key']==receipt['identity_key'],'Job identity differs from original record')
        encodings[receipt['request_id']]=encoding_cache.encode(jobs.library,original['identity'],receipt['record_key'],audio.get('audio_profile'))
    composition=assemble(planned,receipts,encodings)
    return {'plan':planned,'job_ids':reports,'composition':composition,'configuration_audio_sha256':digest(audio)}
