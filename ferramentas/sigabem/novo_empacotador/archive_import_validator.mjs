// Exact archive validation through the application's existing importer.
// This does not create, encode, transform or play any recording.
import {registerHooks} from 'node:module';
import {readFile,realpath} from 'node:fs/promises';
import {realpathSync} from 'node:fs';
import {resolve,relative,sep,isAbsolute} from 'node:path';
import {pathToFileURL,fileURLToPath} from 'node:url';
import {createHash} from 'node:crypto';
const sha=data=>createHash('sha256').update(data).digest('hex');
const root=await realpath(resolve(process.argv[2]));const prefix=pathToFileURL(root+sep).href;
const dependencyRoot=await realpath(resolve(root,'../../node_modules/fflate'));const dependencyPrefix=pathToFileURL(dependencyRoot+sep).href;const externalLoaded=new Map();
const initialBridge=sha(await readFile(fileURLToPath(import.meta.url)));const loaded=new Map();
function sourcePath(url){const path=realpathSync(fileURLToPath(url)),rel=relative(root,path).split(sep).join('/');
 if(isAbsolute(rel)||rel.startsWith('../')||!(rel.startsWith('package/')&&rel.endsWith('.ts')||rel==='review/scheme.ts'||rel==='navigation.ts'))throw Error('Importer dependency outside allowed pure modules');return path;}
registerHooks({resolve(specifier,context,next){
 if(context.parentURL?.startsWith(prefix)){
  if(specifier==='fflate'){const result=next(specifier,context);if(!result.url.startsWith(dependencyPrefix))throw Error('Unexpected fflate module');return result;}
  if(!specifier.startsWith('.'))throw Error('Unexpected importer dependency');
  const url=new URL(specifier.endsWith('.ts')?specifier:specifier+'.ts',context.parentURL);sourcePath(url);return next(url.href,context);
 }return next(specifier,context);
},load(url,context,next){const result=next(url,context);if(url.startsWith(prefix)){const path=sourcePath(url);loaded.set(path,result.source)}else if(url.startsWith(dependencyPrefix)){externalLoaded.set(fileURLToPath(url),result.source)}return result;}});
const {parsePackageFile}=await import(pathToFileURL(resolve(root,'package/importer.ts')).href);
const {APP_VERSION}=await import(pathToFileURL(resolve(root,'package/compatibility.ts')).href);
let chunks=[],size=0;for await(const chunk of process.stdin){size+=chunk.length;if(size>50*1024*1024)throw Error('Archive above 50 MiB local transport limit');chunks.push(chunk)}
const data=Buffer.concat(chunks);let result;
try{const parsed=await parsePackageFile('candidate.zip',new Uint8Array(data));result={accepted:true,audio_verified_count:parsed.audioVerifiedCount,manifest:parsed.manifest,media_error:parsed.mediaError??null,errors:[]}}
catch(error){result={accepted:false,manifest:null,media_error:null,errors:Array.isArray(error.errors)?error.errors:[String(error.message||error)]}}
if(process.argv[3]==='navigation'&&result.accepted){
 const nav=await import(pathToFileURL(resolve(root,'navigation.ts')).href);
 const loc=await import(pathToFileURL(resolve(root,'package/localities.ts')).href);
 const manifest=result.manifest,rows=[];
 for(const route of manifest.routes){
  const trace={route_id:route.id,segment_ids:route.segment_ids,section_ids:route.section_ids,status:'passed',checks:[],errors:[]};
  try{
   const request=route.source_request??{};
   const places={};
   for(const [side,poi,destination] of [['origin',route.origin,false],['destination',route.destination,true]]){
    const id=request[side+'_locality_id'];
    // Source requests are provenance. Match the app's POI fallback when no
    // operational locality contract was projected; never invent its parents.
    if(id&&manifest.locality_navigation){places[side+'Locality']=id;
     const parents=(manifest.locality_navigation?.unit_groups??[]).filter(g=>g.unit_ids.includes(id)).map(g=>g.locality_id);
     if(!loc.localityContextAllowed(manifest,poi,destination,id)){
      const valid=parents.filter(p=>loc.localityContextAllowed(manifest,poi,destination,id,p));
      if(valid.length!==1)throw Error('Ambiguous or missing native parent locality');places[side+'ParentLocality']=valid[0];
     }
    }
   }
   const purpose=manifest.publication_status==='interface_test'?'interface_test':'guidance';
   const steps=nav.getRouteSteps(manifest,route),groups=nav.getRouteGroups(manifest,route);
   if(!groups.length||groups.length!==route.section_ids.length)throw Error('Incomplete section coverage');
   let session=nav.startSession(manifest,route.id,null,purpose,'trecho',places);
   const initial=JSON.stringify(session),consulted=nav.consultNext(session,steps.length,groups);
   if(consulted.confirmedIndex!==session.confirmedIndex||consulted.arrived)throw Error('Consultation changed physical progress');
   trace.checks.push({code:'consultation_preserves_progress',passed:true});
   let count=0;
   for(;;){const index=nav.nextConfirmableIndex(session,steps,groups);if(index<0)break;
    if(++count>steps.length)throw Error('Checkpoint loop');
    for(const event of session.transitionRequirements??[]){
     if(event.instructionIndex<=index&&!session.confirmedTransitionIds.includes(event.id)){
      const before=session;session=nav.confirmGuidanceTransition(session,event.id,steps,groups);
      if(session===before||session.confirmedIndex!==before.confirmedIndex)throw Error('Transition acknowledgement failed');
     }
    }
    const next=nav.confirmSectionEnd(session,steps,groups);if(next.confirmedIndex!==index||next.arrived)throw Error('Checkpoint did not advance exactly once');session=next;
    const resumed=nav.resume(JSON.parse(JSON.stringify({...session,paused:true})),manifest);if(!resumed.ok||resumed.session.confirmedIndex!==index)throw Error('Exact-version resume failed');session=resumed.session;
    trace.checks.push({code:'checkpoint_and_resume',instruction_id:steps[index].id,section_id:steps[index].section_id,confirmed_index:index,passed:true});
   }
   if(count!==groups.length)throw Error('Some sections have no executable checkpoint');
   const foreign=nav.resume(session,{...manifest,package_version:manifest.package_version+'-different'});if(foreign.ok)throw Error('Different package version resumed');
   session=purpose==='interface_test'?nav.completeInterfaceTest(session,steps,groups):nav.arrive(session);
   if(!session.arrived||!nav.finalizeSession(session).finalized)throw Error('Explicit completion failed');
   trace.checks.push({code:'explicit_completion_and_version_pin',passed:true});trace.initial_session=JSON.parse(initial);trace.final_session={...session};delete trace.initial_session.id;delete trace.final_session.id;
  }catch(error){trace.status='failed';trace.errors.push(String(error.message||error))}
  rows.push(trace);
 }
 result.navigation={format:'sigabem.archive-navigation-check/1',routes:rows,complete:rows.length===manifest.routes.length&&rows.length>0,passed:rows.length>0&&rows.every(r=>r.status==='passed'),simulated_confirmations:true,physical_safety_certified:false,recordings_played:false};
}
const files=[];for(const [path,source] of loaded){const bytes=await readFile(path);if(sha(bytes)!==sha(source))throw Error('Importer changed while validating');files.push({path:relative(root,path).split(sep).join('/'),sha256:sha(bytes)})}files.sort((a,b)=>a.path.localeCompare(b.path,'en'));
const dependencies=[];for(const [path,source] of externalLoaded){const bytes=await readFile(path);if(sha(bytes)!==sha(source))throw Error('fflate changed during validation');dependencies.push({name:'fflate',path:relative(dependencyRoot,path).split(sep).join('/'),sha256:sha(bytes)})}
const bridge=sha(await readFile(fileURLToPath(import.meta.url)));if(bridge!==initialBridge)throw Error('Importer bridge changed');
process.stdout.write(JSON.stringify({format:'sigabem.archive-import-check/1',archive_sha256:sha(data),archive_bytes:data.length,app_version:APP_VERSION,node_version:process.version,dependencies,bridge_sha256:bridge,validator_files:files,...result}));
