"""Independent videos, not independent material ground truth. No auto approval."""
import json,socket,time
from pathlib import Path
from tatil.surrounding_floor import FloorStore
from tatil.pavement_classifier import PavementClassifier

ROOT=Path(__file__).resolve().parents[2]
def main():
    def deny(*args,**kwargs):raise RuntimeError('Network forbidden during evaluation')
    socket.socket.connect=deny;socket.create_connection=deny
    store=FloorStore(ROOT/'data/video-tatil/surrounding-floor');model=PavementClassifier();results=[]
    reports=json.loads((ROOT/'output/pdf/vistorias-20261109-r2/dados/interpretacao.json').read_text(encoding='utf-8'))
    for report in reports:
        media=next(m for m in report['original_media'] if m['kind']=='video');source=store.prepare(ROOT/'data/video-tatil/missions/media'/media['sha256'])
        result=model.analyze(store,source['id'],samples=4)
        assert source['id'] not in result['reference_source_videos']
        row=dict(segment=report['segment'],video=source['id'],prediction_id=result['id'],suggested_material=result['suggested_material'],counts=result['counts'],uncertain_crops=result['uncertain_crops'],processing_seconds=result['processing_seconds'],reference_video=False)
        results.append(row);print(json.dumps(row,ensure_ascii=False),flush=True)
    out=ROOT/'output/pavimento-automatico-20261109';out.mkdir(exist_ok=True)
    (out/'videos-independentes.json').write_text(json.dumps(dict(network_blocked=True,results=results,accuracy_measured=False,limitation='Vídeos distintos das referências; sem rótulos de material independentes confirmados pelo operador. Não é medição de acurácia.'),ensure_ascii=False,indent=2),encoding='utf-8')

if __name__=='__main__':main()
