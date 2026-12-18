// @vitest-environment node
import { describe,it,expect } from 'vitest';
import { zipSync,strToU8 } from 'fflate';
import { syntheticInterfaceTestManifest,syntheticZip } from './navigation-fixture';
import { parsePackageFile,verifyStoredPackage,sha256Hex } from '../lib/package/importer';
import { navigationText } from '../lib/package/navigation-texts';
import { validateManifest } from '../lib/package/schema';
import { checkCompatibility,isScreenReaderText } from '../lib/package/compatibility';
function fixture(){const m=syntheticInterfaceTestManifest();m.schema_version=2;m['audio_mode']='screen_reader';m.compatibility={app_id:'sigabem',min_app_version:'0.23.0',required_features:['screen-reader-text-v1']};for(const i of m.instructions)delete i.audio_id;return m;}
const bytes=(m:unknown)=>strToU8(JSON.stringify(m));
describe('explicit text-only reader contract',()=>{
it('accepts JSON/ZIP without fake voice or media and reverifies stored map',async()=>{const m=fixture();expect(validateManifest(m).ok).toBe(true);const p=await parsePackageFile('reader.json',bytes(m));expect(p.audioVerifiedCount).toBe(0);expect(p.audio).toEqual({});await verifyStoredPackage(p);const z=await parsePackageFile('reader.zip',zipSync({'manifest.json':bytes(m)}));expect(z.audio).toEqual({});await verifyStoredPackage(z)});
it.each(['mode','feature','version'])('rejects missing declaration %s',key=>{const m=fixture();if(key==='mode')delete m['audio_mode'];if(key==='feature')m.compatibility!.required_features=[];if(key==='version')m.compatibility!.min_app_version='0.22.0';expect(checkCompatibility(m).ok).toBe(false)});
it('does not weaken ordinary schema2 voice requirements',()=>{const m=fixture();delete m['audio_mode'];m.compatibility!.required_features=[];expect(checkCompatibility(m).ok).toBe(false)});
it.each(['voice_info','audio_playlists'])('rejects recorded descriptor %s',key=>{const m=fixture();m[key]={};expect(validateManifest(m).ok).toBe(false)});
it('rejects even null recorded reference fields',()=>{const m=fixture();m.instructions[0]!.audio_id=null;expect(validateManifest(m).ok).toBe(false)});
it('rejects a recorded feature claim',()=>{const m=fixture();m.compatibility!.required_features.push('recorded-audio-v1');expect(validateManifest(m).ok).toBe(false)});
it('rejects hidden audio in textual ZIP',async()=>{await expect(parsePackageFile('bad.zip',zipSync({'manifest.json':bytes(fixture()),'hidden.mp3':new Uint8Array([1,2,3])}))).rejects.toThrow(/áudio/)});
it('rejects unexpected stored audio',async()=>{const p=await parsePackageFile('reader.json',bytes(fixture()));p.audio['unexpected']=new Blob(['x']);await expect(verifyStoredPackage(p)).rejects.toThrow(/áudio/)});
it('keeps recorded package parsing unchanged',async()=>{const p=await parsePackageFile('recorded.zip',await syntheticZip());expect(p.audioVerifiedCount).toBe(1);await verifyStoredPackage(p);expect(isScreenReaderText(p.manifest)).toBe(false)});
it('accepts approved textual phase without audio, still rejects draft binding',async()=>{const m=fixture();m.compatibility!.required_features.push('navigation-texts-v1');const text='Texto fictício de preparação revisada.';m.navigation_texts={contract_version:'navigation-texts-v1',schema_version:1,entries:[{id:'phase',revision:1,target_type:'route',target_id:'rehearsal',purpose:'departure_preparation',support_profile:'visual',language:'pt-BR',text,text_hash:await sha256Hex(strToU8(text)),orientation_basis:'synthetic',review_status:'approved',fact_check_status:'not_applicable',conditions:[],evidence_refs:[],source_refs:[],review_notes:[],reviewed_by:'synthetic-test',reviewed_at:'2026-01-01T00:00:00Z'}],bindings:[{route_id:'rehearsal',purpose:'departure_preparation',text_id:'phase'}]};const validation=validateManifest(m);if(!validation.ok)throw Error(validation.errors.join('; '));await parsePackageFile('phase.json',bytes(m));expect(navigationText(m,'rehearsal','departure_preparation')?.text).toBe(text);m.navigation_texts.entries[0]!.review_status='draft';m.navigation_texts.entries[0]!.fact_check_status='unverified';expect(validateManifest(m).ok).toBe(false);expect(navigationText(m,'rehearsal','departure_preparation')).toBeUndefined()});
});
