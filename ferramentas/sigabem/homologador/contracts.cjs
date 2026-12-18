const fs = require('node:fs');
const path = require('node:path');
const {createRequire} = require('node:module');
const [operation, app, output] = process.argv.slice(2);
const localRequire = createRequire(path.join(app, 'package.json'));
const ts = localRequire('typescript');
require.extensions['.ts'] = (mod, filename) => mod._compile(ts.transpileModule(fs.readFileSync(filename, 'utf8'), {compilerOptions:{module:ts.ModuleKind.CommonJS,target:ts.ScriptTarget.ES2022}}).outputText, filename);
(async () => {
  const contract = require(path.join(app, 'src/lib/contract.ts'));
  if (operation === 'mission') {
    const bytes = await contract.buildMissionZipForTest({project_id:'homologador-ficticio',missions:[{
      id:'missao-homologador',revision:1,campaign_id:'campanha-homologador',campaign_name:'HOMOLOGADOR — ensaio',operator:{id:'operador-ficticio',name:'HOMOLOGADOR'},title:'Missão fictícia de homologação',mode:'validate',instructions:'Somente simulação local.',segments:[{id:'segmento-ficticio',rev:1,number:'1',geometry:{type:'LineString',coordinates:[[-43.13,-22.9],[-43.129,-22.901]]},attributes:{}}],photo_targets:[]
    }]});
    await contract.parseMissionPackage(bytes);
    fs.writeFileSync(output,bytes);
  } else if (operation === 'results') {
    const parsed = await contract.parseResultsZip(new Uint8Array(fs.readFileSync(output)));
    const obs = parsed.results.observations;
    if (parsed.manifest.project_id !== 'homologador-ficticio' || obs.length !== 2 || !obs.some(o=>o.supersedes_id && obs.some(p=>p.id===o.supersedes_id))) throw Error('Correção não preservou o original');
    if (!obs.some(o=>o.note==='HOMOLOGADOR: observação corrigida')) throw Error('Texto corrigido ausente');
    console.log(JSON.stringify({observations:obs.length,immutable_correction:true,checksums:true}));
  } else throw Error('Operação desconhecida');
})().catch(e=>{console.error(e);process.exitCode=1;});
