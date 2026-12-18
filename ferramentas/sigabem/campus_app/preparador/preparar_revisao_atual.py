"""Create an isolated review project from a consistent read-only Editor snapshot. Never edits the map."""
import hashlib,json,sqlite3
from pathlib import Path
import core,native_localities,navigation_texts

ROOT=Path(__file__).resolve().parents[4]
def snapshot():
    with sqlite3.connect((ROOT/'dados/editor/project.sqlite3').resolve().as_uri()+'?mode=ro',uri=True) as db:
        db.execute('BEGIN');pid,name,revision=db.execute('SELECT id,name,revision FROM project').fetchone()
        records=[{'id':i,'kind':k,'layer_id':l,'rev':rev,'deleted':bool(deleted),'data':json.loads(data)} for i,k,l,rev,deleted,data in db.execute('SELECT id,kind,layer_id,rev,deleted,data FROM entities')]
    return pid,name,revision,records
def prepare(apply=False):
    pid,name,revision,records=snapshot();raw=core.encoded({'type':'FeatureCollection','features':[],'gragoata':{'project':{'id':pid,'name':name,'revision':revision},'coordinate_system':'EPSG:4326','records':records}})
    p=core.new_project('Gragoatá — revisão de localidades e textos — r'+str(revision));p['id']=hashlib.sha256(('review-project:'+core.digest(raw)).encode()).hexdigest()[:16]
    p['source']=core.import_source(raw,'editor-r'+str(revision)+'-snapshot-local.geojson');proposal=native_localities.proposal(p)
    p['locality_configuration']=proposal['configuration'];p['native_locality_import_issues']=proposal['issues'];p['selected_poi_ids']=list(dict.fromkeys(a['poi_id'] for a in p['locality_configuration']['accesses']))
    if len(proposal['map_metadata'])==1:
        d=proposal['map_metadata'][0]['data']
        if d.get('description'):p['description']=d['description']
        if d.get('locality'):p['location']=d['locality']
    root=ROOT/'dados/empacotador';file=root/'navigation-texts-library.json';library=json.loads(file.read_text(encoding='utf-8')) if file.exists() else navigation_texts.empty()
    map_entries=p['source']['snapshot']['navigation_texts']['entries'];ids={e['id'] for e in map_entries};navigation_texts.import_entries(p,map_entries+[e for e in library['entries'] if e['id'] not in ids])
    p['review_origin']={'map_revision':revision,'source_sha256':p['source']['sha256'],'purpose':'isolated_locality_and_text_review','existing_packages_untouched':True}
    result={'project_id':p['id'],'name':p['name'],'map_revision':revision,'localities':len(p['locality_configuration']['localities']),'accesses':len(p['selected_poi_ids']),'text_drafts':len(p['navigation_texts']['entries']),'issues':proposal['issues'],'applied':False}
    if apply:
        current=snapshot()[2];core.require(current==revision,'Mapa mudou durante a preparação; não foi criado projeto desatualizado.')
        target=root/'projects'/(p['id']+'.json')
        if target.exists():
            result.update(applied=False,existing_project_preserved=True);return result
        source=root/'sources'/(p['source']['sha256']+'.source');source.parent.mkdir(exist_ok=True)
        if source.exists():core.require(core.digest(source.read_bytes())==p['source']['sha256'],'Fonte existente diverge do hash.')
        else:
            with source.open('xb') as f:f.write(raw)
        p['revision']=1;temp=target.with_suffix('.pending');temp.write_bytes(core.encoded(p));temp.rename(target)
        result['applied']=True
        core.save_json(root/('review-project-r'+str(revision)+'.report.json'),result)
    return result
if __name__=='__main__':
    import sys,collections
    r=prepare('--apply' in sys.argv);issues=r.pop('issues');r['issue_counts']=dict(collections.Counter(i['issue'] for i in issues));print(json.dumps(r,ensure_ascii=True))
