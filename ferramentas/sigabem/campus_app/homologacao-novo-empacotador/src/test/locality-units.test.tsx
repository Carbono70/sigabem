import { afterEach, describe, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen, within } from '@testing-library/react';
import { syntheticManifest } from './navigation-fixture';
import { LocalityPoints } from '../components/locality-points';
import { LocalityJourney } from '../components/locality-journey';
import { journeyEndpointLabel, journeyLocalitiesAllowed, localityErrors, readLocalitySearch, topLevelChoices, unitChoices } from '../lib/package/localities';
import { validateManifest } from '../lib/package/schema';
import { resume, startSession } from '../lib/navigation';
import { migrateSession } from '../lib/prototype';

const {navigate}=vi.hoisted(()=>({navigate:vi.fn()}));
vi.mock('@tanstack/react-router',async original=>({...await original<typeof import('@tanstack/react-router')>(),useNavigate:()=>navigate}));
afterEach(()=>{cleanup();navigate.mockReset();});

/** Synthetic map only. Names exercise the approved terminology; these are not production IDs/routes. */
function fixture() {
  const m=syntheticManifest();m.instructions.forEach(i=>delete i.audio_id);
  m.compatibility={app_id:'sigabem',min_app_version:'0.13.0',required_features:['locality-navigation-v1','locality-units-v1']};
  m.pois.push({id:'D',name:'Porta Ref2 sintética'},{id:'E',name:'Entrada principal sintética'},{id:'F',name:'Entrada secundária sintética'});
  m.routes.push({...m.routes[0]!,id:'second-unit',destination:'D'});
  m.locality_navigation={schema_version:2,localities:[
    {id:'start',name:'Origem sintética',type:'area',operational_status:'active',destination_selection:'included'},
    {id:'ru',name:'Restaurante Universitário',short_name:'RU',descriptive_name:'Restaurante Universitário do Gragoatá',alternate_names:['Bandejão'],type:'building',operational_status:'unknown',destination_selection:'included'},
    {id:'ref1',name:'Refeitório 1',short_name:'Ref1',descriptive_name:'Restaurante Universitário — Refeitório 1',description:'Descrição sintética da primeira unidade.',parent_id:'ru',type:'unit_establishment',operational_status:'active',destination_selection:'included'},
    {id:'ref2',name:'Refeitório 2',short_name:'Ref2',descriptive_name:'Restaurante Universitário — Refeitório 2',parent_id:'ru',type:'unit_establishment',operational_status:'unknown',destination_selection:'included'},
    {id:'excluded',name:'Unidade excluída sintética',parent_id:'ru',type:'unit_establishment',operational_status:'active',destination_selection:'excluded',direct_selection:true},
    {id:'iacs',name:'Edificação com duas entradas sintética',type:'building',operational_status:'active',destination_selection:'included'},
  ],accesses:[
    {poi_id:'A',availability:'available',navigation_enabled:true,conditions:[]},
    {poi_id:'B',availability:'available',navigation_enabled:true,conditions:[]},
    {poi_id:'D',availability:'unknown',navigation_enabled:true,conditions:['Condição conhecida sintética.']},
    {poi_id:'E',availability:'available',navigation_enabled:true,conditions:[]},
    {poi_id:'F',availability:'available',navigation_enabled:true,conditions:[]},
  ],services:[
    {locality_id:'start',poi_id:'A',priority:'primary',mode:'direct'},
    {locality_id:'ref1',poi_id:'B',priority:'primary',mode:'own_external_access'},
    {locality_id:'ref2',poi_id:'D',priority:'primary',mode:'own_external_access'},
    {locality_id:'excluded',poi_id:'B',priority:'unknown',mode:'direct'},
    {locality_id:'iacs',poi_id:'E',priority:'primary',mode:'direct'},
    {locality_id:'iacs',poi_id:'F',priority:'secondary',mode:'direct'},
  ],unit_groups:[{locality_id:'ru',unit_ids:['ref1','ref2','excluded'],allow_parent_access:false}]};
  return m;
}
function open(m=fixture()) {
  render(<LocalityPoints m={m} initial={{origin:'A',originLocality:'start'}}/>);
  const d=within(screen.getByRole('group',{name:'Destino'}));
  fireEvent.change(d.getByLabelText('Localidade'),{target:{value:'ru'}});
  return {m,d};
}
const selected={originLocality:'start',destinationLocality:'ref2',destinationParentLocality:'ru'};

describe('versioned unit choice contract',()=>{
  it('validates v2, gates old consumers and preserves the informational v1 parent relation',()=>{
    const m=fixture();expect(validateManifest(m).ok).toBe(true);
    m.compatibility!.min_app_version='0.12.0';expect(validateManifest(m).ok).toBe(false);
    m.compatibility!.min_app_version='0.13.0';m.compatibility!.required_features=['locality-navigation-v1'];expect(validateManifest(m).ok).toBe(false);
    m.locality_navigation!.schema_version=1;delete m.locality_navigation!.unit_groups;
    delete m.locality_navigation!.localities[4]!.direct_selection;
    expect(validateManifest(m).ok).toBe(true);expect(unitChoices(m,'ru',true)).toEqual([]);
  });
  it('uses only explicit unit groups and curated, enabled units, including for origins',()=>{
    const m=fixture();expect(unitChoices(m,'ru',true).map(l=>l.id)).toEqual(['ref1','ref2']);
    expect(topLevelChoices(m,true).map(l=>l.id)).toEqual(['start','ru','iacs']);
    expect(topLevelChoices(m,false).some(l=>l.id==='excluded')).toBe(false);
    m.locality_navigation!.localities[2]!.direct_selection=true;
    expect(topLevelChoices(m,true).some(l=>l.id==='ref1')).toBe(true);
    m.locality_navigation!.accesses[1]!.navigation_enabled=false;
    expect(unitChoices(m,'ru',true).map(l=>l.id)).toEqual(['ref2']);
    m.locality_navigation!.accesses[2]!.availability='unavailable';expect(unitChoices(m,'ru',true)).toEqual([]);
  });
  it('rejects nonexistent, duplicate, conflicting, cyclic or nested group memberships',()=>{
    for (const kind of ['missing','duplicate','self','conflict','nested'] as const) {
      const m=fixture(),n=m.locality_navigation!,g=n.unit_groups![0]!;
      if(kind==='missing')g.unit_ids.push('missing');
      if(kind==='duplicate')g.unit_ids.push('ref1');
      if(kind==='self')g.unit_ids.push('ru');
      if(kind==='conflict')n.localities[2]!.parent_id='iacs';
      if(kind==='nested')n.unit_groups!.push({locality_id:'ref1',unit_ids:[],allow_parent_access:false});
      expect(localityErrors(n,m.pois).length).toBeGreaterThan(0);
    }
  });
  it('uses selected short names for compact units and falls back safely by exact context',()=>{
    const m=fixture();
    expect(journeyEndpointLabel(m,'A',false,selected)).toBe('Origem sintética');
    expect(journeyEndpointLabel(m,'D',true,selected)).toBe('RU / Ref2');
    m.locality_navigation!.localities[3]!.short_name='   ';
    expect(journeyEndpointLabel(m,'D',true,selected)).toBe('RU / Refeitório 2');
    expect(journeyEndpointLabel(m,'D',true,{...selected,destinationParentLocality:'iacs'})).toBe('Porta Ref2 sintética');
  });
  it('pins parent, unit and its own door across reload; rejects missing/forged context and excluded units',()=>{
    const m=fixture();expect(journeyLocalitiesAllowed(m,'A','D',selected)).toBe(true);
    for(const context of [{},{...selected,destinationLocality:'ref1'},{...selected,destinationParentLocality:'iacs'},{originLocality:'start',destinationLocality:'ref2'}]) {
      expect(()=>startSession(m,'second-unit',null,'guidance','trecho',context)).toThrow();
    }
    const s=startSession(m,'second-unit',null,'guidance','trecho',selected);
    const restored=migrateSession(JSON.stringify(s))!;expect(restored.destinationParentLocality).toBe('ru');expect(resume(restored,m).ok).toBe(true);
    expect(readLocalitySearch({...selected,extra:'discard'})).toEqual(selected);
    m.locality_navigation!.localities[3]!.destination_selection='excluded';expect(resume(restored,m).ok).toBe(false);
  });
});

describe('accessible localidade → unidade → acesso flow',()=>{
  it('asks which refeitório, exposes approved names/description, then keeps the selected unit door separate',()=>{
    const {d}=open();
    const units=d.getByLabelText('Qual unidade de Restaurante Universitário?');
    expect(units).toHaveValue('');expect(d.queryByLabelText(/Acesso de destino/)).not.toBeInTheDocument();
    expect(d.queryByRole('option',{name:/Unidade excluída/})).not.toBeInTheDocument();
    fireEvent.change(units,{target:{value:'ref1'}});
    expect(d.getByText('Descrição sintética da primeira unidade.')).toBeInTheDocument();
    expect(d.getByRole('option',{name:'Restaurante Universitário — Refeitório 1 (Refeitório 1)'})).toBeInTheDocument();
    expect(d.queryByLabelText('Acesso de destino para Refeitório 1')).not.toBeInTheDocument();
    expect(d.getByRole('status')).toHaveTextContent('Acesso de destino para Refeitório 1: Sintético B');expect(navigate).not.toHaveBeenCalled();
    fireEvent.change(units,{target:{value:'ref2'}});
    expect(d.queryByLabelText('Acesso de destino para Refeitório 2')).not.toBeInTheDocument();
    expect(d.getByRole('status')).toHaveTextContent('Acesso de destino para Refeitório 2: Porta Ref2 sintética');
    expect(d.queryByText(/Disponibilidade física não informada/)).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole('button',{name:'Escolher trajeto'}));
    expect(navigate).toHaveBeenCalledWith({to:'/rotas',search:{origin:'A',destination:'D',...selected}});
  });
  it('requires conscious choice even for one unit; returns/cancels with focus and preserves the other endpoint',()=>{
    const m=fixture();m.locality_navigation!.accesses[2]!.navigation_enabled=false;
    const {d}=open(m),unit=d.getByLabelText(/Qual unidade/);
    expect(within(unit).getAllByRole('option')).toHaveLength(2);expect(unit).toHaveValue('');
    fireEvent.change(unit,{target:{value:'ref1'}});
    expect(d.getByRole('status')).toHaveTextContent('Acesso de destino para Refeitório 1: Sintético B');
    fireEvent.click(d.getByRole('button',{name:'Voltar à escolha da unidade'}));
    expect(unit).toHaveFocus();expect(unit).toHaveValue('');expect(screen.getByRole('button',{name:'Escolher trajeto'})).toBeDisabled();
    fireEvent.click(d.getByRole('button',{name:'Cancelar escolha da localidade de destino'}));
    expect(d.getByLabelText('Localidade')).toHaveFocus();expect(d.getByLabelText('Localidade')).toHaveValue('');
    expect(within(screen.getByRole('group',{name:'Origem'})).getByRole('status')).toHaveTextContent('Acesso de origem para Origem sintética: Sintético A');
    expect(navigate).not.toHaveBeenCalled();
  });
  it('hides a group with no eligible unit or enabled parent access instead of offering an empty chooser',()=>{
    const m=fixture();m.locality_navigation!.accesses[1]!.navigation_enabled=false;m.locality_navigation!.accesses[2]!.availability='unavailable';
    expect(topLevelChoices(m,true).some(l=>l.id==='ru')).toBe(false);
    render(<LocalityPoints m={m}/>);
    const d=within(screen.getByRole('group',{name:'Destino'}));
    expect(d.queryByRole('option',{name:/Restaurante Universitário/})).not.toBeInTheDocument();
    expect(screen.getByRole('button',{name:'Escolher trajeto'})).toBeDisabled();
  });
  it('offers a generic locality only by an explicit contract flag and conscious action',()=>{
    const m=fixture(),n=m.locality_navigation!;n.unit_groups![0]!.allow_parent_access=true;
    n.services.push({locality_id:'ru',poi_id:'B',priority:'primary',mode:'direct'});
    const {d}=open(m);expect(d.queryByLabelText(/Acesso de destino/)).not.toBeInTheDocument();
    fireEvent.click(d.getByRole('button',{name:'Escolher acesso de Restaurante Universitário sem selecionar unidade'}));
    expect(d.queryByLabelText('Acesso de destino para Restaurante Universitário')).not.toBeInTheDocument();
    expect(d.getByRole('status')).toHaveTextContent('Acesso de destino para Restaurante Universitário: Sintético B');
  });
  it('keeps two alternative entrances separate from units and restores the parent/unit/door on return',()=>{
    const m=fixture();const {d}=open(m);
    fireEvent.change(d.getByLabelText('Localidade'),{target:{value:'iacs'}});
    expect(d.queryByLabelText(/Qual unidade/)).not.toBeInTheDocument();expect(within(d.getByLabelText(/Acesso de destino/)).getAllByRole('option')).toHaveLength(3);
    m.locality_navigation!.accesses[4]!.navigation_enabled=false;
    cleanup();render(<LocalityPoints m={m}/>);
    const filtered=within(screen.getByRole('group',{name:'Destino'}));
    fireEvent.change(filtered.getByLabelText('Localidade'),{target:{value:'iacs'}});
    expect(filtered.queryByRole('option',{name:/Entrada secundária/})).not.toBeInTheDocument();
    expect(filtered.queryByLabelText(/Acesso de destino/)).not.toBeInTheDocument();
    expect(filtered.getByRole('status')).toHaveTextContent('Acesso de destino para Edificação com duas entradas sintética: Entrada principal sintética');
    cleanup();render(<LocalityPoints m={m} initial={{origin:'A',destination:'D',...selected}}/>);
    const restored=within(screen.getByRole('group',{name:'Destino'}));expect(restored.getByLabelText('Localidade')).toHaveValue('ru');
    expect(restored.getByLabelText(/Qual unidade/)).toHaveValue('ref2');expect(restored.getByRole('status')).toHaveTextContent('Acesso de destino para Refeitório 2: Porta Ref2 sintética');
    cleanup();render(<LocalityJourney m={m} origin="A" destination="D" places={selected}/>);
    expect(screen.getByRole('region',{name:'Localidades e acessos'})).toHaveTextContent('Destino: Restaurante Universitário do Gragoatá (Restaurante Universitário). Unidade: Restaurante Universitário — Refeitório 2 (Refeitório 2). Acesso: Porta Ref2 sintética.');
  });
});

