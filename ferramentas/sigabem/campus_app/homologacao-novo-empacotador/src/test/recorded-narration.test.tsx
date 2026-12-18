import {it,expect,vi} from 'vitest';
import {render,screen,fireEvent,cleanup} from '@testing-library/react';
import {NavigationNarration} from '../components/navigation-narration';
import {transitionFixture} from './guidance-fixture';
import {bundleManifest} from './bundle-fixture';
it('retains verified audio reference in explicit draft rehearsal and hides it in screen-reader mode',async()=>{
 const m=await transitionFixture();m.schema_version=2;m.voice_info=bundleManifest().voice_info!;m.publication_status='interface_test';m.routes[0]!.interface_test=true;
 m.compatibility={app_id:'sigabem',min_app_version:'0.25.0',required_features:['recorded-interface-test-v1']};
 const text='Texto sintético para revisão.';
 m.navigation_texts={contract_version:'navigation-texts-v1',schema_version:1,entries:[{id:'synthetic-draft',revision:1,target_type:'route',target_id:m.routes[0]!.id,purpose:'departure_preparation',support_profile:'visual',language:'pt-BR',text,text_hash:'0'.repeat(64),orientation_basis:'Synthetic only',review_status:'draft',fact_check_status:'unverified',conditions:[],evidence_refs:[],source_refs:[],review_notes:[],audio_id:'a1'}],bindings:[]};
 const audio={a1:new Blob(['synthetic fixture'])},onPlay=vi.fn();
 render(<NavigationNarration m={m} routeId={m.routes[0]!.id} phases={['departure_preparation']} rehearsal recorded audio={audio} onPlay={onPlay}/>);
 expect(screen.getByText('Texto para revisão no teste da interface.')).toBeTruthy();fireEvent.click(screen.getByRole('button',{name:/Ouvir descrição/}));expect(onPlay).toHaveBeenCalledOnce();
 expect(m.navigation_texts.bindings).toEqual([]);expect(m.navigation_texts.entries[0]!.review_status).toBe('draft');cleanup();
 render(<NavigationNarration m={m} routeId={m.routes[0]!.id} phases={['departure_preparation']} rehearsal recorded={false} audio={audio} onPlay={onPlay}/>);
 expect(screen.getByText(text)).toBeTruthy();expect(screen.queryByRole('button',{name:/Ouvir descrição/})).toBeNull();cleanup();
});
