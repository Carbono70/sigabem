"""Run frozen classifier on existing videos. Never confirms predictions for user."""
import json,socket,time
from pathlib import Path
from tatil.surrounding_floor import FloorStore
from tatil.pavement_classifier import PavementClassifier

ROOT=Path(__file__).resolve().parents[2]
def main():
    store=FloorStore(ROOT/'data/video-tatil/surrounding-floor');classifier=PavementClassifier()
    # Fail closed if any dependency attempts a network connection during loading
    # or inference. Model acquisition is a separate explicit installation step.
    def deny(*args,**kwargs):raise RuntimeError('Network forbidden during offline evaluation')
    socket.socket.connect=deny;socket.create_connection=deny
    records=[]
    for key in ('9d65c5e70407a993b1e0c56e62e27506a0655bbb17aca41050c0289c18e54cd5','c3e0d19091b1f77c46a4482afbe42b5ed13f3a0a7dd8dc703b154c5780540734'):
        t=time.monotonic();result=classifier.analyze(store,key,progress=lambda stage,p:print(f'{key[:6]} {stage}: {p:.0%}',flush=True))
        records.append(dict(video=key,prediction_id=result['id'],suggested_material=result['suggested_material'],counts=result['counts'],uncertain_crops=result['uncertain_crops'],wall_seconds=round(time.monotonic()-t,2),crops=result['crops']))
    out=ROOT/'output/pavimento-automatico-20261109';out.mkdir(parents=True,exist_ok=True)
    (out/'avaliacao.json').write_text(json.dumps(dict(network_blocked=True,user_confirmations_created=0,results=records),ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps([{k:v for k,v in r.items() if k!='crops'} for r in records],ensure_ascii=False),flush=True)

if __name__=='__main__':main()
