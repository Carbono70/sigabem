"""Valida exports reais do fluxo QA em acervo isolado, nunca no banco de uso."""
import io
import json
import tempfile
import zipfile
from pathlib import Path
from core import Archive, validate, sha

def main():
    root=Path(__file__).resolve().parent
    workspace=root/'workspace'; workspace.mkdir(exist_ok=True)
    qa=Path(tempfile.mkdtemp(prefix='qa-compact-',dir=workspace))
    archive=Archive(qa/'qa.sqlite3')
    production=root/'workspace/revisor.sqlite3'
    before=sha(production.read_bytes()) if production.exists() else None
    results=[]
    try:
        for name in ('review-compact-send.zip','review-compact-export.zip'):
            path=root.parent/'tmp'/name; raw=path.read_bytes()
            envelope,files,schemes=validate(raw)
            assert envelope['author']=={'display_name':'Pessoa Teste','verification':'declared/unverified','role':'sender'}
            checks=[]
            for annotation in envelope['annotations']:
                assert annotation['category']=='poi_condition'
                loc=annotation['location']
                assert loc['method']=='cell' and loc['cell']=='C4' and loc['position_normalized'] is None
                assert loc['uncertainty']['kind']=='cell_area'
                scheme=next(s['data'] for s in schemes if s['sha256']==loc['scheme_sha256'])
                assert scheme['building_context_version']==1
                assert any(len(p)>1 for b in scheme['buildings'] for p in b['normalized_polygons'])
                assert annotation['photo_refs']
                for photo in annotation['photo_refs']:
                    assert photo['mime']=='image/png' and files[photo['path']].startswith(b'\x89PNG\r\n\x1a\n')
                checks.append({'annotation_id':annotation['annotation_id'],'category':'poi_condition','cell':'C4','area_bounds':loc['uncertainty']['normalized_bounds'],'photo_count':len(annotation['photo_refs']),'building_hole':True})
            imported=archive.import_zip(raw,name)
            repeated=archive.import_zip(raw,name)
            assert repeated['new']==0 and repeated['duplicates']==len(envelope['annotations'])
            results.append({'file':name,'bytes':len(raw),'sha256':sha(raw),'review_id':envelope['review_id'],'checks':checks,'import':imported,'repeat':repeated})
        items=[archive.detail(i['key']) for i in archive.list()]
        for item in items:
            assert all(p['author']['display_name']=='Pessoa Teste' for p in item['provenance'])
            for photo in item['annotation']['photo_refs']:
                assert sha(archive.media(item['key'],photo['path']))==photo['sha256']
        exported=archive.export([i['key'] for i in items]); (qa/'encaminhamento-qa.zip').write_bytes(exported)
        with zipfile.ZipFile(io.BytesIO(exported)) as z:
            assert 'Pessoa Teste' in z.read('relatorio.txt').decode()
            for result in results:
                assert sha(z.read('originais/'+result['sha256']+'.zip'))==result['sha256']
        assert before==(sha(production.read_bytes()) if production.exists() else None)
        report={'passed':True,'qa_directory':str(qa),'production_database_unchanged':True,'files':results,'stored_annotations':len(items),'provenance_count':sum(len(i['provenance']) for i in items),'media_verified':True,'handoff_originals_verified':True}
    except Exception as e:
        report={'passed':False,'qa_directory':str(qa),'files':results,'error':str(e),'error_type':type(e).__name__}
        (qa/'result.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
        raise
    (qa/'result.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(report,ensure_ascii=True,indent=2))

if __name__=='__main__':main()
