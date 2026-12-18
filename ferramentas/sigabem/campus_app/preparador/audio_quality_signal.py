"""Independent acoustic triage. Similarity is evidence for review, not a verdict."""
VERSION='speech-coverage-and-recurrence-v4'

def analyze(samples,sample_rate=16000):
    import numpy as np
    x=np.asarray(samples,dtype=np.float32);hop=sample_rate//100;size=sample_rate//50
    energy=np.array([np.sqrt(np.mean(x[i:i+size]**2)) for i in range(0,max(1,len(x)-size+1),hop)])
    threshold=max(.002,float(energy.max(initial=0))*.055)
    active=np.flatnonzero(energy>threshold);phrases=[]
    if len(active):
        a=previous=int(active[0])
        for index in active[1:]:
            index=int(index)
            if (index-previous)*hop/sample_rate>.30:
                if (previous-a+2)*hop/sample_rate>=.30:phrases.append((a,previous+2))
                a=index
            previous=index
        if (previous-a+2)*hop/sample_rate>=.30:phrases.append((a,previous+2))
    # Log spectrum over time: tolerant of MP3/resampling and tiny timing offsets.
    def signature(a,b):
        y=x[max(0,a*hop):min(len(x),b*hop)];window=np.hanning(400)
        frames=np.array([y[i:i+400]*window for i in range(0,len(y)-399,160)])
        if not len(frames):return None
        spectrum=np.abs(np.fft.rfft(frames,n=512))**2
        frequencies=np.fft.rfftfreq(512,1/sample_rate);bounds=np.geomspace(90,7000,25)
        bands=[]
        for lo,hi in zip(bounds,bounds[1:]):
            bins=np.flatnonzero((frequencies>=lo)&(frequencies<hi))
            if not len(bins):bins=np.array([np.argmin(np.abs(frequencies-(lo+hi)/2))])
            bands.append(np.mean(spectrum[:,bins],axis=1))
        bands=np.stack(bands,axis=1)
        features=np.log1p(bands/max(float(bands.max()),1e-12)*1000)
        features=np.stack([np.interp(np.linspace(0,1,64),np.linspace(0,1,len(features)),features[:,k]) for k in range(features.shape[1])],axis=1)
        features-=features.mean();norm=float(np.linalg.norm(features))
        return features.ravel()/norm if norm>0 else None
    signatures=[signature(a,b) for a,b in phrases];pairs=[]
    for j,(a,b) in enumerate(phrases[:80]):
        if (b-a)*hop/sample_rate<.5 or signatures[j] is None:continue
        for i,(c,d) in enumerate(phrases[:j]):
            if signatures[i] is None or not .90<=(b-a)/(d-c)<=1.10:continue
            similarity=float(np.dot(signatures[i],signatures[j]))
            if similarity>=.975:
                pairs.append({'first_start':c*hop/sample_rate,'first_end':d*hop/sample_rate,
                              'repeat_start':a*hop/sample_rate,'repeat_end':b*hop/sample_rate,'similarity':round(similarity,5)})
    pairs=sorted(pairs,key=lambda p:-p['similarity'])[:3]
    return {'version':VERSION,'energy_threshold':threshold,'speech_intervals':[{'start':a*hop/sample_rate,'end':min(len(x)/sample_rate,b*hop/sample_rate)} for a,b in phrases],
            'possible_repetitions':pairs,'method':'20ms_energy_and_24_band_log_spectrum; similarity_is_not_identity'}

def uncovered(signal,words):
    covered=sorted((max(0,w['start']-.18),w['end']+.25) for w in words)
    result=[]
    for interval in signal['speech_intervals']:
        pieces=[(interval['start'],interval['end'])]
        for a,b in covered:
            pieces=[part for c,d in pieces for part in ((c,min(d,a)),(max(c,b),d)) if part[1]>part[0]]
        result.extend({'start':a,'end':b} for a,b in pieces if b-a>=.35)
    return result

def occurrences(haystack,needle):
    if not needle:return 0
    return sum(haystack[i:i+len(needle)]==needle for i in range(len(haystack)-len(needle)+1))

def assess(expected,record,window_transcriber,tokenizer):
    """Expected text is used AFTER independent recognition of suspect windows."""
    signal=record['acoustics'];missing=uncovered(signal,record['words']);verified=[];alerts=[];windows={}
    def recognize(a,b):
        key=(round(max(0,a-.12),3),round(min(record['duration_seconds'],b+.12),3))
        if key not in windows:windows[key]=window_transcriber(*key)
        return windows[key]
    for pair in signal['possible_repetitions']:
        first=recognize(pair['first_start'],pair['first_end']);second=recognize(pair['repeat_start'],pair['repeat_end'])
        a,b=tokenizer(first['transcript']),tokenizer(second['transcript'])
        same=len(a)>=2 and a==b
        entry={**pair,'first_transcript':first['transcript'],'repeat_transcript':second['transcript'],'independently_matched':same}
        if same:
            expected_count=occurrences(tokenizer(expected),a)
            # Count distinct acoustic instances, without deduplicating valid text.
            spans={(p['first_start'],p['first_end']) for p in signal['possible_repetitions']
                   if p['first_start']==pair['first_start']}|{(p['repeat_start'],p['repeat_end']) for p in signal['possible_repetitions'] if p['first_start']==pair['first_start']}
            count=len(spans);entry.update(expected_occurrences=expected_count,observed_occurrences=count,
                                          expected_repetition=expected_count>=count,extra_repetition_suspected=count>expected_count)
            if count>expected_count:alerts.append({'code':'unexpected_repetition','message':'Possível repetição além do roteiro: confira as duas ocorrências.','start':pair['repeat_start'],'end':pair['repeat_end']})
        verified.append(entry)
    for gap in missing[:2]:
        recognized=recognize(gap['start'],gap['end'])
        intended=any(r.get('expected_repetition') and gap['start']>=r['repeat_start']-.1 and gap['end']<=r['repeat_end']+.1 for r in verified)
        alerts.append({'code':'expected_repetition_not_transcribed' if intended else 'speech_not_transcribed',
                       'message':'A repetição está prevista no roteiro, mas não apareceu na transcrição integral. Confira a gravação.' if intended else 'Possível fala fora das palavras reconhecidas na transcrição integral.',
                       'start':gap['start'],'end':gap['end'],'window_transcript':recognized['transcript']})
    return {'version':VERSION,'alerts':alerts,'repetitions':verified,'uncovered_speech':missing,
            'window_checks':len(windows),'window_cache_hits':sum(v.get('cache_hit',False) for v in windows.values()),
            'windows':[{'start':a,'end':b,'transcript':v['transcript'],'cache_hit':v.get('cache_hit',False)} for (a,b),v in windows.items()]}
