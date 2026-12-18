// @vitest-environment node
// Captured from the Python packager's wholly synthetic Editor fixture.
import {readFileSync} from 'node:fs';
import {expect,it} from 'vitest';
import {parseMapMedia,validateMediaBytes} from '../lib/package/map-media';
const fixture=JSON.parse(readFileSync(new URL('./fixtures/new-packager-cover.json',import.meta.url),'utf8'));
const bytes=new Uint8Array(readFileSync(new URL('./fixtures/new-packager-cover.jpg',import.meta.url)));
it('accepts the exact frozen cover descriptor and bytes produced by the new packager',async()=>{
 const photo=fixture.map_media.photo;
 const parsed=await parseMapMedia(fixture.map_media,{[photo.path]:bytes});
 expect(parsed.mediaError).toBeUndefined();
 expect(parsed.media?.photo?.bytes).toEqual(bytes);
 expect(parsed.media?.photo?.descriptor.alt).toBe('Foto inteiramente sintética para testes.');
 expect((await validateMediaBytes(photo,'photo',bytes)).descriptor).toEqual(photo);
});
it('rejects changed cover bytes without pretending to verify the original',async()=>{
 const changed=bytes.slice();const index=changed.length-10;changed[index]=(changed[index]??0)^1;
 await expect(validateMediaBytes(fixture.map_media.photo,'photo',changed)).rejects.toThrow();
 const parsed=await parseMapMedia(fixture.map_media,{[fixture.map_media.photo.path]:changed});
 expect(parsed.media?.photo).toBeUndefined();expect(parsed.mediaError).toBeTruthy();
});
