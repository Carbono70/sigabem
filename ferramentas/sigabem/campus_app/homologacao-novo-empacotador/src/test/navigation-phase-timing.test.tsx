import type {ReactNode} from 'react';
import {afterEach,describe,it,expect,vi} from 'vitest';
import {cleanup,fireEvent,render,screen} from '@testing-library/react';
import {Route} from '../routes/percurso';
import {syntheticManifest} from './navigation-fixture';
import {validateManifest} from '../lib/package/schema';
import {parsePackageFile,sha256Hex} from '../lib/package/importer';
import {phaseTimingErrors,arrivalAfterConfirmation} from '../lib/package/navigation-phase-timing';
import {startSession,resume,type Session} from '../lib/navigation';
import {DEFAULT_PREFS} from '../lib/prefs';
const mocks=vi.hoisted(()=>({app:vi.fn(),navigate:vi.fn()}));
vi.mock('@/lib/app-state',()=>({useApp:mocks.app}));
vi.mock('@tanstack/react-router',async original=>({...await original<typeof import('@tanstack/react-router')>(),useNavigate:()=>mocks.navigate,Link:({children}:{children:ReactNode})=><a>{children}</a>}));
afterEach(()=>{cleanup();vi.unstubAllGlobals()});

async function fixture(modern=true){
 const m=syntheticManifest();m.routes=m.routes.slice(0,1);const r=m.routes[0]!;
 r.instruction_ids=['i1'];r.section_ids=['s1'];m.instructions=[{id:'i1',text:'Caminhe até a referência sintética.',confirmable:true}];m.sections=[{id:'s1',title:'Trecho sintético',instruction_ids:['i1']}];
 m.compatibility={app_id:'sigabem',min_app_version:modern?'0.20.0':'0.15.0',required_features:modern?['navigation-texts-v1','navigation-phase-timing-v1']:['navigation-texts-v1']};
 m.navigation_texts={contract_version:'navigation-texts-v1',schema_version:1,entries:[],bindings:[]};
 for(const [purpose,phase,text] of [['arrival_guidance','arrival_guidance','Orientação sintética de chegada após confirmar.'],['entry_guidance','destination_entry','Instrução sintética de entrada.']] as const){
  const hash=await sha256Hex(new TextEncoder().encode(text));const id='text-'+purpose,audio='audio-'+purpose;
  m.audio.push({id:audio,path:`audio/${purpose}.wav`,text,text_hash:hash,sha256:'0'.repeat(64)});
  m.navigation_texts.entries.push({id,revision:1,target_type:'route',target_id:r.id,purpose,support_profile:'visual',language:'pt-BR',text,text_hash:hash,orientation_basis:'fixture',review_status:'approved',fact_check_status:'confirmed',conditions:[],evidence_refs:[],source_refs:[],review_notes:[],reviewed_by:'Revisor sintético',reviewed_at:'2026-11-21T00:00:00Z',audio_id:audio});
  m.navigation_texts.bindings.push({route_id:r.id,purpose:phase,text_id:id});
 }
 if(modern)m.navigation_phase_timing={contract_version:'navigation-phase-timing-v1',schema_version:1,arrival_guidance:'after_final_confirmation'};
 return m;
}
async function mount(modern=true,restored=false){
 const m=await fixture(modern);let session:Session|null=startSession(m,m.routes[0]!.id,null,'guidance','trecho');
 if(restored)session={...session,confirmedIndex:0,arrived:true,finalized:true};
 const state={ready:true,pkg:{manifest:m,audio:{}},prefs:{...DEFAULT_PREFS,outputMode:'screen_reader'},session:session as Session|null,setSession:(s:Session|null)=>{session=s;state.session=s;view.rerender(<Component/>);}};
 mocks.app.mockImplementation(()=>state);const Component=Route.options.component!,view=render(<Component/>);
 return {m,state,view};
}
describe('versioned arrival timing',()=>{
 it('hides arrival and entry until the user confirms the final checkpoint',async()=>{
  const {state}=await mount();expect(screen.queryByText('Orientação sintética de chegada após confirmar.')).toBeNull();expect(screen.queryByText('Instrução sintética de entrada.')).toBeNull();
  expect(state.session!.confirmedIndex).toBe(-1);fireEvent.click(screen.getByRole('button',{name:'Cheguei ao destino'}));
  expect(state.session!.confirmedIndex).toBe(0);expect(state.session!.arrived).toBe(true);
  const arrival=screen.getByText('Orientação sintética de chegada após confirmar.'),entry=screen.getByText('Instrução sintética de entrada.');
  expect(arrival.compareDocumentPosition(entry)&Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  expect(screen.queryByRole('button',{name:/Ouvir/})).toBeNull();
 });
 it('preserves the old preconfirmation arrival timing when the capability is absent',async()=>{
  const {state}=await mount(false);expect(screen.getByText('Orientação sintética de chegada após confirmar.')).toBeInTheDocument();
  expect(state.session!.arrived).toBe(false);fireEvent.click(screen.getByRole('button',{name:'Cheguei ao destino'}));
  expect(screen.queryByText('Orientação sintética de chegada após confirmar.')).toBeNull();expect(screen.getByText('Instrução sintética de entrada.')).toBeInTheDocument();
 });
 it('restores the confirmed stage without returning to movement or advancing position again',async()=>{
  const {state}=await mount(true,true);expect(screen.getByText('Orientação sintética de chegada após confirmar.')).toBeInTheDocument();
  expect(state.session!.confirmedIndex).toBe(0);expect(screen.queryByRole('button',{name:'Cheguei ao destino'})).toBeNull();
 });
 it('requires declared data, capability, minimum version and navigation texts',async()=>{
  const m=await fixture();expect(validateManifest(m).ok).toBe(true);expect(arrivalAfterConfirmation(m)).toBe(true);
  m.compatibility!.min_app_version='0.19.0';expect(validateManifest(m).ok).toBe(false);
  m.compatibility!.min_app_version='0.20.0';delete m.navigation_phase_timing;expect(validateManifest(m).ok).toBe(false);
  expect(phaseTimingErrors({contract_version:'navigation-phase-timing-v1',schema_version:1,arrival_guidance:'before_confirmation'},m.compatibility,true).length).toBeGreaterThan(0);
  expect(phaseTimingErrors({},m.compatibility,false).length).toBeGreaterThan(0);
 });
 it('uses the real importer and prevents resuming malformed timing declarations',async()=>{
  const m=await fixture();const stored=await parsePackageFile('synthetic-timing.json',new TextEncoder().encode(JSON.stringify(m)));expect(arrivalAfterConfirmation(stored.manifest)).toBe(true);
  const session=startSession(m,m.routes[0]!.id);m.navigation_phase_timing!.schema_version=9 as 1;
  expect(resume(session,m).ok).toBe(false);expect(session.confirmedIndex).toBe(-1);
  await expect(parsePackageFile('bad.json',new TextEncoder().encode(JSON.stringify(m)))).rejects.toThrow(/navigation_phase_timing/);
 });
});
