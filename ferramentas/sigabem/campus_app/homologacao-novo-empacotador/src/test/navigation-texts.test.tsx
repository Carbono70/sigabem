import {afterEach,beforeEach,describe,expect,it,vi} from 'vitest';
import {cleanup,fireEvent,render,screen} from '@testing-library/react';
import {NavigationNarration} from '../components/navigation-narration';
import {navigationTextErrors,type NavigationText} from '../lib/package/navigation-texts';
import {validateManifest} from '../lib/package/schema';
import {parsePackageFile,sha256Hex} from '../lib/package/importer';
import {syntheticManifest} from './navigation-fixture';

async function fixture(){
 const m=syntheticManifest();const content='Descrição sintética do trajeto escolhido.';const hash=await sha256Hex(new TextEncoder().encode(content));
 const e:NavigationText={id:'nt1',revision:1,target_type:'route',target_id:'grouped',purpose:'journey_overview',support_profile:'visual',language:'pt-BR',text:content,text_hash:hash,orientation_basis:'not_specified',review_status:'approved',fact_check_status:'confirmed',conditions:[],evidence_refs:[],source_refs:[],review_notes:[],reviewed_by:'Ensaio',reviewed_at:'2026-11-14T12:00:00Z',audio_id:'nt-audio'};
 m.compatibility={app_id:'sigabem',min_app_version:'0.15.0',required_features:['navigation-texts-v1']};
 m.audio=[{id:'a1',path:'audio/steps.wav',sha256:'0'.repeat(64),text_hash:'0'.repeat(64)},{id:'nt-audio',path:'audio/narrative.wav',text:content,text_hash:hash,sha256:'1'.repeat(64)}];
 m.navigation_texts={contract_version:'navigation-texts-v1',schema_version:1,entries:[e],bindings:[{route_id:'grouped',purpose:'journey_overview',text_id:'nt1'}]};
 return m;
}
describe('versioned navigation text contract',()=>{
 it('imports approved text and keeps legacy maps compatible',async()=>{
  const m=await fixture();expect(validateManifest(m).ok).toBe(true);
  const p=await parsePackageFile('synthetic.json',new TextEncoder().encode(JSON.stringify(m)));expect(p.manifest.navigation_texts?.entries[0]?.text).toBe(m.navigation_texts!.entries[0]!.text);
  const legacy=syntheticManifest();legacy.audio=[{id:'a1',path:'audio/steps.wav',sha256:'0'.repeat(64),text_hash:'0'.repeat(64)}];expect(validateManifest(legacy).ok).toBe(true);
 });
 it('rejects draft bindings, missing references and audio of different text',async()=>{
  const m=await fixture();m.navigation_texts!.entries[0]!.review_status='draft';expect(validateManifest(m).ok).toBe(false);
  m.navigation_texts!.entries[0]!.review_status='approved';m.navigation_texts!.bindings[0]!.route_id='missing';expect(validateManifest(m).ok).toBe(false);
  m.navigation_texts!.bindings[0]!.route_id='grouped';m.audio[1]!.text='Different';expect(validateManifest(m).ok).toBe(false);
 });
 it('rejects duplicate phases and wrong target route',async()=>{
  const m=await fixture();m.navigation_texts!.bindings.push({...m.navigation_texts!.bindings[0]!});expect(validateManifest(m).ok).toBe(false);
  m.navigation_texts!.bindings.pop();m.navigation_texts!.entries[0]!.target_id='another';expect(validateManifest(m).ok).toBe(false);
 });
 it('requires capability and version instead of silent fallback',async()=>{
  const m=await fixture();m.compatibility!.min_app_version='0.14.0';expect(validateManifest(m).ok).toBe(false);
  m.compatibility!.min_app_version='0.15.0';m.compatibility!.required_features=[];expect(validateManifest(m).ok).toBe(false);
 });
 it('checks hashes against actual text at import',async()=>{
  const m=await fixture();m.navigation_texts!.entries[0]!.text_hash='f'.repeat(64);m.audio[1]!.text_hash='f'.repeat(64);
  await expect(parsePackageFile('synthetic.json',new TextEncoder().encode(JSON.stringify(m)))).rejects.toThrow(/Hash do texto|text_hash/);
 });
 it('does not select an entry from another phase',async()=>{
  const m=await fixture();expect(navigationTextErrors(m.navigation_texts,m.routes,m.audio,m.pois)).toEqual([]);
  render(<NavigationNarration m={m} routeId="grouped" phases={['alternative_summary']} fallback="Resumo legado"/>);
  expect(screen.getByText('Resumo legado')).toBeTruthy();expect(screen.queryByText('Descrição sintética do trajeto escolhido.')).toBeNull();
 });
});
let plays=0;let pauses=0;
beforeEach(()=>{
 plays=0;pauses=0;
 class AudioMock{play(){plays++;return Promise.resolve();}pause(){pauses++;}removeAttribute(){}load(){}}
 vi.stubGlobal('Audio',AudioMock);vi.stubGlobal('URL',{createObjectURL:()=> 'blob:test',revokeObjectURL:vi.fn()});
});
afterEach(()=>{cleanup();vi.unstubAllGlobals();});
describe('narration presentation',()=>{
 it('plays only after explicit request and stops on unmount',async()=>{
  const m=await fixture();const view=render(<NavigationNarration m={m} routeId="grouped" phases={['journey_overview']} audio={{'nt-audio':new Blob(['test'])}} recorded/>);
  expect(plays).toBe(0);fireEvent.click(screen.getByRole('button',{name:/Ouvir descrição/}));expect(plays).toBe(1);view.unmount();expect(pauses).toBeGreaterThan(0);
 });
 it('shows text without recordings in screen reader mode',async()=>{
  const m=await fixture();render(<NavigationNarration m={m} routeId="grouped" phases={['journey_overview']} audio={{'nt-audio':new Blob(['test'])}} recorded={false}/>);
  expect(screen.getByText('Descrição sintética do trajeto escolhido.')).toBeTruthy();expect(screen.queryByRole('button',{name:/Ouvir/})).toBeNull();expect(plays).toBe(0);
 });
});

