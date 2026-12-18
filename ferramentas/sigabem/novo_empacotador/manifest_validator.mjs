// Read-only bridge to the homologation application's existing pure validator.
// Receives JSON on stdin; never imports a player, producer, encoder or network client.
import {registerHooks} from 'node:module';
import {readFile,realpath} from 'node:fs/promises';
import {realpathSync} from 'node:fs';
import {resolve,relative,sep,isAbsolute} from 'node:path';
import {pathToFileURL,fileURLToPath} from 'node:url';
import {createHash} from 'node:crypto';
const sha=bytes=>createHash('sha256').update(bytes).digest('hex');
const initialBridge=sha(await readFile(fileURLToPath(import.meta.url)));
const root=await realpath(resolve(process.argv[2]));
const prefix=pathToFileURL(root+sep).href;
const sources=new Map();
const localPath=url=>{
 const path=realpathSync(fileURLToPath(url)),rel=relative(root,path);
 if(rel.startsWith('..'+sep)||rel==='..'||isAbsolute(rel)||!rel.endsWith('.ts'))throw Error('Validator dependency outside the pure package modules');
 return path;
};
registerHooks({
 resolve(specifier,context,next){
  if(context.parentURL?.startsWith(prefix)){
   if(!specifier.startsWith('./'))throw Error('Pure validator dependency must be relative');
   const url=new URL(specifier.endsWith('.ts')?specifier:specifier+'.ts',context.parentURL);
   localPath(url);return next(url.href,context);
  }
  return next(specifier,context);
 },
 load(url,context,next){
  if(url.startsWith(prefix)){
   const path=localPath(url),result=next(url,context);
   // Node transforms these same bytes. Include the exact TypeScript sources.
   sources.set(path,result.source);
   return result;
  }
  return next(url,context);
 }
});
const {validateManifest,inspectManifest,manifestDiagnosticStages}=await import(pathToFileURL(resolve(root,'schema.ts')).href);
const {APP_VERSION}=await import(pathToFileURL(resolve(root,'compatibility.ts')).href);
const before=[];
for(const [path,source] of sources){
 const bytes=await readFile(path);
 if(sha(bytes)!==sha(source))throw Error('Validator source changed while loading');
 before.push({path:relative(root,path).split(sep).join('/'),sha256:sha(bytes)});
}
before.sort((a,b)=>a.path.localeCompare(b.path,'en'));
let chunks=[],length=0;
for await(const chunk of process.stdin){length+=chunk.length;if(length>128*1024*1024)throw Error('Manifest exceeds local 128 MiB limit');chunks.push(chunk)}
const input=Buffer.concat(chunks);
const manifest=JSON.parse(input.toString('utf8'));
const result=validateManifest(manifest);
const inspection=inspectManifest(manifest);
if(result.ok!==inspection.valid)throw Error("Diagnostic disagrees with import validator");
for(const row of before){if(sha(await readFile(resolve(root,row.path)))!==row.sha256)throw Error('Validator source changed during validation')}
const bridgeSha=sha(await readFile(fileURLToPath(import.meta.url)));
if(bridgeSha!==initialBridge)throw Error('Validator bridge changed during validation');
process.stdout.write(JSON.stringify({format:'sigabem.manifest-validator-result/1',app_version:APP_VERSION,
 node_version:process.version,manifest_sha256:sha(input),validator_files:before,bridge_sha256:bridgeSha,
 valid:result.ok,errors:result.ok?[]:result.errors,inspection_errors:inspection.errors,structure_check_ran:inspection.structure_check_ran,stages:manifestDiagnosticStages(manifest)}));
