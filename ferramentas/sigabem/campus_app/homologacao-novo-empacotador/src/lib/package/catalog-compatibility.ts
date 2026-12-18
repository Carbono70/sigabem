import { APP_VERSION, checkCompatibility, strictVersion } from './compatibility';
import { isIsoCreationDate } from './schema';
import type { MapRelease } from './repository';
export interface CompatibilityDeclaration {manifest_schema_version:number;compatibility:unknown}
const obj=(v:unknown):v is Record<string,unknown>=>!!v&&typeof v==='object'&&!Array.isArray(v);
export function catalogCompatibility(r: Pick<MapRelease,'manifest_schema_version'|'compatibility'>):{state:'compatible'|'incompatible'|'unknown';message:string} {
 const schema=r.manifest_schema_version,c=r.compatibility;
 if(!Number.isSafeInteger(schema)||typeof schema!=='number'||schema<1)return {state:'unknown',message:'Compatibilidade a verificar. A validação será feita ao importar.'};
 if(schema!==1&&schema!==2)return {state:'incompatible',message:`Esquema ${schema} não suportado. Versão do aplicativo: ${APP_VERSION}.`};
 if(c!==null&&c!==undefined&&(!obj(c)||typeof c['app_id']!=='string'||!strictVersion(c['min_app_version'])||!Array.isArray(c['required_features'])||!c['required_features'].every(f=>typeof f==='string'&&f.trim())||(c['max_app_version']!==undefined&&!strictVersion(c['max_app_version']))))return {state:'unknown',message:'Compatibilidade a verificar: declaração malformada. A validação será feita ao importar.'};
 if(schema===2&&!obj(c))return {state:'unknown',message:'Compatibilidade a verificar: declaração ausente.'};
 // Voice is independently validated from real ZIP bytes; the declaration only covers compatibility.
 const result=checkCompatibility({schema_version:schema,...(c?{compatibility:c}:{}),voice_info:undefined},{compatibilityOnly:true});
 return result.ok?{state:'compatible',message:`Compatível com SigaBem ${APP_VERSION}; integridade será validada ao importar.`}:{state:'incompatible',message:result.message};
}
export function sortCatalog(maps:MapRelease[]):MapRelease[]{
 const date=(v:unknown)=>typeof v==='string'&&isIsoCreationDate(v)&&Number.isFinite(Date.parse(v))?Date.parse(v):-Infinity;
 const compare=(a:string,b:string)=>a<b?-1:a>b?1:0;
 return [...maps].sort((a,b)=>{const da=date(a.created_at),db=date(b.created_at);return da!==db?(db>da?1:-1):compare(a.package_id,b.package_id)||compare(a.package_version,b.package_version)||compare(a.sha256,b.sha256);});
}

