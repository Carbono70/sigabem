"""Monotonic boundary association anchored by human timestamps.
Map lengths guide identity/plausibility, never become video measurements.
"""
import math

def associate_boundaries(legs,blocks,alerts,review,start,end):
    n=len(legs)
    if n<2:return []
    saved=review.get('boundaries',{})
    anchors=[(-1,start)]+sorted((int(k),v['seconds']) for k,v in saved.items())+[(n-1,end)]
    result={int(k):dict(seconds=v['seconds'],source=v.get('source','human_video_review'),confidence='human_reviewed',reference=v.get('reference','junction_center')) for k,v in saved.items()}
    def mass(a,b):
        total=0.
        for block in blocks:
            x,y=block['start_seconds'],block['end_seconds'];count=block['counts'].get('direcional',0)
            if y>x:total+=count*max(0,min(b,y)-max(a,x))/(y-x)
            elif a<=x<b:total+=count
        return total
    for (left,a),(right,b) in zip(anchors,anchors[1:]):
        count=right-left-1
        if count<=0:continue
        weights=[max(.1,float(legs[i].get('map_length_m') or 1)) for i in range(left+1,right+1)];total=sum(weights)
        expected=[sum(weights[:k+1])/total for k in range(count)]
        observed=mass(a,b)
        progress=lambda t:mass(a,t)/observed if observed>1 else (t-a)/(b-a)
        def inverse(target):
            lo,hi=a,b
            for _ in range(35):
                mid=(lo+hi)/2
                if progress(mid)<target:lo=mid
                else:hi=mid
            return (lo+hi)/2
        # A visual event next to a confirmed center is that junction's evidence,
        # not another boundary. Never reuse a candidate in two positions.
        margin=min(1.5,(b-a)*min(weights[0],weights[-1])/total*.25)
        pool={round(inverse(p),6):'map_guided_interpolation' for p in expected}
        for alert in alerts:
            t=alert['seconds']
            if a+margin<t<b-margin:pool[float(t)]='learned_junction' if alert.get('source')=='learned_junction' else 'visual_alert_map_alignment'
        grid=sorted((t,source,progress(t)) for t,source in pool.items() if a<t<b)
        previous={-1:(0.,[])}
        for k in range(count):
            current={};share=weights[k]/total
            for j,(t,source,p) in enumerate(grid):
                choices=[]
                for prev,(cost,path) in previous.items():
                    pt=grid[prev][0] if prev>=0 else a;pp=grid[prev][2] if prev>=0 else 0
                    if j<=prev or t-pt<min(.2,(b-a)/(count+2)*.1):continue
                    ratio=(p-pp+.005)/(share+.005)
                    local=.8*math.log(ratio)**2+4*(p-expected[k])**2+(3.0 if source=='map_guided_interpolation' else 0)
                    choices.append((cost+local,path+[j]))
                if choices:current[j]=min(choices,key=lambda x:x[0])
            previous=current
        options=[]
        for j,(cost,path) in previous.items():
            ratio=(1-grid[j][2]+.005)/(weights[-1]/total+.005)
            options.append((cost+.8*math.log(ratio)**2,path))
        if not options:
            chosen=[(a+(b-a)*p,'map_guided_interpolation',p) for p in expected]
        else:chosen=[grid[j] for j in min(options,key=lambda x:x[0])[1]]
        for k,(t,source,p) in enumerate(chosen):result[left+k+1]=dict(seconds=round(t,4),source=source,confidence='low',reference='candidate_junction_center',progress_basis='directional_counts' if observed>1 else 'time',anchored_interval=[a,b])
    return [result[i] for i in range(n-1)]

def consistency_warnings(rows):
    warnings=[]
    ratios=[r['directional_nominal_m']/r['map_length_m'] for r in rows if r.get('directional_nominal_m') and r.get('map_length_m',0)>1]
    baseline=sorted(ratios)[len(ratios)//2] if ratios else 1
    for i,r in enumerate(rows):
        seconds=r['interval_seconds'][1]-r['interval_seconds'][0];m=r.get('map_length_m') or 0;v=r.get('estimated_length_m')
        proxy=v if v is not None else r.get('directional_nominal_m')
        reasons=[]
        if m>=8 and seconds<2:reasons.append(f'{m:.1f} m no mapa associados a apenas {seconds:.2f} s de vídeo.')
        if proxy is not None and m>=2 and abs(proxy-m)>5 and ((v is not None and proxy/m<.4) or proxy/m>2.5):reasons.append(f'Discrepância grande: mapa {m:.1f} m; vídeo {proxy:.1f} m'+(' (somente direcionais).' if v is None else '.'))
        if proxy is not None and m>0 and baseline>0 and (proxy/m/baseline>3 or (v is not None and proxy/m/baseline<.2 and m>8)):reasons.append('Proporção muito diferente dos demais trechos; conferir associação das junções.')
        if reasons:warnings.append(dict(index=i,number=r['number'],seconds=r['interval_seconds'][0],reasons=reasons,action='review_boundary_assignment',does_not_override_human=True))
    return warnings
