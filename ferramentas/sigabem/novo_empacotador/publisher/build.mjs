import {resolve,dirname} from 'node:path';
import {fileURLToPath,pathToFileURL} from 'node:url';
import {readFile,writeFile} from 'node:fs/promises';
import {createHash} from 'node:crypto';
const folder=dirname(fileURLToPath(import.meta.url)),app=resolve(folder,'../../campus_app/homologacao-novo-empacotador');
const {build}=await import(pathToFileURL(resolve(app,'node_modules/vite/dist/node/index.js')).href);
const sha=b=>createHash('sha256').update(b).digest('hex');const sources=new Map();
await build({configFile:false,root:folder,logLevel:'warn',resolve:{alias:{'@supabase/supabase-js':resolve(app,'node_modules/@supabase/supabase-js')}},plugins:[
 {name:'separate-repository-config',enforce:'pre',resolveId(source,importer){if(source==='./repository-config'&&importer?.startsWith(resolve(app,'src/lib')))return resolve(folder,'production-config.ts')}},
 {name:'publisher-source-inventory',enforce:'pre',async transform(code,id){if(id.endsWith('.ts')&&!id.includes('node_modules'))sources.set(id,sha(await readFile(id)))}}
],build:{outDir:resolve(folder,'../web/publisher'),emptyOutDir:false,minify:true,sourcemap:false,lib:{entry:resolve(folder,'entry.ts'),formats:['es'],fileName:()=> 'publisher.js'}}});
const inventory=[];for(const [path,hash] of sources){const bytes=await readFile(path);if(sha(bytes)!==hash)throw Error('Publisher source changed while building');inventory.push({path,sha256:hash})}
inventory.sort((a,b)=>a.path.localeCompare(b.path));
const artifact=resolve(folder,'../web/publisher/publisher.js');await writeFile(resolve(folder,'../web/publisher/build.json'),JSON.stringify({format:'sigabem.publisher-build/1',artifact_sha256:sha(await readFile(artifact)),sources:inventory},null,2));
process.stdout.write('Separate publisher built from existing importer/upload protocol.\n');
