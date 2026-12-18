// @vitest-environment node
import {expect,it} from 'vitest';
import {readFileSync,writeFileSync,mkdirSync} from 'node:fs';
import {resolve,basename} from 'node:path';
import {unzipSync,zipSync} from 'fflate';
import {parsePackageFile,sha256Hex,verifyStoredPackage} from '../lib/package/importer';
import {validateManifest} from '../lib/package/schema';
import {accessChoices,topLevelChoices,unitChoices} from '../lib/package/localities';
import {startability,interfaceTestability} from '../lib/navigation';

const path=process.env['SIGABEM_REAL_PACKAGE'];
it.skipIf(!path)('validates a real frozen rehearsal without creating editorial approval or walking permission',async()=>{
 const bytes=new Uint8Array(readFileSync(path!)),pkg=await parsePackageFile(basename(path!),bytes);
 await verifyStoredPackage(pkg);
 const m=pkg.manifest,n=m.locality_navigation!;
 const revision=Number(process.env['SIGABEM_REAL_REVISION']??2422);
 expect(m.source_revision).toBe(revision);expect(n.localities).toHaveLength(109);expect(n.accesses).toHaveLength(39);
 expect(n.selection_policy).toBe('same_list_for_origin_and_destination');
 expect(topLevelChoices(m,false)).toEqual(topLevelChoices(m,true));
 expect(n.localities.filter(l=>l.destination_selection!=='included').every(l=>!topLevelChoices(m,true).some(p=>p.id===l.id))).toBe(true);
 const ru=n.localities.find(l=>l.name==='Restaurante Universitário')!;
 expect(unitChoices(m,ru.id,true).map(l=>l.name).sort()).toEqual(['Refeitório 1','Refeitório 2']);
 expect(unitChoices(m,ru.id,false)).toEqual(unitChoices(m,ru.id,true));
 const iacs=n.localities.find(l=>l.name==='IACS')!;
 expect(accessChoices(m,iacs.id,true).map(a=>a.poi_id)).toEqual(['final/GRG-FINAL-POI-GRA-NO-015','final/GRG-FINAL-POI-GRA-NO-016']);
 const shared=n.services.filter(s=>s.poi_id==='6de8b254-3f40-4588-867c-d40bc6e773e5');
 expect(shared.length).toBeGreaterThanOrEqual(3);
 expect(n.localities.find(l=>l.name.includes('EdUFF'))?.destination_selection).toBe('excluded');
 expect(n.localities.find(l=>l.name==='Moradia Estudantil')?.destination_selection).toBe('excluded');
 expect(n.services.some(s=>s.poi_id==='final/GRG-FINAL-POI-GRA-NO-025')).toBe(false);
 expect(m.routes).toHaveLength(2);expect(m.routes.every(r=>!startability(m,r).ok && !interfaceTestability(m,r).ok)).toBe(true);
 expect(pkg.audioVerifiedCount).toBe(2);
 const future=structuredClone(m);future.compatibility!.min_app_version='99.0.0';expect(validateManifest(future).ok).toBe(false);
 const files=unzipSync(bytes),audioPath=m.audio[0]!.path,bad=new Uint8Array(files[audioPath]!);bad[bad.length-1]=(bad[bad.length-1]??0)^1;files[audioPath]=bad;
 await expect(parsePackageFile('tampered.zip',zipSync(files))).rejects.toThrow();
 const sha=await sha256Hex(bytes);expect(sha).toBe(process.env['SIGABEM_REAL_SHA256']??'f31de14b916624ef6ac1c2ea0a22b0d80177c25d202770880f7baefb19482b4e');
 mkdirSync('qa',{recursive:true});writeFileSync(resolve(revision===2422?'qa/real-package-validation-016.json':`qa/real-package-validation-r${revision}-017.json`),JSON.stringify({package:resolve(path!),packageId:m.package_id,version:m.package_version,sourceRevision:m.source_revision,sha256:sha,bytes:bytes.length,localities:n.localities.length,accesses:n.accesses.length,verifiedAudio:pkg.audioVerifiedCount,sharedAccessServices:shared.length,routes:m.routes.length,walkingEnabled:false,ruUnits:unitChoices(m,ru.id,true).map(l=>l.name),compatibilityAndTamperRejection:true},null,2));
},30000);
