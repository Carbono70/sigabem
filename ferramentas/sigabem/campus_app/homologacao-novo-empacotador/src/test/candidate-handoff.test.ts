import { beforeAll, describe, expect, it, vi } from 'vitest';
import { webcrypto } from 'node:crypto';
import { readFileSync } from 'node:fs';
import 'fake-indexeddb/auto';
import { commitCandidatePreview, loadCandidatePreviewRaw } from '../lib/package/candidate-preview-store';
import fixture from './fixtures/candidate-handoff-synthetic.json';
import { parseCandidatePreview, previewSha } from '../lib/package/candidate-preview';
beforeAll(() => vi.stubGlobal('crypto', webcrypto));
const fresh = () => JSON.parse(JSON.stringify(fixture));
async function rewrite(outer: any, role: string, change: (value: any) => void) {
 const a = outer.artifacts.find((a: any) => a.role === role), value = JSON.parse(a.json); change(value);
 a.json = JSON.stringify(value); a.sha256 = await previewSha(a.json);
 if (role === 'candidate') await rewrite(outer, 'action_plan', p => { p.candidate_sha256 = a.sha256; });
 if (role === 'candidate' || role === 'action_plan') {
  const c = outer.artifacts.find((a: any) => a.role === 'candidate'), p = outer.artifacts.find((a: any) => a.role === 'action_plan');
  await rewrite(outer, 'narrative', n => { n.candidate_sha256 = c.sha256; n.action_plan_sha256 = p.sha256; });
 }
}
describe('source-pinned departure handoff in inspection consumer', () => {
 it('accepts the exact Python export, retaining the initial segment with unique preparation coverage', async () => {
  const raw = JSON.stringify(fixture), p = await parseCandidatePreview(raw), b = p.narrative.departure_handoffs[0];
  const events = p.narrative.routes[0].events, covered = events.filter((e: any) => e.action_ids.includes(b.covered_action_ids[0]));
  expect(covered).toHaveLength(1); expect(covered[0].kind).toBe('native_text');
  expect(p.candidate.package.pairs[0].routes[0].oriented_segments[0]).toEqual(b.incoming_oriented_segment);
  expect(JSON.stringify(fixture)).toBe(raw); expect(p.narrative.operational).toBe(false);
 });
 it.each(['hash','revision','departure','node','direction','prefix','duplicate','approval','method','missing'])('rejects a rehashed but invalid binding: %s', async kind => {
  const f = fresh(); await rewrite(f, 'narrative', n => {
   const b = n.departure_handoffs[0];
   if (kind === 'hash') b.text_hash = 'a'.repeat(64);
   else if (kind === 'revision') b.text_revision++;
   else if (kind === 'departure') b.departure_token = 'a'.repeat(64);
   else if (kind === 'node') b.convergence_node_id = 'other';
   else if (kind === 'direction') b.incoming_oriented_segment.direction = 'reverse';
   else if (kind === 'prefix') b.covered_action_ids = [];
   else if (kind === 'duplicate') n.departure_handoffs.push(b);
   else if (kind === 'approval') b.physical_approval_granted = true;
   else if (kind === 'method') n.method_version = 'narrative/3';
   else delete n.departure_handoffs;
  }); await expect(parseCandidatePreview(JSON.stringify(f))).rejects.toThrow();
 });
 it.each(['native','text','duplicate','turn','geometry','pending','initial'])('rejects forged coverage even after hashes are recalculated: %s', async kind => {
  const f = fresh(); await rewrite(f, 'narrative', n => {
   const route = n.routes[0], b = n.departure_handoffs[0], e = route.events.find((e: any) => e.action_ids.includes(b.covered_action_ids[0]));
   const t = route.events.find((e: any) => e.kind === 'distance_anchored_turn');
   if (kind === 'native') delete e.evidence.departure_handoff;
   else if (kind === 'text') e.evidence.entity_id = 'other';
   else if (kind === 'duplicate') route.events.push({...e, id:'duplicate', index:route.events.length+1});
   else if (kind === 'turn') t.evidence.clip.expression = 'template:turn_after_distance';
   else if (kind === 'geometry') t.evidence.geometry.angle_degrees += 10;
   else if (kind === 'pending') route.pending = [];
   else route.events.push({id:'initial', index:route.events.length+1, kind:'initial_orientation_pending', text:null, text_sha256:null, section_id:null, action_ids:[], stage:'before_route', operational:false, status:'requires_review', evidence:{}});
  }); await expect(parseCandidatePreview(JSON.stringify(f))).rejects.toThrow();
 });
 it.each(['warning','composite','approval','role','slot','unknown_method'])('rejects a conflicting source plan: %s', async kind => {
  const f = fresh();
  if (kind === 'unknown_method') await rewrite(f, 'narrative', n => { n.method_version = 'narrative/99'; });
  else await rewrite(f, 'action_plan', p => {
   const s = p.routes[0].sections[0];
   if (kind === 'warning') s.warning_clips.push({event:{offset:0}});
   else if (kind === 'composite') s.action_clips.push({action_ids:[s.actions[0].id]});
   else if (kind === 'role') p.routes[0].native_texts.inventory.find((t: any) => t.selected && t.purpose === 'exit_guidance').role = 'destination';
   else if (kind === 'slot') p.routes[0].native_texts.slots.find((s: any) => s.scope === 'access' && s.purpose === 'exit_guidance').target_id = 'other';
   else p.routes[0].native_texts.inventory.find((t: any) => t.selected && t.purpose === 'exit_guidance').record.fact_check_status = 'unverified';
  }); await expect(parseCandidatePreview(JSON.stringify(f))).rejects.toThrow();
 });
 it('keeps the previous inspection when a source-pinned handoff fails import validation', async () => {
  const raw = JSON.stringify(fixture); await commitCandidatePreview(raw);
  const f = fresh(); await rewrite(f, 'narrative', n => { n.departure_handoffs[0].convergence_node_id = 'other'; });
  await expect(commitCandidatePreview(JSON.stringify(f))).rejects.toThrow();
  expect(await loadCandidatePreviewRaw()).toBe(raw);
 });
 it.skipIf(!process.env.SIGABEM_REAL_HANDOFF_PREVIEW)('validates the supplied real-map preview through the same parser', async () => {
  const raw = readFileSync(process.env.SIGABEM_REAL_HANDOFF_PREVIEW!, 'utf8'), p = await parseCandidatePreview(raw);
  expect(p.narrative.departure_handoffs).toHaveLength(4); expect(p.narrative.routes).toHaveLength(24);
  expect(p.candidate.package.map.revision).toBe(3894); expect(p.narrative.operational).toBe(false);
 });
});
