import type {ReactNode} from 'react';
import {afterEach,describe,it,expect,vi} from 'vitest';
import {cleanup,fireEvent,render,screen,waitFor} from '@testing-library/react';
import {Route} from '../routes/rota.$routeId';
import {departureManifest,silentTestWav} from './departure-runtime-fixture';
import {DEFAULT_PREFS} from '../lib/prefs';
const mocks=vi.hoisted(()=>({app:vi.fn(),navigate:vi.fn(),begin:vi.fn()}));
vi.mock('@/lib/app-state',()=>({useApp:mocks.app}));
vi.mock('@tanstack/react-router',async original=>({...await original<typeof import('@tanstack/react-router')>(),useNavigate:()=>mocks.navigate,Link:({children}:{children:ReactNode})=><a>{children}</a>}));
afterEach(()=>{cleanup();vi.restoreAllMocks();vi.unstubAllGlobals()});
async function mount(recorded=false){
 const m=await departureManifest();
 vi.spyOn(Route,'useParams').mockReturnValue({routeId:'grouped'});
 vi.spyOn(Route,'useSearch').mockReturnValue({});
 mocks.begin.mockReset();mocks.navigate.mockReset();
 mocks.app.mockReturnValue({ready:true,pkg:{manifest:m,audio:{'prep-audio':new Blob([silentTestWav()])}},session:null,beginSession:mocks.begin,prefs:{...DEFAULT_PREFS,routePreferencesCompleted:true,outputMode:recorded?'app_audio':'screen_reader'},endJourney:vi.fn(),navigationActive:false});
 const Component=Route.options.component!;render(<Component/>);return m;
}
describe('preparation screen declares a shared endpoint explicitly',()=>{
 it('does not start when merely displaying the preparation; the labelled button sends the declaration',async()=>{
  await mount();expect(mocks.begin).not.toHaveBeenCalled();
  expect(screen.getByText(/Quando estiver no ponto indicado/)).toBeTruthy();
  fireEvent.click(screen.getByRole('button',{name:'Estou no ponto indicado. Iniciar',exact:true}));
  await waitFor(()=>expect(mocks.begin).toHaveBeenCalledWith('grouped','guidance','trecho',{},true));
  expect(mocks.navigate).toHaveBeenCalledWith({to:'/percurso'});
 });
 it('playing the preparation recording does not start or declare a session',async()=>{
  let plays=0;class AudioMock{play(){plays++;return Promise.resolve()}pause(){}removeAttribute(){}load(){}}
  vi.stubGlobal('Audio',AudioMock);vi.stubGlobal('URL',{createObjectURL:()=> 'blob:synthetic',revokeObjectURL:vi.fn()});
  await mount(true);fireEvent.click(screen.getByRole('button',{name:/Ouvir descrição/}));
  await waitFor(()=>expect(plays).toBe(1));expect(mocks.begin).not.toHaveBeenCalled();expect(mocks.navigate).not.toHaveBeenCalled();
 });
});
