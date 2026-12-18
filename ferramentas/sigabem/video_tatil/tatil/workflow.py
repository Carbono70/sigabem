"""Read-through evidence library and immutable local geometry proposals."""
import json
import re
from pathlib import Path
from datetime import datetime, timezone
from .network_adjustment import Network, fingerprint


class Workflow:
    def __init__(self,state,project):
        self.state=state;self.project=Path(project);self.root=state.root/'network-proposals';self.root.mkdir(exist_ok=True)

    def proposals(self):
        return [json.loads(p.read_text(encoding='utf-8')) for p in sorted(self.root.glob('*.json'),reverse=True)]

    def propose(self,request):
        base=self.state.missions.detail('base',request.get('base_id'))
        result=Network(base).propose(request)
        key=fingerprint(result);result['id']=key;result['created_at']=datetime.now(timezone.utc).isoformat()
        path=self.root/(key+'.json')
        if path.exists():return json.loads(path.read_text(encoding='utf-8'))
        with path.open('x',encoding='utf-8') as out:json.dump(result,out,ensure_ascii=False,indent=2,allow_nan=False)
        return result

    def library(self):
        summary=self.state.missions.summary();reports=[];runs=[];floors=[]
        for directory in sorted((self.project/'output/pdf').glob('vistorias-*'),reverse=True):
            data=directory/'dados/interpretacao.json'
            if not data.exists():continue
            for r in json.loads(data.read_text(encoding='utf-8')):
                reports.append(dict(segment=r['segment'],execution_id=r['execution_id'],version=directory.name,tile_cm=r['tile_cm'],tile_source=r['tile_source'],counts=r['interpretation']['count'],alerts=r['interpretation']['alert'],length=r['interpretation']['length'],condition=r['interpretation']['condition'],approved=r.get('coordinator_approval',False),pdf=f'/library-file/{directory.name}/segmento-{r["segment"]}-relatorio.pdf',data=f'/library-file/{directory.name}/dados/interpretacao.json'))
        for path in sorted(self.state.runs.glob('*/result.json'),reverse=True):
            try:
                r,_=self.state.load(path.parent.name);runs.append(dict(run_id=r['run_id'],segment=r['settings'].get('mission_title') or r['settings']['segment'],video_sha256=r['video']['sha256'],algorithm=r.get('algorithm'),counts=r['counts']))
            except (KeyError,ValueError):continue
        for path in self.state.floor.root.glob('*/source.json'):
            automatic=sorted((path.parent/'suggestions').glob('*.json'),key=lambda p:p.stat().st_mtime,reverse=True)
            suggestion=json.loads(automatic[0].read_text(encoding='utf-8')) if automatic else None
            floors.append(dict(id=path.parent.name,source=json.loads(path.read_text(encoding='utf-8')),automatic_material=suggestion['suggested_material'] if suggestion else None))
        records=[dict(id=p.stem,record=json.loads(p.read_text(encoding='utf-8'))) for p in sorted((self.state.root/'segment-records').glob('*.json'))]
        return dict(reports=reports,runs=runs,floors=floors,records=records,filming=self.state.filming.summary(),executions=[{k:e.get(k) for k in ('id','segment_number','decision','revision','integration','superseded_by')} for e in summary['executions']],proposals=self.proposals())

    def report_file(self,relative):
        # Only generated reports, never arbitrary local paths or originals.
        if not re.fullmatch(r'vistorias-[A-Za-z0-9-]+/(?:segmento-[0-9]+-relatorio\.pdf|dados/interpretacao\.json)',relative):raise ValueError('Relatório inválido.')
        root=(self.project/'output/pdf').resolve();path=(root/relative).resolve()
        if not path.is_relative_to(root):raise ValueError('Caminho inválido.')
        return path
