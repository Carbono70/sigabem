// Read-only consumer contract check. No browser, service or production workspace.
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
const {createRequire}=require('node:module'),{spawnSync}=require('node:child_process');
const app=path.resolve(__dirname,'../frontend-validation');
const ts=createRequire(path.join(app,'package.json'))('typescript');
require.extensions['.ts']=(m,f)=>m._compile(ts.transpileModule(fs.readFileSync(f,'utf8'),{compilerOptions:{module:ts.ModuleKind.CommonJS,target:ts.ScriptTarget.ES2022}}).outputText,f);
const python=path.resolve(__dirname,'../../../../runtime/envs/voz/Scripts/python.exe');
const run=spawnSync(python,['-B','-c',`import json,localities,core
p={'source':{'snapshot':{'pois':[{'id':str(i),'source_id':'final/GRG-FINAL-POI-GRA-NO-0'+str(i),'source_node_id':str(i)} for i in (15,16)]}},'routes':[],'selected_poi_ids':['15','16']}
p['locality_configuration']=localities.iacs_proposal(p)
from test_locality_units import UnitTests
fixture=UnitTests();fixture.setUp();fixture.curated();ru=fixture.p
from test_source_context import ContextTests
context=ContextTests();context.setUp();context.configured();modern=core.make_manifest(context.p,{'voice_info':{}})
print(json.dumps({'extension':localities.navigation_extension(p),'pois':p['source']['snapshot']['pois'],'minimum':core.minimum_app_version(p),'ru':{'extension':localities.navigation_extension(ru),'pois':ru['source']['snapshot']['pois'],'minimum':core.minimum_app_version(ru)},'modern':modern}))`],{cwd:__dirname,encoding:'utf8'});
assert.equal(run.status,0,run.stderr);
const data=JSON.parse(run.stdout),{localityErrors,accessChoices}=require(path.join(app,'src/lib/package/localities.ts'));
assert.deepEqual(localityErrors(data.extension,data.pois),[]);
assert.equal(data.minimum,'0.14.0');
assert.equal(data.extension.localities.length,1);
const choices=accessChoices({locality_navigation:data.extension,pois:data.pois.map(p=>({...p,name:p.id}))},'sigabem:locality:iacs',true);
assert.equal(choices.length,2);assert.equal(choices[0].priority,'primary');assert.equal(choices[1].priority,'secondary');
assert.equal(choices[0].access.availability,'unknown');
assert.equal(choices[0].enabled,true);
console.log('Contrato real do consumidor: IACS, dois acessos, prioridade e disponibilidade preservados.');
const consumer=require(path.join(app,'src/lib/package/localities.ts'));
assert.deepEqual(consumer.localityErrors(data.ru.extension,data.ru.pois),[]);
assert.equal(data.ru.minimum,'0.14.0');
const ruManifest={locality_navigation:data.ru.extension,pois:data.ru.pois};
assert.deepEqual(consumer.topLevelChoices(ruManifest,true).map(l=>l.short_name),['RU']);
assert.deepEqual(consumer.unitChoices(ruManifest,'sigabem:locality:ru',true).map(l=>l.short_name),['Ref1','Ref2']);
assert.equal(consumer.journeyLocalitiesAllowed(ruManifest,'a','b',{originLocality:'sigabem:locality:ru',destinationLocality:'sigabem:locality:ru'}),false);
assert.equal(consumer.journeyLocalitiesAllowed(ruManifest,'a','b',{originLocality:'sigabem:locality:ru:ref1',originParentLocality:'sigabem:locality:ru',destinationLocality:'sigabem:locality:ru:ref2',destinationParentLocality:'sigabem:locality:ru'}),true);
console.log('Contrato real v2: RU → Ref1/Ref2 → acessos, sem chegada genérica ao RU.');
assert.deepEqual(consumer.localityErrors(data.modern.locality_navigation,data.modern.pois),[]);
assert.equal(data.modern.locality_navigation.schema_version,3);
assert.equal(data.modern.compatibility.min_app_version,'0.14.0');
assert.ok(data.modern.compatibility.required_features.includes('locality-roles-v1'));
assert.deepEqual(consumer.topLevelChoices(data.modern,false).map(p=>p.id),['pics','auto']);
assert.deepEqual(consumer.topLevelChoices(data.modern,true).map(p=>p.id),['pics','auto']);
const campus=data.modern.locality_navigation.localities.find(p=>p.id==='campus');
assert.equal(campus.destination_selection,'excluded');assert.equal(campus.origin_selection,'excluded');
assert.equal(consumer.accessAllowed(data.modern,'final/GRG-FINAL-POI-GRA-NO-001',false),false);
assert.equal(consumer.accessAllowed(data.modern,'final/GRG-FINAL-POI-GRA-NO-001',false),false);
assert.equal(consumer.accessAllowed(data.modern,'final/GRG-FINAL-POI-GRA-NO-001',true),false);
console.log('Contrato real v3: mesma lista para origem e destino, Campus fora de ambas.');
