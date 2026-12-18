import {afterEach,expect,it,vi} from 'vitest';
import {cleanup,fireEvent,render,screen,waitFor} from '@testing-library/react';
import {AppStateProvider,useApp} from '../lib/app-state';
import {HOMOLOGATION_MESSAGE} from '../lib/homologation';
import {LIMITS} from '../lib/package/importer';
import {useState} from 'react';
vi.mock('../lib/package/idb-store',()=>({createIdbStore:()=>({getActive:async()=>null,getPrevious:async()=>null,listInstalled:async()=>[]})}));
afterEach(()=>{cleanup();localStorage.clear();vi.unstubAllGlobals();});
function State(){const s=useApp();return <div><p>{s.ready?'Local maps ready':'Loading'}</p><p>{s.repositoryAuth}</p><p>{s.reviewAccess}</p><p>{s.catalogError}</p></div>;}
it('starts local maps with inert signed-out auth and no repository request',async()=>{
 const fetcher=vi.fn();vi.stubGlobal('fetch',fetcher);
 render(<AppStateProvider><State/></AppStateProvider>);
 await waitFor(()=>expect(screen.getByText('Local maps ready')).toBeInTheDocument());
 expect(screen.getByText('signed-out')).toBeInTheDocument();expect(screen.getByText('none')).toBeInTheDocument();
 expect(screen.getByText(HOMOLOGATION_MESSAGE)).toBeInTheDocument();
 expect(fetcher).not.toHaveBeenCalled();
});
it('provider rejects actual oversize File.size before arrayBuffer and without network',async()=>{
 const fetcher=vi.fn();vi.stubGlobal('fetch',fetcher);
 const file=new File(['small'],'oversize.zip');Object.defineProperty(file,'size',{value:LIMITS.maxCompressedBytes+1});const read=vi.fn();Object.defineProperty(file,'arrayBuffer',{value:read});
 function Import(){const {ready,importFile}=useApp();const [error,setError]=useState('');return <><p>{ready?'Pronto':'Carregando'}</p><button onClick={()=>void importFile(file).catch(e=>setError(e.message))}>Importar</button>{error&&<p role="alert">{error}</p>}</>;}
 render(<AppStateProvider><Import/></AppStateProvider>);await screen.findByText('Pronto');fireEvent.click(screen.getByRole('button',{name:'Importar'}));
 expect(await screen.findByRole('alert')).toHaveTextContent('Arquivo acima de 256 MiB.');expect(read).not.toHaveBeenCalled();expect(fetcher).not.toHaveBeenCalled();
});

