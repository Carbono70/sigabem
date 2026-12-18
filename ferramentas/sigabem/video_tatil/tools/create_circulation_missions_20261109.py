"""Explicitly requested retrospective filming missions; idempotent by reference."""
import json,urllib.request
from pathlib import Path

def call(path,body=None,token=None):
    r=urllib.request.Request('http://127.0.0.1:8766'+path,data=json.dumps(body).encode() if body is not None else None,headers={'Content-Type':'application/json',**({'X-Local-Token':token,'Origin':'http://127.0.0.1:8766'} if token else {})})
    with urllib.request.urlopen(r,timeout=30) as response:return json.load(response)

def main():
    token=call('/api/status')['token'];bases=call('/api/missions')['bases']
    if not bases:raise SystemExit('Importe uma base primeiro.')
    base=bases[0];missions=[]
    for block in ('P','M','A','B','C','D','E','F','G','H'):
        missions.append(call('/api/filming/mission',dict(title='Circulação do Bloco '+block,route_kind='trajectory' if block in ('A','M','F') else 'circuit',base_id=base['id'],external_reference='gragoata-filmagem-20261109-bloco-'+block),token))
    out=Path(__file__).resolve().parents[2]/'output/missoes-filmagem-20261109';out.mkdir(parents=True,exist_ok=True)
    (out/'missoes.json').write_text(json.dumps(missions,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(dict(count=len(missions),base_revision=base['map_revision'],file=str(out/'missoes.json')),ensure_ascii=False))

if __name__=='__main__':main()
