import {describe,it,expect} from 'vitest';
import {zipSync,unzipSync,strToU8,strFromU8} from 'fflate';
import fixture from './fixtures/non-recording-assembly-v1.json';
import {parsePackageFile,sha256Hex} from '../lib/package/importer';
import {startability} from '../lib/navigation';
const bytes=()=>Uint8Array.from(atob(fixture.zip_base64),c=>c.charCodeAt(0));
describe('Python non-recording archive assembly interoperability',()=>{
 it('imports exact manifest and original cover bytes without granting route eligibility',async()=>{
  const data=bytes();expect(await sha256Hex(data)).toBe(fixture.receipt.archive_sha256);
  const pkg=await parsePackageFile('synthetic-core.zip',data);
  expect(pkg.manifest.package_id).toBe('synthetic-preflight');expect(pkg.manifest.audio).toEqual([]);
  const photo=fixture.receipt.entries.find(e=>e.path==='assets/map-photo.jpg')!;
  expect(pkg.media?.photo).toBeDefined();expect(await sha256Hex(pkg.media!.photo!.bytes)).toBe(photo.sha256);
  expect(pkg.mediaError).toBeUndefined();expect(startability(pkg.manifest,pkg.manifest.routes[0]!).ok).toBe(false);
 });
 it('detects an altered optional photo without silently treating it as verified media',async()=>{
  const files=unzipSync(bytes());const photo=files['assets/map-photo.jpg']!;photo[photo.length-1]=0;
  const pkg=await parsePackageFile('synthetic-altered-photo.zip',zipSync(files));
  expect(pkg.media?.photo).toBeUndefined();expect(pkg.mediaError).toContain('Foto');
 });
 it('rejects an invalid manifest even when the ZIP has valid CRCs',async()=>{
  const files=unzipSync(bytes());const manifest=JSON.parse(strFromU8(files['manifest.json']!));
  manifest.routes[0].origin='not-a-native-point';files['manifest.json']=strToU8(JSON.stringify(manifest));
  await expect(parsePackageFile('synthetic-invalid.zip',zipSync(files))).rejects.toThrow();
 });
});
