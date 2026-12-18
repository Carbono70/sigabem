import { cleanup, render, screen, waitFor, act } from '@testing-library/react';
import { afterEach, expect, it, vi } from 'vitest';
import { InstalledMapCard } from '../components/installed-map-card';
const mocks=vi.hoisted(()=>({read:vi.fn(),get:vi.fn()}));
vi.mock('../lib/package/idb-store',()=>({readInstalledMedia:mocks.read,createIdbStore:()=>({getInstalled:mocks.get})}));
const map={key:'map',packageId:'map',version:'1',name:'Mapa de teste',hash:'a',location:'',importedAt:'2026-11-08T00:00:00Z'};
afterEach(()=>{cleanup();vi.unstubAllGlobals();vi.clearAllMocks();});
it('reads separate media only on visibility, retains credits and never reads full packages',async()=>{
 let visible:IntersectionObserverCallback|undefined;
 vi.stubGlobal('IntersectionObserver',class {constructor(cb:IntersectionObserverCallback){visible=cb;}observe(){}disconnect(){}});
 vi.stubGlobal('URL',class extends URL {static override createObjectURL=()=> 'blob:test';static override revokeObjectURL=()=>{};});
 const d={path:'assets/map-icon.png',mime_type:'image/png',bytes:1,sha256:'a'.repeat(64),width:512,height:512,alt:'Ícone próprio',credit:'Autor local',license:'Licença local',source_url:'https://example.test/fonte'};
 mocks.read.mockResolvedValue({media:{icon:{bytes:new Uint8Array([1]),descriptor:d},photo:{bytes:new Uint8Array([2]),descriptor:{...d,alt:'Foto própria',mime_type:'image/jpeg',width:1600,height:900}}}});
 render(<ul><InstalledMapCard map={map} active busy={false} onActivate={vi.fn()} onDelete={vi.fn()}/></ul>);expect(mocks.read).not.toHaveBeenCalled();
 await act(async()=>{visible?.([{isIntersecting:true} as IntersectionObserverEntry],{} as IntersectionObserver);});
 await waitFor(()=>expect(screen.getByRole('img',{name:'Ícone próprio'})).toBeVisible());expect(screen.getByRole('img',{name:'Foto própria'})).toHaveAttribute('loading','lazy');expect(screen.getByText(/Ícone: Autor local/)).toBeInTheDocument();expect(mocks.get).not.toHaveBeenCalled();expect(mocks.read).toHaveBeenCalledExactlyOnceWith('map');
});
it('legacy map without optional media retains fallback and activation',async()=>{mocks.read.mockResolvedValue({});const activate=vi.fn();const view=render(<ul><InstalledMapCard map={map} active={false} busy={false} onActivate={activate} onDelete={vi.fn()}/></ul>);await waitFor(()=>expect(mocks.read).toHaveBeenCalled());expect(view.container.querySelector('svg')).not.toBeNull();expect(screen.queryByRole('img')).toBeNull();screen.getByRole('button',{name:'Usar este mapa'}).click();expect(activate).toHaveBeenCalledWith('map');});
