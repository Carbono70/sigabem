// Uses the contract fetched from the actual Lovable project, not a reimplementation.
import {readFile,writeFile} from 'node:fs/promises';
import {parseMissionPackage,buildResultsZip,parseResultsZip} from './contract.ts';
const [input,output]=process.argv.slice(2);
if(!input||!output)throw new Error('Usage: node roundtrip.mjs missions.zip results.zip');
const parsed=await parseMissionPackage(new Uint8Array(await readFile(input)));
const m=parsed.missions[0],s=m.segments[0];
const observation={id:crypto.randomUUID(),mission_id:m.id,operator_id:m.operator.id,segment_id:s.id,segment_rev:s.rev,captured_at:new Date().toISOString(),answers:{exists:'yes',alignment:'yes',tactile:'no',accessibility:'barriers',coverage:'full'},note:'TESTE DE INTEROPERABILIDADE — dados sintéticos'};
const id=crypto.randomUUID(),photo={id,mission_id:m.id,operator_id:m.operator.id,segment_ids:[s.id],file:`photos/${id}.png`,longitude:s.geometry.coordinates[0][0],latitude:s.geometry.coordinates[0][1],accuracy_m:null,direction_deg:90,direction_source:'manual',position_source:'manual',north_reference:'true',captured_at:new Date().toISOString(),caption:'TESTE SINTÉTICO',requested_direction:90};
const bytes=Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+aK1cAAAAASUVORK5CYII=','base64');
const result=await buildResultsZip({project_id:parsed.manifest.project_id,observations:[observation],photos:[{record:photo,bytes}]});
await parseResultsZip(result.zip);await writeFile(output,result.zip);
console.log(JSON.stringify({missions:parsed.missions.length,segments:m.segments.length,observations:1,photos:1,project_id:parsed.manifest.project_id,output}));
