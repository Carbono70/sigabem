import { beforeAll, describe, expect, it, vi } from 'vitest';
import { webcrypto } from 'node:crypto';
import fixture from './fixtures/candidate-presentation-synthetic.json';
import { parseCandidatePreview, previewSha } from '../lib/package/candidate-preview';

beforeAll(() => vi.stubGlobal('crypto', webcrypto));
const fresh = () => JSON.parse(JSON.stringify(fixture));
async function changeStory(outer: any, change: (story: any) => void) {
  const artifact = outer.artifacts.find((a: any) => a.role === 'narrative');
  const story = JSON.parse(artifact.json); change(story);
  artifact.json = JSON.stringify(story); artifact.sha256 = await previewSha(artifact.json);
}
describe('route presentation from the new producer', () => {
  it('imports the exact Python export with real distance and effective sections', async () => {
    const raw = JSON.stringify(fixture), parsed = await parseCandidatePreview(raw);
    const summary = parsed.narrative["routes"][0].events[0];
    expect(summary.kind).toBe('route_presentation');
    expect(summary.text).toContain('2 trechos');
    expect(summary.evidence.real_length_m).toBe(parsed.candidate["package"].pairs[0].routes[0].distance_m);
    expect(JSON.stringify(fixture)).toBe(raw);
  });
  it.each(['distance', 'count', 'sections', 'settings', 'missing', 'duplicate', 'order', 'method', 'actions', 'stage'])('rejects an inconsistent summary: %s', async kind => {
    const outer = fresh();
    await changeStory(outer, story => {
      const events = story.routes[0].events, summary = events[0];
      if (kind === 'distance') summary.evidence.real_length_m += 1;
      else if (kind === 'count') summary.evidence.effective_section_count += 1;
      else if (kind === 'sections') summary.evidence.section_ids.reverse();
      else if (kind === 'settings') summary.evidence.settings.distance_rounding_m = 5;
      else if (kind === 'missing') events.shift();
      else if (kind === 'duplicate') events.push({ ...summary, id: 'duplicate-summary' });
      else if (kind === 'order') events.push(events.shift());
      else if (kind === 'method') story.method_version = 'narrative/1';
      else if (kind === 'actions') summary.action_ids = ['invented'];
      else summary.stage = 'section_movement';
    });
    await expect(parseCandidatePreview(JSON.stringify(outer))).rejects.toThrow();
  });
});
