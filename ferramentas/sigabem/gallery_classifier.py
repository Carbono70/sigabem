"""Local, map-derived mention index. Feedback teaches aliases; no remote inference."""
import copy
import re
import uuid
from media_classification import expanded, mentions, norm

MODEL_ID = 'gallery/classifier/audio-v1'

def catalogue(state):
    layers = {e['id']: e['data'] for e in state['entities'] if e['kind']=='layer' and not e['deleted']}
    targets = []
    for e in state['entities']:
        if e['deleted']: continue
        d=e['data']; kind=None; name=d.get('name')
        if d.get('type')=='locality_record': kind='locality'
        elif e['kind']=='feature':
            if d.get('type')=='route':
                kind='road' if d.get('number_namespace')=='road' else 'segment'
                name=('Rua ' if kind=='road' else 'Segmento ')+str(d.get('number',e['id']))
            elif e['layer_id']=='particionamento': kind='partition'
            elif d.get('geometry',{}).get('type') in ('Polygon','MultiPolygon'):
                kind='building' if e['layer_id']=='edificacoes-contornos' else 'area'
            elif name: kind='point'
        if not kind or not name: continue
        aliases=[name, d.get('full_name'), d.get('short_name')]
        if isinstance(d.get('aliases'),list): aliases+=d['aliases']
        if kind=='segment': aliases+=['trecho '+str(d.get('number'))]
        aliases=list(dict.fromkeys(str(a).strip() for a in aliases if a and len(norm(a))>=2))
        targets.append({'id':e['id'],'name':name,'kind':kind,'aliases':aliases,'layer':layers.get(e['layer_id'],{}).get('name','Cadastro de localidades')})
    return targets

def model(state):
    entity=next((e for e in state['entities'] if e['id']==MODEL_ID and not e['deleted']),None)
    return entity,copy.deepcopy(entity['data'] if entity else {'type':'gallery_classifier','version':1,'enabled':True,'disabled_targets':[],'aliases':[],'feedback':{},'runs':0})

def timed_mentions(segment,phrase):
    words=segment.get('words',[]);spans=[]
    for wi,word in enumerate(words):
        for count in range(1,min(10,len(words)-wi)+1):
            window=words[wi:wi+count]
            if mentions(phrase,expanded(' '.join(w['word'] for w in window))):
                # Leading unrelated words must not move the timestamp backwards.
                if not mentions(phrase,expanded(' '.join(w['word'] for w in window[1:]))):spans.append((word['start'],window[-1]['end'],'word'))
                break
    return spans or [(segment.get('start'),segment.get('end'),'utterance' if segment.get('start') is not None else 'unlocated')]

def detect(item, state):
    """One reference per target per utterance, preserving all repeated mentions."""
    _, learned=model(state)
    if not learned.get('enabled',True): return []
    d=item['data']; details=d.get('transcription',{}); transcript=d.get('transcript','')
    segments=details.get('segments',[]) if details.get('transcript')==transcript else []
    if not segments and transcript: segments=[{'text':transcript,'start':None,'end':None}]
    disabled=set(learned.get('disabled_targets',[])); result=[]
    for target in catalogue(state):
        if target['id'] in disabled:continue
        aliases=[(a['phrase'],'learned') for a in learned.get('aliases',[]) if a['target_id']==target['id'] and a.get('enabled',True)]
        aliases += [(a,'map') for a in target['aliases']]
        for seg in segments:
            text=expanded(seg.get('text','')); matched=None
            for phrase,origin in aliases:
                found=mentions(phrase,text)
                # Spoken route digits may be separated by spaces or hyphens.
                if target['kind'] in ('segment','road'):
                    number=re.search(r'\d+$',target['name'])
                    if number:
                        pattern=r'\b(?:segmento|trecho|rua)\s+'+r'\s*[- ]?\s*'.join(number[0])+r'\b'
                        match=re.search(pattern,seg.get('text','').lower())
                        if match and not found:phrase=match[0];found=True
                if found:matched=(phrase,origin);break
            if not matched:continue
            phrase,origin=matched
            feedback=learned.get('feedback',{}).get(target['id']+'|'+norm(phrase),{})
            good=feedback.get('accepted',0);bad=feedback.get('rejected',0)
            score=round((3+good)/(4+good+bad),3)
            for start,end,precision in timed_mentions(seg,phrase):
                rid=str(uuid.uuid5(uuid.NAMESPACE_URL,item['id']+'|'+target['id']+'|'+str(start)+'|'+str(end)))
                result.append({'id':rid,'target_id':target['id'],'target_name':target['name'],'target_kind':target['kind'],'start_s':start,'end_s':end,'quote':seg.get('text',''),'matched_phrase':phrase,'origin':origin,'status':'suggested','confidence':score,'time_precision':precision})
    from gallery_geography import enrich
    return sorted(enrich(item,state,result),key=lambda r:(r['start_s'] is None,r['start_s'] or 0,r['target_name']))

def merge_references(existing, generated):
    # Human edits, confirmations and rejections always win on subsequent runs.
    protected={r['id']:r for r in existing if r.get('status') in ('confirmed','rejected') or r.get('origin')=='manual'}
    merged={r['id']:r for r in generated};merged.update(protected)
    return sorted(merged.values(),key=lambda r:(r.get('start_s') is None,r.get('start_s') or 0,r.get('target_name','')))

def feedback_update(state, reference, accepted, phrase=None):
    entity,data=model(state);phrase=(phrase or reference.get('matched_phrase') or '').strip()
    if phrase:
        key=reference['target_id']+'|'+norm(phrase)
        count=data.setdefault('feedback',{}).setdefault(key,{'accepted':0,'rejected':0})
        count['accepted' if accepted else 'rejected']+=1
        if accepted and len(norm(phrase))>=2 and not any(a['target_id']==reference['target_id'] and norm(a['phrase'])==norm(phrase) for a in data.setdefault('aliases',[])):
            data['aliases'].append({'id':str(uuid.uuid4()),'target_id':reference['target_id'],'phrase':phrase,'enabled':True,'source':'human_feedback'})
    change={'id':MODEL_ID,'kind':'source','layer_id':None,'expected_rev':entity['rev'] if entity else 0,'data':data}
    return change
