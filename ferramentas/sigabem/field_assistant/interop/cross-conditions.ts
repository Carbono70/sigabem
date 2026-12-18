// Runs the actual downloaded Lovable sources; only browser storage/worker are simulated.
import 'fake-indexeddb/auto';
import { readFile, writeFile, mkdir } from 'node:fs/promises';
import assert from 'node:assert/strict';
import { parsePackage, endpoints, hash } from './src/lib/tactile/contract';
import * as db from './src/lib/tactile/db';
import { prepare, mailto, safeLink } from './src/lib/tactile/export';
import { buildArchive } from './src/lib/tactile/archive';
import { readResults } from './src/lib/tactile/results';
import { initialSensors } from './src/lib/tactile/sensors';
import { attach } from './src/lib/tactile/capture';
import { unzipSync,zipSync,strToU8 } from 'fflate';

class LocalWorker {
  onmessage: any; onerror: any;
  terminate() {}
  postMessage(v: any) {
    void buildArchive(v.files,v.manifest).then(data=>this.onmessage?.({data})).catch(error=>this.onerror?.(error));
  }
}
Object.defineProperty(globalThis,'Worker',{value:LocalWorker,configurable:true});
const root=new URL('../fixtures-20261106/',import.meta.url);
const out=new URL('../results-20261106/',import.meta.url);
await mkdir(out,{recursive:true});
const raw=new Uint8Array(await readFile(new URL('missions-20-v2.zip',root)));
const parsed=await parsePackage(raw);
assert.equal(parsed.missions.length,20);
assert.equal(await db.importParsed(parsed),20);
assert.equal(await db.importParsed(parsed),0);
for(const name of ['reject-hash.zip','reject-module-version.zip','reject-two-segments-v2.zip']) {
  await assert.rejects(()=>readFile(new URL(name,root)).then(b=>parsePackage(new Uint8Array(b))));
  assert.equal((await db.all('snapshots')).length,20);
}
const aborted=new AbortController();aborted.abort();
await assert.rejects(()=>db.importParsed(parsed,'local',aborted.signal));
const outputs=[];
const originalVideo=new Uint8Array(await readFile(new URL('synthetic-original.mp4',root)));
for(let i=0;i<5;i++) {
  const m=parsed.missions[i],seg=m.segments[0];
  const snapshot=await db.get<db.Snapshot>('snapshots',db.snapshotKey(m));
  assert.ok(snapshot);
  const w=await db.start(snapshot,seg.id);
  if(i===0) {
    const changed=structuredClone(parsed.missions);changed[0].revision=Number(changed[0].revision)+1;
    const members={...parsed.files};
    const index=JSON.parse(new TextDecoder().decode(members['bundle.json']));
    index.id=crypto.randomUUID();index.mission_revisions[m.id]=changed[0].revision;
    members['missions.json']=strToU8(JSON.stringify(changed));members['bundle.json']=strToU8(JSON.stringify(index));
    const manifest={...parsed.manifest,package_id:index.id,checksums:Object.fromEntries(Object.entries(members).filter(([name])=>name!=='manifest.json').map(([name,b])=>[name,hash(b)]))};
    members['manifest.json']=strToU8(JSON.stringify(manifest));
    assert.equal(await db.importParsed(await parsePackage(zipSync(members))),1);
    assert.equal((await db.get<db.Work>('executions',w.id))?.execution.mission_revision,m.revision);
    assert.equal((await db.get<db.Snapshot>('snapshots',w.snapshot_key))?.mission.revision,m.revision);
    // Same ID/revision with changed content is rejected without modifying the running execution.
    changed[0].title+=' conflict';members['missions.json']=strToU8(JSON.stringify(changed));
    manifest.checksums['missions.json']=hash(members['missions.json']);members['manifest.json']=strToU8(JSON.stringify(manifest));
    const conflict=await parsePackage(zipSync(members));
    await assert.rejects(()=>db.importParsed(conflict));
    assert.equal((await db.get<db.Work>('executions',w.id))?.execution.mission_revision,m.revision);
  }
  assert.equal(w.execution.direction,i%2?'B-A':'A-B');
  assert.equal(endpoints(m,seg).start,i%2?'B':'A');
  const source=unzipSync(new Uint8Array(await readFile(new URL(`result-${String(i+1).padStart(2,'0')}-v2.zip`,root))));
  const fixture=JSON.parse(new TextDecoder().decode(source['results.json'])).executions[0];
  const sensors=initialSensors(w.id);
  // Real optional negative altitude is valid; no invented step count.
  const videoId=await attach(w.id,new Blob([originalVideo],{type:'video/mp4'}),{endpoint:null,purpose:'video',origin:'file'});
  sensors.streams=[{media_id:videoId,time_origin:sensors.time_origin,sync:'unknown',gaps:[],samples:[{t_ms:10,timestamp:sensors.time_origin,altitude_m:-2.5,altitude_accuracy_m:8,altitude_source:'web_geolocation',altitude_reference:'wgs84_ellipsoid'}]}];
  w.sensors=sensors;
  w.execution.coverage='full';
  w.execution.answers={wetness:'mixed',condition:'regular',start_alert:'absent',end_alert:'unknown',colour:'vermelha',cleanliness:'partly_dirty',joints:'irregular',interruptions:'yes',tile_size_cm:'25.5',tile_size_source:'reported'};
  w.execution.note='SINTÉTICO — teste cruzado com vídeo gerado de 2 segundos, sem captura de campo.';
  await db.saveWork(w);
  for(const photo of fixture.media) {
    const id=crypto.randomUUID();
    const record={...photo,id,file:`media/${id}.png`};
    await db.createMedia(w.id,record);
    await db.appendChunk(id,0,new Blob([source[photo.file]],{type:'image/png'}));
    await db.finishMedia(id);
  }
  const saved=await db.get<db.Work>('executions',w.id);assert.ok(saved);
  const photoIds=saved.execution.media.filter(m=>m.kind!=='video').map(m=>m.id);
  saved.execution.occurrences=[{description:'Tampa sintética; dimensão informada por documento fictício.',media_id:videoId,seconds:0.5,category:'utility_cover',photo_ids:photoIds}];
  await db.saveWork(saved);
  await db.finalize(w.id);
  const first=await prepare(w.id);
  await db.closeDb();
  const again=await prepare(w.id);
  assert.equal(first.hash,again.hash);
  const bytes=new Uint8Array(await again.blob.arrayBuffer());
  assert.equal(hash(bytes),first.hash);
  assert.deepEqual(bytes,new Uint8Array(await first.blob.arrayBuffer()));
  const result=readResults(bytes);
  assert.equal(result.results.executions.length,1);
  assert.equal(result.results.executions[0].coverage,'full');
  const occurrence=result.results.executions[0].occurrences?.[0] as any;
  assert.equal(occurrence.media_id,videoId);assert.equal(occurrence.seconds,0.5);
  assert.equal(occurrence.category,'utility_cover');assert.deepEqual(occurrence.photo_ids,photoIds);
  assert.equal(result.results.executions[0].answers?.tile_size_cm,'25.5');
  assert.equal(result.results.executions[0].answers?.tile_size_source,'reported');
  const members=unzipSync(bytes);
  assert.equal(members['map.geojson'],undefined);
  for(const media of result.results.executions[0].media) {
    if(media.kind==='video') { assert.deepEqual(members[media.file],originalVideo);assert.equal(media.media_sync,'unknown'); }
    else assert.deepEqual(members[media.file],source[fixture.media.find((p:any)=>p.kind===media.kind).file]);
  }
  await writeFile(new URL(`result-${String(i+1).padStart(2,'0')}.zip`,out),bytes);
  outputs.push({execution_id:w.id,mission_id:m.id,sha256:first.hash,bytes:bytes.length});
}
assert.equal((await db.all('executions')).length,5);
assert.equal(parsed.missions.length-outputs.length,15);
for(const bad of ['blob:test','file:///x','https://localhost/x','https://127.0.0.1/x','https://user:pass@example.org/a']) assert.throws(()=>safeLink(bad));
const email=mailto('coordenador@example.test','1 / 2','execution-id','Teste & texto');
assert.ok(!/attach(?:ment)?=/i.test(email));
assert.ok(email.includes(encodeURIComponent('Teste & texto')));
await db.closeDb();
await writeFile(new URL('report.json',out),JSON.stringify({synthetic:true,missions:20,returned:5,pending:15,outputs},null,2));
console.log(JSON.stringify({passed:true,missions:20,returned:5,pending:15,output:out.pathname}));
