import { afterEach, describe, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen, within } from '@testing-library/react';
import { syntheticManifest } from './navigation-fixture';
import { localityErrors, accessChoices, localityChoices } from '../lib/package/localities';
import { validateManifest } from '../lib/package/schema';
import { validPair } from '../lib/prototype';
import { startability, interfaceTestability, resume, startSession } from '../lib/navigation';
import { LocalityPoints } from '../components/locality-points';
import { LocalityJourney } from '../components/locality-journey';
import { migrateSession } from '../lib/prototype';
import { createMemoryStore, importPackage } from '../lib/package/importer';
import { strToU8 } from 'fflate';

const { navigate } = vi.hoisted(() => ({navigate:vi.fn()}));
vi.mock('@tanstack/react-router', async original => ({...await original<typeof import('@tanstack/react-router')>(),useNavigate:()=>navigate}));
afterEach(() => {cleanup();navigate.mockReset();});

function fixture() {
  const m = syntheticManifest();
  m.instructions.forEach(i => delete i.audio_id);
  m.compatibility = {app_id:'sigabem',min_app_version:'0.12.0',required_features:['locality-navigation-v1']};
  m.pois.push({id:'D',name:'Porta alternativa sintética'});
  m.locality_navigation = {
    schema_version:1,
    localities:[
      {id:'start',name:'Origem sintética',type:'area',operational_status:'active',destination_selection:'included'},
      {id:'building',name:'Edificação sintética',type:'building',operational_status:'unknown',destination_selection:'included'},
      {id:'unit',name:'Setor sintético',type:'unit_establishment',building_id:'building',operational_status:'active',destination_selection:'included'},
      {id:'excluded',name:'Localidade excluída',type:'area',operational_status:'inactive',destination_selection:'excluded'},
    ],
    accesses:[
      {poi_id:'A',availability:'available',navigation_enabled:true,conditions:[]},
      {poi_id:'B',availability:'unknown',navigation_enabled:true,conditions:['Condição sintética conhecida']},
      {poi_id:'D',availability:'available',navigation_enabled:false,conditions:[]},
    ],
    services:[
      {locality_id:'start',poi_id:'A',priority:'primary',mode:'direct'},
      {locality_id:'building',poi_id:'D',priority:'secondary',mode:'direct'},
      {locality_id:'building',poi_id:'B',priority:'primary',mode:'direct'},
      {locality_id:'unit',poi_id:'B',priority:'primary',mode:'building_access',via_building_id:'building'},
    ],
  };
  return m;
}

describe('explicit locality/access contract', () => {
  it('imports an additive v1 contract and preserves POI identities and legacy maps', () => {
    const m=fixture(); expect(validateManifest(m).ok).toBe(true);
    expect(validPair(m,'A','B')).toBe(true);
    delete m.locality_navigation; delete m.compatibility;
    expect(validateManifest(m).ok).toBe(true); expect(validPair(m,'A','B')).toBe(true);
  });
  it('requires a feature and minimum version that old consumers reject', () => {
    const m=fixture(); m.compatibility!.min_app_version='0.11.0'; expect(validateManifest(m).ok).toBe(false);
    delete m.compatibility; expect(validateManifest(m).ok).toBe(false);
  });
  it('does not infer locality or building service from names/positions', () => {
    const m=fixture(); expect(accessChoices(m,'unit',true).map(a=>a.poi_id)).toEqual(['B']);
    expect(localityChoices(m,true).some(l=>l.id==='excluded')).toBe(false);
    expect(validPair(m,'A','D')).toBe(false);
    expect(accessChoices(m,'building',true).map(a=>a.priority)).toEqual(['primary','secondary']);
  });
  it.each(['unavailable','disabled','inactive','excluded'] as const)('blocks %s on direct URL/start/rehearsal/resume', state => {
    const m=fixture(), r=m.routes[0]!, session=startSession(m,r.id);
    if(state==='unavailable') m.locality_navigation!.accesses[1]!.availability='unavailable';
    if(state==='disabled') m.locality_navigation!.accesses[1]!.navigation_enabled=false;
    if(state==='inactive') for(const l of m.locality_navigation!.localities) l.operational_status='inactive';
    if(state==='excluded') for(const l of m.locality_navigation!.localities) l.destination_selection='excluded';
    expect(validPair(m,'A','B')).toBe(false); expect(startability(m,r).ok).toBe(false);
    m.publication_status='interface_test';r.interface_test=true;
    expect(interfaceTestability(m,r).ok).toBe(false);expect(resume(session,m).ok).toBe(false);
  });
  it('rejects dangling/duplicate associations and incoherent building access', () => {
    const m=fixture(), n=m.locality_navigation!;
    n.services.push({...n.services[0]!});expect(localityErrors(n,m.pois).length).toBeGreaterThan(0);n.services.pop();
    n.services[3]!.via_building_id='missing';expect(validateManifest(m).ok).toBe(false);
    n.services[3]!.via_building_id='building';n.localities[1]!.parent_id='unit';expect(validateManifest(m).ok).toBe(false);
  });
  it('rejects malformed extension instead of silently reverting to doors', () => {
    const m=fixture();(m as unknown as Record<string,unknown>)['locality_navigation']={schema_version:2};
    expect(validateManifest(m).ok).toBe(false);expect(startability(m,m.routes[0]!).ok).toBe(false);
  });
  it('keeps the selected internal sector pinned through save/reload and rejects wrong service', () => {
    const m=fixture();
    const s=startSession(m,'grouped',null,'guidance','trecho',{originLocality:'start',destinationLocality:'unit'});
    const restored=migrateSession(JSON.stringify(s))!;
    expect(restored.destinationLocality).toBe('unit');expect(resume(restored,m).ok).toBe(true);
    expect(()=>startSession(m,'grouped',s,'guidance','trecho',{originLocality:'start',destinationLocality:'building'})).toThrow(/Encerre/);
    expect(()=>startSession(m,'grouped',null,'guidance','trecho',{destinationLocality:'start'})).toThrow(/não atende/);
    m.locality_navigation!.localities[2]!.destination_selection='excluded';
    expect(resume(restored,m).ok).toBe(false); // building still serves B, but the selected unit is excluded
  });
  it('preserves installed data/session before consent when an extension import is rejected', async () => {
    const store=createMemoryStore(),good=fixture();
    await importPackage(store,'good.json',strToU8(JSON.stringify(good)),{navigationActive:false});
    const before=await store.getActive(),bad=fixture();bad.locality_navigation!.services[0]!.poi_id='missing';
    await expect(importPackage(store,'bad.json',strToU8(JSON.stringify(bad)),{navigationActive:false})).rejects.toThrow();
    expect(await store.getActive()).toBe(before);expect(await store.getPrevious()).toBeNull();
  });
});

describe('locality setup', () => {
  it('restores only explicitly linked setup choices and presents locality plus physical arrival', () => {
    const m=fixture();
    const {unmount}=render(<LocalityPoints m={m} initial={{origin:'A',destination:'B',originLocality:'start',destinationLocality:'unit'}}/>);
    expect(screen.getByRole('button',{name:'Escolher trajeto'})).toBeEnabled();
    expect(screen.getByText(/não confirma orientação interna/)).toBeInTheDocument();
    unmount();
    render(<LocalityJourney m={m} origin="A" destination="B" places={{destinationLocality:'unit'}}/>);
    expect(screen.getByText('Destino: Setor sintético. Acesso: Sintético B.')).toBeInTheDocument();
    expect(screen.getByText(/Não confirma orientação interna/)).toBeInTheDocument();
  });
  it('requires separate explicit choices, shows conditions and clears access when place changes', () => {
    render(<LocalityPoints m={fixture()}/>);
    const origin=within(screen.getByRole('group',{name:'Origem'})),destination=within(screen.getByRole('group',{name:'Destino'}));
    fireEvent.change(origin.getByLabelText('Localidade'),{target:{value:'start'}});
    fireEvent.change(origin.getByLabelText(/Acesso de origem/),{target:{value:'A'}});
    fireEvent.change(destination.getByLabelText('Localidade'),{target:{value:'building'}});
    const access=destination.getByLabelText(/Acesso de destino/);
    expect(access).toHaveValue('');expect(screen.getByRole('button',{name:'Escolher trajeto'})).toBeDisabled();
    expect(destination.getByRole('option',{name:/Porta alternativa/})).toBeDisabled();
    fireEvent.change(access,{target:{value:'B'}});
    expect(screen.getByText('Condição sintética conhecida')).toBeInTheDocument();
    expect(screen.getByText('Disponibilidade física não informada.')).toBeInTheDocument();
    expect(navigate).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole('button',{name:'Escolher trajeto'}));
    expect(navigate).toHaveBeenCalledWith({to:'/rotas',search:{origin:'A',destination:'B',originLocality:'start',destinationLocality:'building'}});
    fireEvent.change(destination.getByLabelText('Localidade'),{target:{value:'unit'}});
    expect(destination.getByLabelText(/Acesso de destino/)).toHaveValue('');
    fireEvent.change(destination.getByLabelText(/Acesso de destino/),{target:{value:'B'}});
    expect(screen.getByText(/não confirma orientação interna/)).toBeInTheDocument();
  });
});
