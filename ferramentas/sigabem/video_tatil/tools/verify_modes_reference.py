"""Read synthetic bundles and exercise the real receiver in temporary stores."""
import json,tempfile
from pathlib import Path
from mission_exchange import unpack,decode,digest
from tatil.missions import MissionStore
from tools.modes_examples import evidence,result_zip,ROOT

def main():
    proof=[]
    sources=[ROOT/'output/contrato-missoes-v3/missions-four-modes-v3.zip',ROOT/'campus_app/preparador/verification/field-missions/synthetic-modes-v3.zip']
    for source in sources:
        with tempfile.TemporaryDirectory(prefix='modes3-reference-') as temp:
            store=MissionStore(Path(temp));raw=source.read_bytes();manifest,files=unpack(raw)
            preview=store.import_bundle(raw);assert not store.summary()['missions'];store.import_bundle(raw,False)
            modes=[]
            for mission in decode(files['missions.json']):
                e,media=evidence(mission);return_zip=result_zip(mission,e,media)
                first=store.receive(return_zip,False);again=store.receive(return_zip,False)
                assert first['new']==len(mission['segments']) and again['new']==0 and again['duplicates']==first['new']
                modes.append(dict(capture=mission['capture_mode'],traversal=mission['traversal_mode'],received=first['new'],duplicates=again['duplicates']))
            assert {(r['capture'],r['traversal']) for r in modes}=={(c,t) for c in ('full','express') for t in ('single','sequence')}
            proof.append(dict(source=str(source.relative_to(ROOT)),bundle_sha256=digest(raw),mission_count=preview['mission_count'],modes=modes))
    result=dict(passed=True,synthetic_only=True,temporary_databases_only=True,scope='Actual local/PREPARADOR mission ZIPs; synthetic reference returns, not Assistente exports.',bundles=proof)
    dest=ROOT/'output/contrato-missoes-v3/local-verification.json';dest.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8');print(dest)

if __name__=='__main__':main()
