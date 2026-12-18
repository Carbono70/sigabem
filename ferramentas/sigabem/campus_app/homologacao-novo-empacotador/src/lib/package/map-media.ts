/** Optional local media: pure byte/metadata validation, no remote fetch or DOM decoder. */
export interface MediaDescriptor {path:string;mime_type:'image/png'|'image/jpeg';bytes:number;sha256:string;width:number;height:number;alt:string;source_url?:string;credit?:string;license?:string}
export interface StoredMedia { descriptor:MediaDescriptor; bytes:Uint8Array }
export interface MapMedia {icon?:StoredMedia;photo?:StoredMedia}
const object=(v:unknown):v is Record<string,unknown>=>!!v&&typeof v==='object'&&!Array.isArray(v);
const text=(v:unknown):v is string=>typeof v==='string'&&v.trim().length>0&&v.length<=2000;
export function mediaDescriptor(raw:unknown,kind:'icon'|'photo'):MediaDescriptor {
 if(!object(raw))throw new Error('Metadados de mídia inválidos.');
 const icon=kind==='icon';
 if(raw['path']!==(icon?'assets/map-icon.png':'assets/map-photo.jpg')||raw['mime_type']!==(icon?'image/png':'image/jpeg')||raw['width']!==(icon?512:1600)||raw['height']!==(icon?512:900)||!Number.isSafeInteger(raw['bytes'])||Number(raw['bytes'])<1||Number(raw['bytes'])>(icon?1048576:2097152)||typeof raw['sha256']!=='string'||! /^[0-9a-f]{64}$/.test(raw['sha256'])||!text(raw['alt']))throw new Error('Caminho, MIME, dimensões, tamanho ou hash da mídia inválidos.');
 for(const k of ['credit','license','source_url'])if(raw[k]!==undefined&&!text(raw[k]))throw new Error('Crédito de mídia inválido.');
 if(raw['source_url']!==undefined){const u=new URL(String(raw['source_url']));if(u.protocol!=='https:'||u.username||u.password)throw new Error('Fonte da mídia inválida.');}
 return raw as unknown as MediaDescriptor;
}
function pngDimensions(b:Uint8Array):[number,number]|null {
 if(b.length<45||![137,80,78,71,13,10,26,10].every((n,i)=>b[i]===n))return null;
 const v=new DataView(b.buffer,b.byteOffset,b.byteLength);let offset=8,width=0,height=0,idat=false,end=false;
 while(offset+12<=b.length){const length=v.getUint32(offset);if(length>b.length-offset-12)return null;
 const type=String.fromCharCode(...b.subarray(offset+4,offset+8));
 // PNG chunk CRC verifies structural bytes, including IHDR dimensions.
 let crc=0xffffffff;for(let i=offset+4;i<offset+8+length;i++){crc^=b[i]??0;for(let bit=0;bit<8;bit++)crc=(crc>>>1)^((crc&1)?0xedb88320:0);}
 if(((crc^0xffffffff)>>>0)!==v.getUint32(offset+8+length))return null;
 if(offset===8){if(type!=='IHDR'||length!==13)return null;width=v.getUint32(offset+8);height=v.getUint32(offset+12);}
 if(type==='IDAT')idat=true;
 offset+=length+12;if(type==='IEND'){if(length!==0||offset!==b.length)return null;end=true;break;}
 }
 return idat&&end&&width&&height?[width,height]:null;
}
function jpegDimensions(b:Uint8Array):[number,number]|null {
 if(b.length<12||b[0]!==255||b[1]!==216||b[b.length-2]!==255||b[b.length-1]!==217)return null;
 let offset=2,dimensions:[number,number]|null=null;
 while(offset<b.length-2){if(b[offset]!==255)return null;while(b[offset]===255)offset++;const marker=b[offset++];if(marker===undefined||marker===0)return null;
 if(marker===217)break;
 if(marker===1||(marker>=208&&marker<=215))continue;
 if(offset+2>b.length)return null;const size=((b[offset]??0)<<8)+(b[offset+1]??0);if(size<2||offset+size>b.length)return null;
 if([192,193,194].includes(marker)){if(size<8)return null;dimensions=[((b[offset+5]??0)<<8)+(b[offset+6]??0),((b[offset+3]??0)<<8)+(b[offset+4]??0)];}
 if(marker===218)return dimensions;
 offset+=size;
 }return null;
}
export async function validateMediaBytes(raw:unknown,kind:'icon'|'photo',bytes:Uint8Array):Promise<StoredMedia>{
 const descriptor=mediaDescriptor(raw,kind);if(bytes.length!==descriptor.bytes)throw new Error('Tamanho de mídia divergente.');
 const dimensions=kind==='icon'?pngDimensions(bytes):jpegDimensions(bytes);
 if(!dimensions||dimensions[0]!==descriptor.width||dimensions[1]!==descriptor.height)throw new Error('Assinatura ou dimensões da mídia inválidas.');
 const digest=new Uint8Array(await crypto.subtle.digest('SHA-256',bytes as unknown as ArrayBuffer));const hash=Array.from(digest,b=>b.toString(16).padStart(2,'0')).join('');
 if(hash!==descriptor.sha256)throw new Error('SHA-256 de mídia divergente.');return {descriptor,bytes};
}
export async function parseMapMedia(raw:unknown,files:Record<string,Uint8Array>):Promise<{media?:MapMedia;mediaError?:string}>{
 if(raw===undefined)return {};
 if(!object(raw)||raw['schema_version']!==1)return {mediaError:'Mídia do mapa indisponível: metadados inválidos.'};
 const media:MapMedia={},errors:string[]=[];
 for(const kind of ['icon','photo'] as const){if(raw[kind]===undefined)continue;try{const d=mediaDescriptor(raw[kind],kind),b=files[d.path];if(!b)throw new Error('Arquivo ausente.');media[kind]=await validateMediaBytes(d,kind,b);}catch(e){errors.push(`${kind==='icon'?'Ícone':'Foto'}: ${e instanceof Error?e.message:'inválido'}`);}}
 return {media,...(errors.length?{mediaError:`Mídia do mapa indisponível: ${errors.join(' ')}`}:{})};
}

