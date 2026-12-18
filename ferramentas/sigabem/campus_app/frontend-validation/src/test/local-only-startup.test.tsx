import {afterEach,expect,it,vi} from 'vitest';
import {cleanup,render,screen,waitFor} from '@testing-library/react';
import {AppStateProvider,useApp} from '../lib/app-state';
vi.mock('@/integrations/supabase/client',()=>({supabase:{get auth(){throw new Error('Repository not configured');}}}));
vi.mock('../lib/package/idb-store',()=>({createIdbStore:()=>({getActive:async()=>null,getPrevious:async()=>null,listInstalled:async()=>[]})}));
afterEach(()=>{cleanup();localStorage.clear();});
function State(){const s=useApp();return <div><p>{s.ready?'Local maps ready':'Loading'}</p><p>{s.repositoryAuth}</p><p>{s.reviewAccess}</p><p>{s.catalogError}</p></div>;}
it('keeps local storage available when repository setup fails without granting repository or review access',async()=>{
 render(<AppStateProvider><State/></AppStateProvider>);
 await waitFor(()=>expect(screen.getByText('Local maps ready')).toBeInTheDocument());
 expect(screen.getByText('signed-out')).toBeInTheDocument();expect(screen.getByText('none')).toBeInTheDocument();
 expect(screen.getByText(/Repositório indisponível.*mapas locais continuam disponíveis/)).toBeInTheDocument();
});
