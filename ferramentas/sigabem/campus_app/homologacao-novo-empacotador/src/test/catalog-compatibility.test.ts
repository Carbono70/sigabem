import { expect,it } from 'vitest';
import { catalogCompatibility,sortCatalog } from '../lib/package/catalog-compatibility';
import { checkCompatibility,APP_VERSION } from '../lib/package/compatibility';
import { validatePrivateCatalog } from '../lib/package/catalog-v2';
import type { MapRelease } from '../lib/package/repository';
const c={app_id:'sigabem',min_app_version:'0.10.0',required_features:['mp3-audio-v1']};
const r=(id:string,date:unknown,seq=1):MapRelease=>({package_id:id,package_version:'1',release_sequence:seq,url:'https://fixture.test/a.zip',sha256:'a'.repeat(64),bytes:1,map_name:id,publication_status:'draft',description:'',created_at:date,object_path:`packages/${id}/a.zip`});
it('sorts by server publication DESC, invalid dates last and deterministic ties, never cross-map sequences',()=>{expect(sortCatalog([r('z','invalid',500),r('c','2026-02-01T00:00:00Z',900),r('b','2026-03-01T00:00:00Z',1),r('a','2026-03-01T00:00:00Z',2),r('d','2026-02-30'),r('y',null)]).map(x=>x.package_id)).toEqual(['a','b','c','d','y','z']);});
it('legacy null/absent/malformed declaration stays unknown without crashing catalog',()=>{for(const metadata of [{},{manifest_schema_version:null,compatibility:null},{manifest_schema_version:2,compatibility:'bad'},{manifest_schema_version:1,compatibility:[] }]){const raw={...r('a',null),...metadata};expect(catalogCompatibility(raw).state).toBe('unknown');expect(validatePrivateCatalog([raw],'https://fixture.test','private').maps).toHaveLength(1);}});
it('same importer rules for app_id/schema/min/max/features, not map version',()=>{for(const compatibility of [c,{...c,app_id:'other'},{...c,min_app_version:'0.17.0'},{...c,max_app_version:'0.10.0'},{...c,required_features:['unknown']}]){const declared=catalogCompatibility({manifest_schema_version:1,compatibility});expect(declared.state).toBe(checkCompatibility({schema_version:1,compatibility}).ok?'compatible':'incompatible');}expect(APP_VERSION).toBe('0.24.0');expect(catalogCompatibility({manifest_schema_version:3,compatibility:c}).state).toBe('incompatible');expect(catalogCompatibility({manifest_schema_version:1,compatibility:null}).state).toBe('compatible');});

