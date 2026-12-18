import { describe,it,expect,beforeAll,vi } from 'vitest';
import { webcrypto } from 'node:crypto';
import 'fake-indexeddb/auto';
import fixture from './fixtures/candidate-preview-synthetic.json';
import { parseCandidatePreview,previewSha } from '../lib/package/candidate-preview';
import { commitCandidatePreview,loadCandidatePreviewRaw } from '../lib/package/candidate-preview-store';
const fresh=()=>JSON.parse(JSON.stringify(fixture));
beforeAll(()=>vi.stubGlobal('crypto',webcrypto));
async function rewrite(outer:any,role:string,change:(value:any)=>void){const a=outer.artifacts.find((a:any)=>a.role===role);const value=JSON.parse(a.json);change(value);a.json=JSON.stringify(value);a.sha256=await previewSha(a.json);
 if(role==='candidate')await rewrite(outer,'action_plan',p=>{p.candidate_sha256=a.sha256});
 if(role==='candidate'||role==='action_plan'){const candidate=outer.artifacts.find((a:any)=>a.role==='candidate'),plan=outer.artifacts.find((a:any)=>a.role==='action_plan');await rewrite(outer,'narrative',n=>{n.candidate_sha256=candidate.sha256;n.action_plan_sha256=plan.sha256})}}
describe('new packager homologation consumer',()=>{
 it('accepts the exact synthetic export from the Python producer, preserving decimal bytes',async()=>{const before=JSON.stringify(fixture);const p=await parseCandidatePreview(before);expect(p.candidate["package"].map.revision).toBe(1);expect(fixture.artifacts[0]!.json).toContain('80.0');expect(JSON.stringify(fixture)).toBe(before);expect(p.narrative["routes"][0].events.some((e:any)=>e.kind==='checkpoint_reference')).toBe(true)});
 it('checks original strings, never a JavaScript reserialization',async()=>{const f=fresh();f.artifacts[0].json=JSON.stringify(JSON.parse(f.artifacts[0].json));await expect(parseCandidatePreview(JSON.stringify(f))).rejects.toThrow(/hash/)});
 it('rejects repeated roles, missing artifacts and wrong target',async()=>{for(const kind of ['role','missing','target']){const f=fresh();if(kind==='role')f.artifacts[3]=f.artifacts[0];else if(kind==='missing')f.artifacts.pop();else f.target='production';await expect(parseCandidatePreview(JSON.stringify(f))).rejects.toThrow()}});
 it('rejects a plan from another candidate even when its bytes are hashed correctly',async()=>{const f=fresh();await rewrite(f,'action_plan',p=>{p.candidate_sha256='a'.repeat(64)});await expect(parseCandidatePreview(JSON.stringify(f))).rejects.toThrow(/fontes diferentes/)});
 it('rejects falsely approved drafts',async()=>{const f=fresh();await rewrite(f,'narrative',n=>{n.approval.field='approved'});await expect(parseCandidatePreview(JSON.stringify(f))).rejects.toThrow(/aprovado/)});
 it('rejects duplicate action coverage in narrative',async()=>{const f=fresh();await rewrite(f,'narrative',n=>{const route=n.routes[0],e=route.events.find((e:any)=>e.action_ids.length);const duplicate={...e,id:'duplicate',index:route.events.length+1};route.events.push(duplicate)});await expect(parseCandidatePreview(JSON.stringify(f))).rejects.toThrow(/ação duplicada/)});
 it('rejects cross-section narrative events',async()=>{const f=fresh();await rewrite(f,'narrative',n=>{const e=n.routes[0].events.find((e:any)=>e.action_ids.length);e.section_id='orphan'});await expect(parseCandidatePreview(JSON.stringify(f))).rejects.toThrow(/trecho/)});
 it('rejects arrival prose placed before the last checkpoint',async()=>{const f=fresh();await rewrite(f,'narrative',n=>{const e=n.routes[0].events.find((e:any)=>e.kind==='checkpoint_reference');e.stage='before_route'});await expect(parseCandidatePreview(JSON.stringify(f))).rejects.toThrow(/fase errada/)});
 it('rejects disconnected native paths',async()=>{const f=fresh();await rewrite(f,'map_view',m=>{m.segments.find((s:any)=>s.id==='e1').nodeA='unknown'});await expect(parseCandidatePreview(JSON.stringify(f))).rejects.toThrow(/conexão nativa/)});
 it('rejects altered event text even with a valid narrative artifact hash',async()=>{const f=fresh();await rewrite(f,'narrative',n=>{n.routes[0].events.find((e:any)=>e.text).text='Adulterado'});await expect(parseCandidatePreview(JSON.stringify(f))).rejects.toThrow(/hash do texto/)});
 it('persists in its own database and invalid imports preserve the earlier inspection',async()=>{const raw=JSON.stringify(fixture);await commitCandidatePreview(raw);expect(await loadCandidatePreviewRaw()).toBe(raw);await expect(commitCandidatePreview('{}')).rejects.toThrow();expect(await loadCandidatePreviewRaw()).toBe(raw)});
 it('holds a mutation lock through validation and persistence',async()=>{let finish!:()=>void;const pending=new Promise<void>(resolve=>{finish=resolve});let entered!:()=>void;const started=new Promise<void>(resolve=>{entered=resolve});const first=commitCandidatePreview(JSON.stringify(fixture),async()=>{entered();await pending});await started;await expect(commitCandidatePreview(JSON.stringify(fixture))).rejects.toThrow(/Aguarde/);finish();await first});
});
