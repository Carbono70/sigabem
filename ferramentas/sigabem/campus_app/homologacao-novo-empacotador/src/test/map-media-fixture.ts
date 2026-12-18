import { strToU8, zlibSync, zipSync } from 'fflate';
import { parsePackageFile, sha256Hex } from '../lib/package/importer';
import { bundleManifest } from './bundle-fixture';
function chunk(type:string,data:Uint8Array){const b=new Uint8Array(data.length+12),v=new DataView(b.buffer);v.setUint32(0,data.length);b.set(strToU8(type),4);b.set(data,8);let crc=0xffffffff;for(const n of b.subarray(4,b.length-4)){crc^=n;for(let bit=0;bit<8;bit++)crc=(crc>>>1)^((crc&1)?0xedb88320:0);}v.setUint32(b.length-4,(crc^0xffffffff)>>>0);return b;}
export async function mediaPackage(id='media'){
 const h=new Uint8Array(13),v=new DataView(h.buffer);v.setUint32(0,512);v.setUint32(4,512);h[8]=8;h[9]=2;
 const chunks=[new Uint8Array([137,80,78,71,13,10,26,10]),chunk('IHDR',h),chunk('IDAT',zlibSync(new Uint8Array(512*(512*3+1)))),chunk('IEND',new Uint8Array())];
 const b=new Uint8Array(chunks.reduce((n,c)=>n+c.length,0));let offset=0;for(const c of chunks){b.set(c,offset);offset+=c.length;}
 const d={path:'assets/map-icon.png',mime_type:'image/png',width:512,height:512,bytes:b.length,sha256:await sha256Hex(b),alt:'Ícone de teste',credit:'Autor local'};
 return parsePackageFile('fixture.zip',zipSync({'manifest.json':strToU8(JSON.stringify({...bundleManifest(),package_id:id,map_media:{schema_version:1,icon:d}})),[d.path]:b}));
}
