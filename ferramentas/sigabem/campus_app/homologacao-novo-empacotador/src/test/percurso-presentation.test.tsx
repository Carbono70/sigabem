import type { ReactNode } from 'react';
import { act, cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { Route } from '../routes/percurso';
import { syntheticManifest } from './navigation-fixture';
import { DEFAULT_PREFS, type Prefs } from '../lib/prefs';
import { startSession, type Session } from '../lib/navigation';
import type { Manifest } from '../lib/package/schema';
import type { NarrativePhase, NavigationText } from '../lib/package/navigation-texts';
import { HOST_BADGE_CLEARANCE_PROPERTY } from '../hooks/use-host-badge-clearance';

const mocks=vi.hoisted(()=>({app:vi.fn(),setSession:vi.fn(),navigate:vi.fn()}));
vi.mock('@/lib/app-state',()=>({useApp:mocks.app}));
vi.mock('@tanstack/react-router',async original=>({...await original<typeof import('@tanstack/react-router')>(),useNavigate:()=>mocks.navigate,Link:({children}:{children:ReactNode})=><a>{children}</a>}));

let audios:AudioMock[];
let requestedBlobs:Blob[];
class AudioMock {
  output:boolean;
  duration=NaN;
  src='';preload='';
  onloadedmetadata?:()=>void;
  ondurationchange?:()=>void;
  onplaying?:()=>void;
  onended?:()=>void;
  onerror?:()=>void;
  pause=vi.fn();removeAttribute=vi.fn();load=vi.fn();
  play=vi.fn(()=>Promise.resolve());
  constructor(url?:string){this.output=url!==undefined;audios.push(this);}
}
const players=()=>audios.filter(audio=>audio.output);
const probes=()=>audios.filter(audio=>!audio.output);
function fixture(){
  const m=syntheticManifest();
  m.audio=[{id:'a1',path:'audio/a1.wav',sha256:'0'.repeat(64),text_hash:'0'.repeat(64)}];
  m.sections.forEach(s=>{s.audio_id='a1';});
  return m;
}
function narrative(id:string,purpose:NarrativePhase,audioId:string,text:string):NavigationText{
  return {id,revision:1,target_type:'route',target_id:'grouped',purpose,support_profile:'visual',language:'pt-BR',text,text_hash:'1'.repeat(64),orientation_basis:'not_specified',review_status:'approved',fact_check_status:'confirmed',conditions:[],evidence_refs:[],source_refs:[],review_notes:[],reviewed_by:'Fixture',reviewed_at:'2026-11-15T00:00:00Z',audio_id:audioId};
}
function overviewFixture(){
  const m=fixture(),r=m.routes[0]!;
  r.overview_audio_id='legacy-overview';r.farewell_audio_id='farewell';
  const overview=narrative('overview','journey_overview','bound-overview','Descrição geral sintética.');
  const alternative=narrative('alternative','alternative_summary','alternative-audio','Resumo alternativo que não deve tocar.');
  m.navigation_texts={contract_version:'navigation-texts-v1',schema_version:1,entries:[overview,alternative],bindings:[{route_id:'grouped',purpose:'journey_overview',text_id:'overview'},{route_id:'grouped',purpose:'alternative_summary',text_id:'alternative'}]};
  m.compatibility={app_id:'sigabem',min_app_version:'0.15.0',required_features:['navigation-texts-v1']};
  m.audio.push(...['bound-overview','legacy-overview','alternative-audio','farewell'].map((id,n)=>({id,path:`audio/${id}.wav`,sha256:String(n+1).repeat(64),text_hash:'1'.repeat(64)})));
  const audio=Object.fromEntries(m.audio.map(a=>[a.id,new Blob([a.id])]));
  return {m,audio};
}
function open({m=fixture(),audio={a1:new Blob(['a1'])},mode='trecho' as 'trecho'|'detalhado'|'completo',prefs={...DEFAULT_PREFS},initialSession}: {m?:Manifest;audio?:Record<string,Blob>;mode?:'trecho'|'detalhado'|'completo';prefs?:Prefs;initialSession?:Session}={}){
  const route=m.routes[0]!;
  let session:Session|null=initialSession??startSession(m,route.id,null,'guidance',mode);
  const state={ready:true,pkg:{manifest:m,audio},prefs,session:session as Session|null,setSession:mocks.setSession};
  mocks.app.mockImplementation(()=>state);
  const Component=Route.options.component!;
  const view=render(<Component/>);
  mocks.setSession.mockImplementation((next:Session|null)=>{session=next;state.session=next;view.rerender(<Component/>);});
  return {state,view,Component};
}
beforeEach(()=>{
  audios=[];requestedBlobs=[];mocks.setSession.mockReset();mocks.navigate.mockReset();
  vi.stubGlobal('Audio',AudioMock);
  vi.stubGlobal('URL',{createObjectURL:vi.fn((blob:Blob)=>{requestedBlobs.push(blob);return `blob:${requestedBlobs.length}`;}),revokeObjectURL:vi.fn()});
});
afterEach(()=>{cleanup();vi.unstubAllGlobals();});

describe('active navigation presentation',()=>{
  it('reserves a separate arrival row after one scrollable content region',async()=>{
    const m=fixture();
    m.sections[0]!.text=`Siga em frente. ${'Continue pela rota sinalizada com atenção. '.repeat(30)}`;
    const {view}=open({m});
    await screen.findByRole('button',{name:'Ouvir novamente'});
    const arrival=screen.getByRole('button',{name:'Cheguei ao final deste trecho'});
    const footer=arrival.parentElement!;
    const scroll=view.container.querySelector('.navigation-scroll')!;
    expect(view.container.querySelector('.navigation-screen-with-arrival')).toBeInTheDocument();
    expect(footer).toHaveClass('arrival-action');
    expect(scroll).toContainElement(screen.getByText(/Continue pela rota sinalizada/));
    for(const name of ['Pausar percurso','Encerrar trajeto','Mudar para instruções por segmentos']) {
      expect(scroll).toContainElement(screen.getByRole('button',{name}));
    }
    expect(scroll).toContainElement(screen.getByRole('heading',{name:'Descrição geral do trajeto'}));
    expect(scroll).not.toContainElement(arrival);
    expect(scroll.compareDocumentPosition(footer)&Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(screen.getAllByRole('button',{name:'Cheguei ao final deste trecho'})).toHaveLength(1);
  });

  it('reserves only a visible hosting badge band and cleans up on close, removal and unmount',async()=>{
    vi.stubGlobal('innerHeight',844);
    const makeBadge=(id:string)=>{
      const element=document.createElement('div');element.id=id;
      element.getBoundingClientRect=()=>({x:0,y:808,top:808,bottom:832,left:0,right:100,width:100,height:24,toJSON:()=>({})}) as DOMRect;
      document.body.append(element);return element;
    };
    const cta=makeBadge('lovable-badge-cta'),close=makeBadge('lovable-badge-close');
    const {view}=open({prefs:{...DEFAULT_PREFS,outputMode:'screen_reader'}});
    const root=view.container.querySelector<HTMLElement>('.navigation-screen-with-arrival')!;
    await waitFor(()=>expect(root.style.getPropertyValue(HOST_BADGE_CLEARANCE_PROPERTY)).toBe('36px'));
    cta.style.display='none';close.style.display='none';
    await waitFor(()=>expect(root.style.getPropertyValue(HOST_BADGE_CLEARANCE_PROPERTY)).toBe(''));
    cta.style.display='block';close.style.display='block';
    await waitFor(()=>expect(root.style.getPropertyValue(HOST_BADGE_CLEARANCE_PROPERTY)).toBe('36px'));
    cta.remove();close.remove();
    await waitFor(()=>expect(root.style.getPropertyValue(HOST_BADGE_CLEARANCE_PROPERTY)).toBe(''));
    document.body.append(cta,close);
    await waitFor(()=>expect(root.style.getPropertyValue(HOST_BADGE_CLEARANCE_PROPERTY)).toBe('36px'));
    view.unmount();
    expect(root.style.getPropertyValue(HOST_BADGE_CLEARANCE_PROPERTY)).toBe('');
  });

  it('does not expose the reserved arrival row while reviewing an earlier section',async()=>{
    const {view}=open();
    await screen.findByRole('button',{name:'Ouvir novamente'});
    await act(async()=>{fireEvent.click(screen.getByRole('button',{name:'Cheguei ao final deste trecho'}));});
    await act(async()=>{fireEvent.click(screen.getByRole('button',{name:'Rever trecho anterior'}));});
    expect(screen.getByText('Revendo conteúdo anterior. Sua posição não mudou.')).toBeInTheDocument();
    expect(screen.queryByRole('button',{name:/Cheguei/})).not.toBeInTheDocument();
    expect(view.container.querySelector('.navigation-screen-with-arrival')).not.toBeInTheDocument();
    expect(view.container.querySelector('.navigation-scroll')).toContainElement(screen.getByRole('button',{name:'Voltar ao trecho atual'}));
  });

  it('removes only the inventoried visible prompts and preserves the tactile warning and source',async()=>{
    const m=fixture();
    m.instructions[0]!.text='Siga em frente. Me avise quando chegar lá. Quando chegar a esse ponto, me avise. Confirme sua chegada para prosseguirmos. Confirme o reencontro com o piso tátil antes de voltar a segui-lo.';
    const original=m.instructions[0]!.text;
    open({m,mode:'detalhado'});
    await screen.findByRole('button',{name:'Ouvir novamente'});
    expect(screen.getByText('Siga em frente. Confirme o reencontro com o piso tátil antes de voltar a segui-lo.')).toBeInTheDocument();
    expect(screen.queryByText(/Me avise quando chegar lá\.|Quando chegar a esse ponto, me avise\.|Confirme sua chegada para prosseguirmos\./)).not.toBeInTheDocument();
    expect(m.instructions[0]!.text).toBe(original);
  });

  it.each(['bound','fallback'] as const)('plays the %s overall recording without changing navigation state',async kind=>{
    const {m,audio}=overviewFixture();
    if(kind==='fallback')delete audio['bound-overview'];
    const {state}=open({m,audio});
    await waitFor(()=>expect(requestedBlobs).toHaveLength(2));
    const before=state.session;
    fireEvent.click(screen.getByRole('button',{name:'Ouvir descrição do trajeto novamente'}));
    await waitFor(()=>expect(requestedBlobs).toHaveLength(4));
    expect(requestedBlobs.at(-1)).toBe(kind==='bound'?audio['bound-overview']:audio['legacy-overview']);
    expect(requestedBlobs.at(-1)).not.toBe(audio['alternative-audio']);
    expect(state.session).toBe(before);
    expect(mocks.setSession).not.toHaveBeenCalled();
    expect(screen.getByText('Este trajeto está dividido em 2 trechos.')).toBeInTheDocument();
  });

  it('is honest when overview audio is missing and keeps text consultation silent in reader mode',async()=>{
    const m=fixture();
    const first=open({m});
    await screen.findByRole('button',{name:'Ouvir novamente'});
    expect(screen.getByRole('note')).toHaveTextContent('A descrição geral não tem gravação disponível neste mapa.');
    expect(screen.queryByRole('button',{name:'Ouvir descrição do trajeto novamente'})).not.toBeInTheDocument();
    first.view.unmount();requestedBlobs=[];
    open({m,prefs:{...DEFAULT_PREFS,outputMode:'screen_reader'}});
    expect(screen.getByText('Ler descrição geral do trajeto')).toBeInTheDocument();
    expect(screen.queryByRole('button',{name:/Ouvir/})).not.toBeInTheDocument();
    await act(async()=>{});
    expect(requestedBlobs).toHaveLength(0);
  });

  it('toggles modes at the same indices through review and reload without confirming arrival',async()=>{
    const {state,view,Component}=open();
    await screen.findByRole('button',{name:'Ouvir novamente'});
    fireEvent.click(screen.getByRole('button',{name:'Cheguei ao final deste trecho'}));
    fireEvent.click(screen.getByRole('button',{name:'Rever trecho anterior'}));
    expect(state.session).toMatchObject({mode:'trecho',consultIndex:0,confirmedIndex:1,arrived:false});
    fireEvent.click(screen.getByRole('button',{name:'Mudar para instruções por segmentos'}));
    await act(async()=>{});
    expect(state.session).toMatchObject({mode:'detalhado',consultIndex:0,confirmedIndex:1,arrived:false});
    expect(screen.getByText('Revendo conteúdo anterior. Sua posição não mudou.')).toBeInTheDocument();
    state.session=JSON.parse(JSON.stringify(state.session));
    view.unmount();
    const reloaded=render(<Component/>);
    mocks.setSession.mockImplementation((next:Session|null)=>{state.session=next;reloaded.rerender(<Component/>);});
    await act(async()=>{});
    fireEvent.click(screen.getByRole('button',{name:'Mudar para instruções por trechos'}));
    await act(async()=>{});
    expect(state.session).toMatchObject({mode:'trecho',consultIndex:0,confirmedIndex:1,arrived:false});
    expect(screen.getByText('Revendo conteúdo anterior. Sua posição não mudou.')).toBeInTheDocument();
    expect(screen.queryByRole('button',{name:'Cheguei ao destino'})).not.toBeInTheDocument();
  });

  it('uses one duration-gated pause control for section, overall and farewell clips',async()=>{
    const {m,audio}=overviewFixture();
    const {state,view,Component}=open({m,audio});
    await waitFor(()=>expect(players()).toHaveLength(1));
    expect(screen.queryByRole('button',{name:'Pausar áudio'})).not.toBeInTheDocument();
    await act(async()=>{probes()[0]!.duration=60.1;probes()[0]!.onloadedmetadata?.();});
    expect(await screen.findAllByRole('button',{name:'Pausar áudio'})).toHaveLength(1);
    fireEvent.click(screen.getByRole('button',{name:'Ouvir descrição do trajeto novamente'}));
    await waitFor(()=>expect(players()).toHaveLength(2));
    expect(screen.queryByRole('button',{name:'Pausar áudio'})).not.toBeInTheDocument();
    act(()=>{probes()[0]!.ondurationchange?.();});
    expect(screen.queryByRole('button',{name:'Pausar áudio'})).not.toBeInTheDocument();
    await act(async()=>{probes()[1]!.duration=60.1;probes()[1]!.onloadedmetadata?.();});
    expect(await screen.findAllByRole('button',{name:'Pausar áudio'})).toHaveLength(1);
    act(()=>{state.session={...state.session!,arrived:true,finalized:true};view.rerender(<Component/>);});
    fireEvent.click(screen.getByRole('button',{name:'Ouvir despedida'}));
    await waitFor(()=>expect(players()).toHaveLength(3));
    expect(screen.queryByRole('button',{name:'Pausar áudio'})).not.toBeInTheDocument();
    await act(async()=>{probes()[2]!.duration=60.1;probes()[2]!.ondurationchange?.();});
    expect(await screen.findAllByRole('button',{name:'Pausar áudio'})).toHaveLength(1);
    fireEvent.click(screen.getByRole('button',{name:'Pausar áudio'}));
    expect(screen.queryByRole('button',{name:'Pausar áudio'})).not.toBeInTheDocument();
  });
});

