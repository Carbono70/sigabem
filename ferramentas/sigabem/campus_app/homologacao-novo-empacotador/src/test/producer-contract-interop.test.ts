import {readFileSync} from 'node:fs';
import {describe,it,expect} from 'vitest';
import {syntheticManifest} from './navigation-fixture';
import {validateManifest} from '../lib/package/schema';
import {evaluateRouteChoices,DEFAULT_ROUTE_PREFERENCES} from '../lib/route-preferences';

describe('actual Python producer metadata consumed by the TypeScript app',()=>{
 it('preserves the original recommendation even when an alternative is physically shorter',()=>{
  const fixture=JSON.parse(readFileSync('src/test/fixtures/producer-contract-v1.json','utf8'));
  expect(fixture.synthetic_only).toBe(true);
  const m=syntheticManifest(),base=m.routes[0]!;
  m.pois=fixture.pois;m.segments=fixture.segments;m.routes=fixture.routes.map((r:object)=>({...base,...r}));
  m.audio=[{id:'a1',path:'audio/synthetic.wav',sha256:'0'.repeat(64),text_hash:'0'.repeat(64)}];
  m.compatibility={app_id:'sigabem',min_app_version:fixture.plan.min_app_version,required_features:['producer-route-ranking-v1']};
  m.producer_route_ranking=fixture.plan.producer_route_ranking;
  expect(validateManifest(m)).toMatchObject({ok:true});
  const result=evaluateRouteChoices(m,m.routes,DEFAULT_ROUTE_PREFERENCES);
  expect(result.compatible[0]!.route.id).toBe(fixture.plan.producer_route_ranking.entries[0].route_id);
  expect(result.compatible[0]!.route.distance_m).toBeGreaterThan(Math.min(...m.routes.map(r=>r.distance_m!)));
  expect(fixture.plan.operational).toBe(false);expect(fixture.plan.approval_granted).toBe(false);
 });
});
