// Executes the existing application importer without editing or building the app.
const fs = require('node:fs'), path = require('node:path'), crypto = require('node:crypto');
const {createRequire} = require('node:module');
const app = path.resolve(__dirname,'../frontend-validation');
const appRequire = createRequire(path.join(app,'package.json'));
const ts = appRequire('typescript');
const hashes = {};
require.extensions['.ts'] = (mod, filename) => {
  const source=fs.readFileSync(filename,'utf8');
  hashes[path.relative(app,filename).replaceAll('\\','/')]=crypto.createHash('sha256').update(source).digest('hex');
  const code=ts.transpileModule(source,{compilerOptions:{module:ts.ModuleKind.CommonJS,target:ts.ScriptTarget.ES2022}}).outputText;
  mod._compile(code,filename);
};
(async()=>{
  const {parsePackageFile}=require(path.join(app,'src/lib/package/importer.ts'));
  const file=process.argv[2]; const result=await parsePackageFile(path.basename(file),new Uint8Array(fs.readFileSync(file)));
  if(result.manifest.review_resources && (!result.review || result.reviewError)) throw Error((result.reviewError||'Recursos de revisão não foram carregados.')+(/(?:ramp|alert_surface) deve ser booleano/.test(result.reviewError||'')?' Incompatibilidade do app: alert_surface não é obrigatório em segmentos; piso_tatil descreve o caminho, não blocos pontuais de alerta. O consumidor precisa aceitar alert_surface ausente e rampa não informada. Não preencha o mapa por suposição.':''));
  process.stdout.write(JSON.stringify({ok:true,review_schemes:result.review?.index.schemes.length||0,...(process.argv.includes('--manifest')?{manifest:result.manifest}:{}),verified_audio:result.audioVerifiedCount,contract_files:hashes}));
})().catch(e=>{process.stderr.write(e.stack||String(e));process.exitCode=1;});
