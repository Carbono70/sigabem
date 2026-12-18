import type {ReactNode} from 'react';
import {afterEach,expect,it,vi} from 'vitest';
import {act,cleanup,fireEvent,render,screen,waitFor} from '@testing-library/react';
import {Route} from '../routes/percurso';
import {transitionFixture} from './guidance-fixture';
import {startSession,type Session} from '../lib/navigation';
import {DEFAULT_PREFS} from '../lib/prefs';
const mocks=vi.hoisted(()=>({app:vi.fn(),navigate:vi.fn()}));
vi.mock('@/lib/app-state',()=>({useApp:mocks.app}));
vi.mock('@tanstack/react-router',async original=>({...await original<typeof import('@tanstack/react-router')>(),useNavigate:()=>mocks.navigate,Link:({children}:{children:ReactNode})=><a>{children}</a>}));
afterEach(()=>{cleanup();vi.unstubAllGlobals();});
it('pauses audio at reviewed events and requires manual leave/resume before physical arrival',async()=>{
 const audios:{onended?:()=>void}[]=[];
 class AudioMock {onended?:()=>void;constructor(url?:string){if(url!==undefined)audios.push(this);}play(){return Promise.resolve();}pause(){}removeAttribute(){}load(){}}
 vi.stubGlobal('Audio',AudioMock);vi.stubGlobal('URL',{createObjectURL:()=> 'blob:synthetic',revokeObjectURL:vi.fn()});
 const m=await transitionFixture();
 let session:Session|null=startSession(m,m.routes[0]!.id,null,'guidance','trecho');
 const state={ready:true,pkg:{manifest:m,audio:{a1:new Blob(['fictitious'])}},prefs:DEFAULT_PREFS,session:session as Session|null,setSession:(s:Session|null)=>{session=s;state.session=s;view.rerender(<Component/>);}};
 mocks.app.mockImplementation(()=>state);const Component=Route.options.component!,view=render(<Component/>);
 await waitFor(()=>expect(audios).toHaveLength(1));
 expect(screen.getByRole('region',{name:'Saída da referência tátil'})).toBeInTheDocument();
 expect(screen.queryByRole('button',{name:'Cheguei ao final deste trecho'})).toBeNull();
 act(()=>audios[0]?.onended?.());await act(async()=>{});
 expect(audios).toHaveLength(1);expect(session!.confirmedIndex).toBe(-1);
 fireEvent.click(screen.getByRole('button',{name:'Estou no marco indicado para mudar a orientação'}));
 expect(session!.confirmedIndex).toBe(-1);await waitFor(()=>expect(audios).toHaveLength(2));
 fireEvent.click(screen.getByRole('button',{name:'Cheguei ao final deste trecho'}));
 expect(session!.confirmedIndex).toBe(1);
 expect(screen.getByRole('region',{name:'Retomada da referência tátil'})).toBeInTheDocument();
 expect(screen.queryByRole('button',{name:'Cheguei ao destino'})).toBeNull();
 fireEvent.click(screen.getByRole('button',{name:'Rever trecho anterior'}));
 expect(session!.confirmedIndex).toBe(1);expect(screen.getByText('Instrução sintética um.')).toBeInTheDocument();
 fireEvent.click(screen.getByRole('button',{name:'Voltar ao trecho atual'}));
 fireEvent.click(screen.getByRole('button',{name:'Reencontrei e me alinhei ao caminho tátil'}));
 expect(session!.confirmedIndex).toBe(1);
 fireEvent.click(screen.getByRole('button',{name:'Cheguei ao destino'}));expect(session!.arrived).toBe(true);
 expect(screen.getByRole('heading',{name:'Siga Bem'})).toBeInTheDocument();
});

