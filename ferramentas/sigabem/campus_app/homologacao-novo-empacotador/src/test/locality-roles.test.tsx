import {afterEach,expect,it,vi} from 'vitest';
import {cleanup,render,screen,within} from '@testing-library/react';
import {syntheticManifest} from './navigation-fixture';
import {LocalityPoints} from '../components/locality-points';
import {accessAllowed,localityChoices,topLevelChoices,unitChoices} from '../lib/package/localities';
import {validateManifest} from '../lib/package/schema';
import {validPair} from '../lib/prototype';
import {resume,startSession,startability} from '../lib/navigation';
vi.mock('@tanstack/react-router',async original=>({...await original<typeof import('@tanstack/react-router')>(),useNavigate:()=>vi.fn()}));
afterEach(cleanup);
/** Synthetic identities only; current shared-list policy supersedes the old per-role prototype. */
function fixture(){
 const m=syntheticManifest();m.instructions.forEach(i=>delete i.audio_id);
 m.pois.push({id:'D',name:'Referência sintética',active:true,destination:false});
 m.locality_navigation={schema_version:3,selection_policy:'same_list_for_origin_and_destination',localities:[
  {id:'start',name:'Origem sintética',type:'area',operational_status:'active',destination_selection:'included'},
  {id:'target',name:'Destino sintético',type:'building',operational_status:'unknown',destination_selection:'included'},
  {id:'excluded',name:'Área excluída sintética',type:'area',operational_status:'active',destination_selection:'excluded',origin_selection:'included'},
 ],accesses:[{poi_id:'A',availability:'unknown',navigation_enabled:true,conditions:[]},{poi_id:'B',availability:'available',navigation_enabled:true,conditions:[]}],services:[
  {locality_id:'start',poi_id:'A',priority:'primary',mode:'direct'},
  {locality_id:'target',poi_id:'B',priority:'primary',mode:'direct'},
 ],unit_groups:[]};
 m.compatibility={app_id:'sigabem',min_app_version:'0.14.0',required_features:['locality-navigation-v1','locality-units-v1','locality-roles-v1']};return m;
}
it('uses exactly the same curated list without origin-only exceptions or mutating unknown data',()=>{
 const m=fixture(),before=JSON.stringify(m);expect(validateManifest(m).ok).toBe(true);
 expect(topLevelChoices(m,false).map(l=>l.id)).toEqual(['start','target']);
 expect(topLevelChoices(m,false)).toEqual(topLevelChoices(m,true));
 expect(localityChoices(m,false)).toEqual(localityChoices(m,true));expect(JSON.stringify(m)).toBe(before);
 m.locality_navigation!.localities[0]!.origin_selection='excluded';expect(validPair(m,'A','B')).toBe(true);
});
it('blocks exclusions on both ends and on start/resume even if old origin metadata says included',()=>{
 const m=fixture(),ctx={originLocality:'start',destinationLocality:'target'};
 const s=startSession(m,'grouped',null,'guidance','trecho',ctx);expect(resume(s,m).ok).toBe(true);
 m.locality_navigation!.localities[0]!.destination_selection='excluded';
 expect(validPair(m,'A','B')).toBe(false);expect(startability(m,m.routes[0]!).ok).toBe(false);expect(resume(s,m).ok).toBe(false);
 expect(()=>startSession(m,'grouped',null,'guidance','trecho',ctx)).toThrow();
});
it('keeps a reference without declared service out of both roles and does not certify physical availability',()=>{
 const m=fixture();expect(accessAllowed(m,'D',false)).toBe(false);expect(accessAllowed(m,'D',true)).toBe(false);
 expect(m.locality_navigation!.accesses[0]!.availability).toBe('unknown');
 m.pois[0]!.destination=false;expect(validPair(m,'A','B')).toBe(false);
 delete m.locality_navigation;delete m.compatibility;expect(validPair(m,'A','B')).toBe(false);
 const previous={packageId:m.package_id,packageVersion:m.package_version,routeId:'grouped',consultIndex:0,confirmedIndex:-1,paused:false,arrived:false,mode:'trecho' as const,purpose:'guidance' as const};
 expect(resume(previous,m).ok).toBe(false);
});
it('rejects unsupported selection policies and invalid historic role fields without silently adopting them',()=>{
 const m=fixture();Object.assign(m.locality_navigation!,{selection_policy:'different_lists'});expect(validateManifest(m).ok).toBe(false);
 m.locality_navigation!.selection_policy='same_list_for_origin_and_destination';
 Object.assign(m.locality_navigation!.localities[0]!,{origin_selection:true});expect(validateManifest(m).ok).toBe(false);
});
it('uses the same unit curation on either end even when historical role fields disagree',()=>{
 const m=fixture(),n=m.locality_navigation!;
 n.localities.push({id:'unit',name:'Unidade sintética',type:'unit_establishment',operational_status:'active',origin_selection:'included',destination_selection:'excluded',parent_id:'start'});
 n.unit_groups!.push({locality_id:'start',unit_ids:['unit'],allow_parent_access:false});
 n.services.push({locality_id:'unit',poi_id:'A',priority:'primary',mode:'own_external_access'});
 expect(unitChoices(m,'start',false)).toEqual([]);expect(unitChoices(m,'start',true)).toEqual([]);
 n.localities[3]!.destination_selection='included';expect(unitChoices(m,'start',false)).toEqual(unitChoices(m,'start',true));
});
it('renders matching initial options and keeps excluded places out of both selectors',()=>{
 render(<LocalityPoints m={fixture()}/>);
 const o=within(screen.getByRole('group',{name:'Origem'})),d=within(screen.getByRole('group',{name:'Destino'}));
 expect(o.getAllByRole('option').map(e=>e.textContent?.replace('origem','destino'))).toEqual(d.getAllByRole('option').map(e=>e.textContent));
 expect(o.queryByRole('option',{name:/Área excluída/})).toBeNull();expect(d.queryByRole('option',{name:/Área excluída/})).toBeNull();
 expect(screen.getByRole('button',{name:'Escolher trajeto'})).toBeDisabled();
});

