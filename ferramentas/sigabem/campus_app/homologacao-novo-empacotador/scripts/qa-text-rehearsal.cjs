// Read-only check against the exact private ZIP, not a fixture or approval.
const fs=require('node:fs'),path=require('node:path'),ts=require('typescript'),assert=require('node:assert/strict'),crypto=require('node:crypto');
require.extensions['.ts']=(mod,file)=>mod._compile(ts.transpileModule(fs.readFileSync(file,'utf8'),{compilerOptions:{module:ts.ModuleKind.CommonJS,target:ts.ScriptTarget.ES2022}}).outputText,file);
const nav=require('../src/lib/navigation.ts'),texts=require('../src/lib/package/navigation-texts.ts'),{parsePackageFile}=require('../src/lib/package/importer.ts');
(async()=>{
 const filename=path.resolve(process.argv[2]),bytes=fs.readFileSync(filename),pkg=await parsePackageFile(path.basename(filename),new Uint8Array(bytes));
 const m=pkg.manifest,r=m.routes.find(r=>r.id==='route-fccb9d8711ebeb05e3e7a914');assert(r,'A–F exact route missing');
 const before=JSON.stringify(r),phasesBefore=JSON.stringify(m.navigation_texts),test=nav.interfaceTestability(m,r),guidance=nav.startability(m,r);
 assert(test.ok,test.reasons.join('; '));assert(!guidance.ok);assert.equal(texts.navigationText(m,r.id,'departure_preparation'),undefined);
 const preparation=texts.rehearsalNavigationText(m,r.id,'departure_preparation');assert(preparation?.text.includes('duas portas'));
 const steps=nav.getRouteSteps(m,r),groups=nav.getRouteGroups(m,r);assert.equal(groups.length,7);
 let session=nav.startSession(m,r.id,null,'interface_test','trecho');
 const progress=[];
 for(const group of groups){const previous=session.confirmedIndex;session=nav.confirmSectionEnd(session,steps,groups);assert(session.confirmedIndex>previous);progress.push({section:group.id,confirmedIndex:session.confirmedIndex});}
 session=nav.completeInterfaceTest(session,steps,groups);assert(session.arrived);
 assert.equal(before,JSON.stringify(r));assert.equal(phasesBefore,JSON.stringify(m.navigation_texts));assert.equal(nav.distanceLabel(r),'aproximadamente 310 metros');
 const report={checked_at:new Date().toISOString(),app_version:require('../src/lib/package/compatibility.ts').APP_VERSION,zip:filename,zip_sha256:crypto.createHash('sha256').update(bytes).digest('hex'),imported_routes:m.routes.length,route_id:r.id,preparation_text:preparation.text,sections:groups.length,progress,simulation_completed:session.arrived,guidance_blocked:!guidance.ok,guidance_reasons:guidance.reasons,display_distance:nav.distanceLabel(r),manifest_unchanged:true,audio_files:Object.keys(pkg.audio).length};
 fs.mkdirSync('qa',{recursive:true});fs.writeFileSync('qa/text-rehearsal-real.json',JSON.stringify(report,null,2));console.log(JSON.stringify({...report,preparation_text:'present (see report)',progress:progress.length}));
})().catch(e=>{console.error(e);process.exitCode=1});
