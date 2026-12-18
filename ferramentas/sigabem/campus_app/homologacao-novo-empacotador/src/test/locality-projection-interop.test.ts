import {readFileSync} from 'node:fs';
import {it,expect} from 'vitest';
import {syntheticManifest} from './navigation-fixture';
import {localityErrors,topLevelChoices,accessChoices,journeyLocalitiesAllowed} from '../lib/package/localities';
import {validateManifest} from '../lib/package/schema';
import {parsePackageFile} from '../lib/package/importer';

function fixture(){
 const raw=JSON.parse(readFileSync('src/test/fixtures/locality-projection-v1.json','utf8'));
 const m=syntheticManifest();m.pois=raw.pois;m.routes=[];m.sections=[];m.instructions=[];
 m.locality_navigation=raw.ready.contract;
 m.compatibility={app_id:'sigabem',min_app_version:raw.ready.min_app_version,required_features:raw.ready.required_features};
 return {raw,m};
}
it('accepts exact Python locality projection in the real schema and importer',async()=>{
 const {raw,m}=fixture();expect(raw.synthetic_only).toBe(true);expect(raw.ready.status).toBe('ready');
 expect(localityErrors(m.locality_navigation,m.pois)).toEqual([]);expect(validateManifest(m)).toMatchObject({ok:true});
 const parsed=await parsePackageFile('synthetic-localities.json',new TextEncoder().encode(JSON.stringify(m)));
 expect(parsed.manifest.locality_navigation).toEqual(raw.ready.contract);
});
it('offers only explicitly selected units and keeps the excluded ancestor as support',()=>{
 const {m}=fixture();expect(topLevelChoices(m,true).map(l=>l.id).sort()).toEqual(['other','unit1']);
 expect(topLevelChoices(m,false).map(l=>l.id).sort()).toEqual(['other','unit1']);
 expect(m.locality_navigation!.localities.map(l=>l.id)).not.toContain('unit2');
 expect(m.locality_navigation!.unit_groups![0]!.allow_parent_access).toBe(false);
});
it('keeps exact shared-door service and rejects a locality served by another door',()=>{
 const {m}=fixture();expect(accessChoices(m,'unit1',true).filter(a=>a.enabled).map(a=>a.poi_id)).toEqual(['access']);
 expect(journeyLocalitiesAllowed(m,'access','target',{originLocality:'unit1',destinationLocality:'other'})).toBe(true);
 expect(journeyLocalitiesAllowed(m,'target','access',{originLocality:'unit1',destinationLocality:'other'})).toBe(false);
});
it('does not make the unknown permission of a blocked draft pass the importer',async()=>{
 const {raw,m}=fixture();expect(raw.blocked.status).toBe('blocked');m.locality_navigation=raw.blocked.contract;
 expect(validateManifest(m).ok).toBe(false);
 await expect(parsePackageFile('blocked.json',new TextEncoder().encode(JSON.stringify(m)))).rejects.toThrow(/locality_navigation/);
});
