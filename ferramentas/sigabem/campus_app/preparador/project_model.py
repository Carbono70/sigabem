"""Canonical project container; root aliases are an in-memory visual editor adapter."""
import copy

CONTRACT='sigabem-preparation-project/2'
WORKFLOW='visual-preparation-v1'
SHARED={'id','revision','name','location','description','created_at','source','map_media_selection','preparation'}
VIEWS={'diagnostics','role_diagnostics','locality_selection','workflow_status'}

def structured(p):return isinstance(p,dict) and p.get('preparation',{}).get('contract_version')==CONTRACT
def create(p,*,origin=None):
    if structured(p):return materialize(p)
    data={k:copy.deepcopy(v) for k,v in p.items() if k not in SHARED|VIEWS}
    p=copy.deepcopy(p)
    p['preparation']={'contract_version':CONTRACT,'schema_version':2,'active_module':'visual','origin':origin,
      'modules':{'visual':{'status':'enabled','kind':'support','workflow_version':WORKFLOW,'data':data},
                 'mobility':{'status':'reserved','kind':'support','data':{}},
                 'circulation':{'status':'reserved','kind':'support','data':{}},
                 'photos':{'status':'reserved','kind':'resource','data':{}}}}
    p['visual_workflow']={'contract_version':WORKFLOW,'approvals':{},'history':[],'connections':None,'area_content':[]}
    return p
def materialize(p):
    if not structured(p):return p
    validate(p)
    for key,value in p['preparation']['modules']['visual']['data'].items():
        if key not in SHARED|VIEWS:p[key]=value
    return p
def validate(p):
    value=p['preparation']
    if value.get('schema_version')!=2 or value.get('active_module')!='visual':raise ValueError('Estrutura de projeto incompatível.')
    modules=value.get('modules',{})
    if set(modules)!={'visual','mobility','circulation','photos'} or modules['visual'].get('status')!='enabled':raise ValueError('Módulos do projeto inválidos.')
    if modules['visual'].get('workflow_version')!=WORKFLOW:raise ValueError('Versão do fluxo visual incompatível.')
    if any(modules[k].get('status')!='reserved' for k in ('mobility','circulation','photos')):raise ValueError('Este fluxo habilita apenas apoio visual; os demais módulos estão reservados.')
    if any(not isinstance(m.get('data'),dict) for m in modules.values()):raise ValueError('Dados de módulo inválidos.')
def persistable(p):
    if not structured(p):return p
    validate(p);result={k:copy.deepcopy(v) for k,v in p.items() if k in SHARED};prep=result['preparation']
    data=copy.deepcopy(prep['modules']['visual']['data'])
    data.update({k:copy.deepcopy(v) for k,v in p.items() if k not in SHARED|VIEWS})
    prep['modules']['visual']['data']=data
    return result
