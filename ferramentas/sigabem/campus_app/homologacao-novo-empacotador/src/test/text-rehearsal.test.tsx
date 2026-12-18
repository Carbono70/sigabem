import {afterEach,expect,it,vi} from 'vitest';
import {cleanup,fireEvent,render,screen} from '@testing-library/react';
import type {ReactNode} from 'react';
import {transitionFixture} from './guidance-fixture';
import {interfaceTestability,startability,startSession,getRouteSteps,getRouteGroups,confirmSectionEnd,completeInterfaceTest} from '../lib/navigation';
import {navigationText,rehearsalNavigationText,type NavigationText} from '../lib/package/navigation-texts';
import {validateManifest} from '../lib/package/schema';
import {NavigationNarration} from '../components/navigation-narration';
import {Route} from '../routes/rota.$routeId';
import {DEFAULT_PREFS} from '../lib/prefs';

const mocks=vi.hoisted(()=>({app:vi.fn(),begin:vi.fn(),navigate:vi.fn()}));
vi.mock('@/lib/app-state',()=>({useApp:mocks.app}));
vi.mock('@tanstack/react-router',async original=>({...await original<typeof import('@tanstack/react-router')>(),useNavigate:()=>mocks.navigate,Link:({children}:{children:ReactNode})=><a>{children}</a>}));
afterEach(()=>{cleanup();vi.restoreAllMocks();});

async function fixture(){
 const m=await transitionFixture(),r=m.routes[0]!;
 m.schema_version=2;m['audio_mode']='screen_reader';m.audio=[];
 m.compatibility={app_id:'sigabem',min_app_version:'0.23.0',required_features:['screen-reader-text-v1','guidance-transitions-v1','navigation-texts-v1']};
 m.instructions.forEach(i=>delete i.audio_id);
 m.publication_status='interface_test';r.status='draft';r.eligible=false;r.interface_test=true;
 m.guidance_transitions!.entries.forEach(e=>{e.review_status='draft';e.fact_check_status='unverified';e.connection_review_status='pending';e.physical_passage_confirmed=false;});
 r.overview='Distância estimada: aproximadamente 310 metros. O trajeto está dividido em 2 trechos.';
 r.distance_m=310.80780404132565;r.distance_method='frozen_candidate_physical_length';
 const entry:NavigationText={id:'synthetic-preparation',revision:1,target_type:'route',target_id:r.id,purpose:'departure_preparation',support_profile:'visual',language:'pt-BR',text:r.overview+'\n\nPreparação fictícia: posicione-se de costas para a porta.',text_hash:'a'.repeat(64),orientation_basis:'synthetic',review_status:'draft',fact_check_status:'unverified',conditions:[],evidence_refs:[],source_refs:[],review_notes:[]};
 m.navigation_texts={contract_version:'navigation-texts-v1',schema_version:1,entries:[entry],bindings:[]};
 return m;
}

it('rehearses draft transitions without approving them or enabling guidance',async()=>{
 const m=await fixture(),r=m.routes[0]!,before=JSON.stringify(m);
 expect(validateManifest(m).ok).toBe(true);expect(interfaceTestability(m,r).ok).toBe(true);
 expect(startability(m,r).ok).toBe(false);expect(()=>startSession(m,r.id)).toThrow();
 const steps=getRouteSteps(m,r),groups=getRouteGroups(m,r);
 let session=startSession(m,r.id,null,'interface_test','trecho');
 expect(session.transitionRequirements).toBeUndefined();
 for(let i=0;i<groups.length;i++)session=confirmSectionEnd(session,steps,groups);
 expect(completeInterfaceTest(session,steps,groups).arrived).toBe(true);
 expect(JSON.stringify(m)).toBe(before);expect(navigationText(m,r.id,'departure_preparation')).toBeUndefined();
});

it('retains both opt-ins, rejected transitions, contract and place guards',async()=>{
 const m=await fixture(),r=m.routes[0]!;
 r.interface_test=false;expect(interfaceTestability(m,r).ok).toBe(false);r.interface_test=true;
 m.publication_status='lab';expect(interfaceTestability(m,r).ok).toBe(false);m.publication_status='interface_test';
 m.guidance_transitions!.entries[0]!.review_status='rejected';expect(interfaceTestability(m,r).ok).toBe(false);
 m.guidance_transitions!.entries[0]!.review_status='draft';m.pois.find(p=>p.id===r.origin)!.active=false;expect(interfaceTestability(m,r).ok).toBe(false);
 m.pois.find(p=>p.id===r.origin)!.active=true;m.navigation_texts!.bindings.push({route_id:r.id,purpose:'departure_preparation',text_id:'synthetic-preparation'});expect(interfaceTestability(m,r).ok).toBe(false);
});

it('does not choose conflicting, ambiguous, wrong-route or wrong-phase draft text',async()=>{
 const m=await fixture(),r=m.routes[0]!,e=m.navigation_texts!.entries[0]!;
 expect(rehearsalNavigationText(m,r.id,'departure_preparation')).toBe(e);
 expect(rehearsalNavigationText(m,'other','departure_preparation')).toBeUndefined();
 expect(rehearsalNavigationText(m,r.id,'arrival_guidance')).toBeUndefined();
 e.fact_check_status='conflicting';expect(rehearsalNavigationText(m,r.id,'departure_preparation')).toBeUndefined();e.fact_check_status='unverified';
 m.navigation_texts!.entries.push({...e,id:'second'});expect(rehearsalNavigationText(m,r.id,'departure_preparation')).toBeUndefined();
});

it('shows preparation in the explicit rehearsal and avoids duplicate overview or recorded controls',async()=>{
 const m=await fixture(),r=m.routes[0]!;
 render(<NavigationNarration m={m} routeId={r.id} phases={['journey_overview','departure_preparation']} rehearsal recorded fallback={r.overview}/>);
 expect(screen.getByText(/Preparação fictícia/)).toBeTruthy();
 expect(screen.getAllByText(/Distância estimada/)).toHaveLength(1);
 expect(screen.queryByRole('button',{name:/Ouvir/})).toBeNull();
});

it('offers a guarded test button on the preparation page with concise distance and real draft text',async()=>{
 const m=await fixture(),r=m.routes[0]!;
 vi.spyOn(Route,'useParams').mockReturnValue({routeId:r.id});vi.spyOn(Route,'useSearch').mockReturnValue({});
 mocks.begin.mockReset();mocks.navigate.mockReset();mocks.app.mockReturnValue({ready:true,pkg:{manifest:m,audio:{}},session:null,beginSession:mocks.begin,prefs:{...DEFAULT_PREFS,routePreferencesCompleted:true,outputMode:'screen_reader'},endJourney:vi.fn(),navigationActive:false});
 const Component=Route.options.component!;render(<Component/>);
 expect(screen.getByText(/Preparação fictícia/)).toBeTruthy();
 expect(screen.queryByText(/não tem orientação de saída/)).toBeNull();
 expect(document.body.textContent).not.toMatch(/310\.807|frozen_candidate|O mapa declara|somente consulta/);
 expect(mocks.begin).not.toHaveBeenCalled();fireEvent.click(screen.getByRole('button',{name:'Iniciar teste da interface'}));
 expect(mocks.begin).toHaveBeenCalledWith(r.id,'interface_test','trecho');
});
