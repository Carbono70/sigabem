// @vitest-environment node
import { describe, expect, it } from "vitest";
import { zipSync, strToU8 } from "fflate";
import { isMp3, isWav, parsePackageFile, sha256Hex, verifyStoredPackage, requirePackageLimits, LIMITS, LEGACY_LIMITS } from "../lib/package/importer";
import { validateManifest } from "../lib/package/schema";
import { MULTIPART_LIMITS, parseDistributionIndex, reassemblePackage, validateDistributionIndex, type DistributionIndex, type DistributionPart } from "../lib/package/multipart";
import { inspectZip } from "../lib/package/zip-reader";
import { EXPORT_LIMITS } from "../lib/review/export";
import { bundleManifest } from "./bundle-fixture";

const json = (v: unknown) => strToU8(JSON.stringify(v));
// Structural MPEG1 Layer III 56kbps mono frames, not a decoded recording.
function mp3() { const frame = new Uint8Array(Math.floor(144000 * 56 / 44100)); frame.set([255,251,64,192]); const b = new Uint8Array(frame.length*3); for(let i=0;i<3;i++) b.set(frame,i*frame.length); return b; }
function modern() { const m = bundleManifest(); m.compatibility = { app_id:"sigabem", min_app_version:"0.10.0", required_features:["mp3-audio-v1","large-package-v1"] }; return m; }
async function audioZip(data = mp3(), extension = "mp3") {
  const m = modern(), path = `audio/test.${extension}`, text = "Texto sintético.";
  m.audio = [{ id:"test", path, text, text_hash:await sha256Hex(strToU8(text)), sha256:await sha256Hex(data), ...(extension === "mp3" ? { mime_type:"audio/mpeg" } : {}) }];
  return { m, path, bytes:zipSync({ "manifest.json":json(m), [path]:data }) };
}
async function transport(bytes?: Uint8Array) {
  const m = modern(); const zip = bytes ?? zipSync({ "manifest.json":json(m) });
  const h = await sha256Hex(zip);
  const index: DistributionIndex = { format:"sigabem-multipart", schema_version:1, package_id:m.package_id, package_version:m.package_version, bundle:{filename:"test.zip",bytes:zip.length,sha256:h}, part_size:41943040, parts:[{index:0,path:"part-00000.bin",offset:0,bytes:zip.length,sha256:h}] };
  return { index, zip, inputs:[{index:0,path:"part-00000.bin",bytes:zip}] };
}
describe("MP3 structural contract", () => {
  it("accepts consecutive Layer III frames", () => expect(isMp3(mp3())).toBe(true));
  it.each([new Uint8Array([255,251]), strToU8("ID3"), new Uint8Array(100), mp3().subarray(0,mp3().length-1)])("rejects invalid/truncated audio", b => expect(isMp3(b)).toBe(false));
  it("rejects other layers, free bitrate, inconsistent rate and trailing junk", () => {
    for (const [o,v] of [[1,253],[2,0],[Math.floor(144000*56/44100)+2,68]] as const) { const b=mp3(); b[o]=v; expect(isMp3(b)).toBe(false); }
    const b=new Uint8Array(mp3().length+1); b.set(mp3()); expect(isMp3(b)).toBe(false);
  });
  it("accepts bounded synchsafe ID3v2 before frames, rejects ID3-only/bad bounds", () => {
    const b=new Uint8Array(mp3().length+13); b.set([73,68,51,4,0,0,0,0,0,3]); b.set(mp3(),13);
    expect(isMp3(b)).toBe(true); expect(isMp3(b.subarray(0,13))).toBe(false);
    b[6]=128; expect(isMp3(b)).toBe(false); b[6]=0; b[9]=127; expect(isMp3(b)).toBe(false);
  });
  it("requires MP3 feature, modern minimum and coherent MIME", async () => {
    const {m}=await audioZip(); expect(validateManifest(m).ok).toBe(true);
    for (const c of [{app_id:"sigabem",min_app_version:"0.10.0",required_features:[]},{app_id:"sigabem",min_app_version:"0.9.1",required_features:["mp3-audio-v1"]}]) expect(validateManifest({...m,compatibility:c}).ok).toBe(false);
    for (const mime_type of [undefined,"audio/wav","application/octet-stream"]) expect(validateManifest({...m,audio:m.audio.map(a=>({...a,mime_type}))}).ok).toBe(false);
  });
  it("imports MP3 Blob and reopens with format/hash/text verification", async () => {
    const {bytes}=await audioZip(); const p=await parsePackageFile("test.zip",bytes);
    expect(p.audio["test"]?.type).toBe("audio/mpeg"); await verifyStoredPackage(p);
    p.audio["test"]=new Blob([mp3().subarray(0,20)],{type:"audio/mpeg"}); await expect(verifyStoredPackage(p)).rejects.toThrow(/Integridade/);
  });
  it("rejects hash and text_hash corruption at import and reopen", async () => {
    const {m,path}=await audioZip(); const bad={...m,audio:m.audio.map(a=>({...a,sha256:"0".repeat(64)}))};
    await expect(parsePackageFile("bad.zip",zipSync({"manifest.json":json(bad),[path]:mp3()}))).rejects.toThrow(/SHA-256/);
    const p=await parsePackageFile("ok.zip",(await audioZip()).bytes); p.manifest.audio=p.manifest.audio.map(a=>({...a,text:"alterado"})); await expect(verifyStoredPackage(p)).rejects.toThrow(/text_hash/);
    await expect(parsePackageFile("bad.zip",zipSync({"manifest.json":json(p.manifest),[path]:mp3()}))).rejects.toThrow(/text_hash/);
  });
  it("rejects MIME tampering on reopen and invalid bytes even with correct hash", async () => {
    const p=await parsePackageFile("ok.zip",(await audioZip()).bytes); p.audio["test"]=new Blob([mp3()],{type:"audio/wav"}); await expect(verifyStoredPackage(p)).rejects.toThrow(/MIME/);
    await expect(parsePackageFile("bad.zip",(await audioZip(strToU8("ID3"))).bytes)).rejects.toThrow(/Formato/);
  });
  it("preserves legacy WAV without MIME or modern features", async () => {
    const wav=new Uint8Array(44); wav.set(strToU8("RIFF")); wav.set(strToU8("WAVE"),8); expect(isWav(wav)).toBe(true);
    const {m,path}=await audioZip(wav,"wav"); m.schema_version=1; delete m.compatibility; delete m.voice_info;
    const p=await parsePackageFile("legacy.zip",zipSync({"manifest.json":json(m),[path]:wav})); expect(p.audio["test"]?.type).toBe("audio/wav"); await verifyStoredPackage(p);
  });
});
describe("large package limits and bounded ZIP", () => {
  it("has explicit hard limits, leaving annotation export at 50MiB", () => {
    expect(LIMITS).toEqual({maxCompressedBytes:268435456,maxExpandedBytes:536870912,maxEntries:5000}); expect(EXPORT_LIMITS.maxZipBytes).toBe(52428800);
  });
  it.each([[52428801,0,0],[0,209715201,0],[0,0,2001]])("requires capability above each legacy limit", (c,e,n) => {
    expect(()=>requirePackageLimits(bundleManifest(),c,e,n)).toThrow(/large-package/); expect(()=>requirePackageLimits(modern(),c,e,n)).not.toThrow();
    const old=modern(); if(old.compatibility) old.compatibility.min_app_version="0.9.1"; expect(()=>requirePackageLimits(old,c,e,n)).toThrow(/large-package/);
  });
  it("accepts exact legacy and hard boundaries, rejects each hard overflow", () => {
    expect(()=>requirePackageLimits(bundleManifest(),LEGACY_LIMITS.maxCompressedBytes,LEGACY_LIMITS.maxExpandedBytes,2000)).not.toThrow();
    expect(()=>requirePackageLimits(modern(),268435456,536870912,5000)).not.toThrow();
    for(const args of [[268435457,0,0],[0,536870913,0],[0,0,5001]]) expect(()=>requirePackageLimits(modern(),args[0]??0,args[1]??0,args[2]??0)).toThrow(/limites/);
  });
  it("gates real ZIP entry count and reports phases with yielding", async () => {
    const m=bundleManifest(), files:Record<string,Uint8Array>={"manifest.json":json(m)}; for(let i=0;i<2000;i++) files[`f${i}`]=new Uint8Array();
    await expect(parsePackageFile("large.zip",zipSync(files))).rejects.toThrow(/large-package/);
    files["manifest.json"]=json(modern()); const phases:string[]=[];
    const p=await parsePackageFile("large.zip",zipSync(files),{onProgress:v=>phases.push(v.phase)}); expect(p.zipStats?.entries).toBe(2001); expect(phases).toContain("unzip"); await verifyStoredPackage(p);
  });
  it("rejects understated real expansion and overstated declared ZIP sizes", async () => {
    const original=zipSync({"manifest.json":json(modern()),"bomb":new Uint8Array(100000)});
    const stats=inspectZip(original), bomb=stats.entries.find(e=>e.name==="bomb"); if(!bomb) throw new Error("fixture");
    for (const size of [1,536870913]) {
      const b=original.slice(), v=new DataView(b.buffer); const local=bomb.start-30-strToU8(bomb.name).length; v.setUint32(local+22,size,true);
      // Locate central header by its exact encoded filename.
      let cd=-1; for(let o=0;o<b.length-46;o++) if(v.getUint32(o,true)===0x02014b50 && new TextDecoder().decode(b.subarray(o+46,o+50))==="bomb") cd=o;
      if(cd<0) throw new Error("central fixture"); v.setUint32(cd+24,size,true);
      await expect(parsePackageFile("bomb.zip",b)).rejects.toThrow(size===1 ? /ZIP bomb/ : /declarado.*512/);
    }
  });
  it("rejects duplicate paths and truncated ZIP", async () => {
    const b=zipSync({"aa":strToU8("a"),"bb":strToU8("b")},{level:0});
    for(let i=0;i<b.length-1;i++) if(b[i]===98 && b[i+1]===98) {b[i]=97;b[i+1]=97;}
    await expect(parsePackageFile("dup.zip",b)).rejects.toThrow(/duplicada/);
    await expect(parsePackageFile("bad.zip",b.subarray(0,b.length-5))).rejects.toThrow(/ZIP/);
  });
});
describe("multipart transport", () => {
  it("reassembles two exact 40MiB-boundary parts sequentially", async () => {
    const m=modern(), zip=zipSync({"manifest.json":json(m),"padding.bin":new Uint8Array(41943040)},{level:0});
    const pieces=[zip.subarray(0,41943040),zip.subarray(41943040)];
    const parts: DistributionPart[]=[]; let offset=0;
    for(let i=0;i<pieces.length;i++) { const b=pieces[i]; if(!b) throw new Error("fixture"); parts.push({index:i,path:`part-${String(i).padStart(5,"0")}.bin`,offset,bytes:b.length,sha256:await sha256Hex(b)}); offset+=b.length; }
    const index={format:"sigabem-multipart",schema_version:1,package_id:m.package_id,package_version:m.package_version,bundle:{filename:"two.zip",bytes:zip.length,sha256:await sha256Hex(zip)},part_size:41943040,parts};
    async function* source() { for(const p of parts) { const b=pieces[p.index]; if(!b) throw new Error("fixture"); yield {index:p.index,path:p.path,bytes:b}; } }
    const p=await reassemblePackage(json(index),source()); expect(p.byteSize).toBe(zip.length); expect(p.manifest.package_version).toBe(m.package_version);
    const reversed=[...parts].reverse().map(p=>({index:p.index,path:p.path,bytes:pieces[p.index]??new Uint8Array()}));
    await expect(reassemblePackage(json(index),reversed)).rejects.toThrow(/ordem/);
  },30000);
  it("pins exact original JSON bytes and reassembles verified identity without activation", async () => {
    const {index,zip,inputs}=await transport(), bytes=strToU8(JSON.stringify(index,null,2));
    expect((await parseDistributionIndex(bytes)).sha256).toBe(await sha256Hex(bytes));
    async function* sequential() { yield inputs[0] as {index:number;path:string;bytes:Uint8Array}; }
    const p=await reassemblePackage(bytes,sequential()); expect(p.manifest.package_id).toBe(index.package_id); expect(p.sourceSha256).toBe(await sha256Hex(zip));
  });
  it("enforces exact 40MiB parts, seven-part maximum and total", () => {
    expect(MULTIPART_LIMITS).toEqual({indexBytes:1048576,partBytes:41943040,parts:7});
    const total=268435456,h="a".repeat(64); const index={format:"sigabem-multipart",schema_version:1,package_id:"test",package_version:"1",bundle:{filename:"test.zip",bytes:total,sha256:h},part_size:41943040,parts:Array.from({length:7},(_,i)=>({index:i,path:`part-${String(i).padStart(5,"0")}.bin`,offset:i*41943040,bytes:Math.min(41943040,total-i*41943040),sha256:h}))};
    expect(validateDistributionIndex(index).parts).toHaveLength(7); expect(()=>validateDistributionIndex({...index,bundle:{...index.bundle,bytes:total+1}})).toThrow();
    for(const parts of [[...index.parts].reverse(),index.parts.slice(1),[...index.parts,index.parts[0]],index.parts.map((p,i)=>i===1?{...p,offset:p.offset+1}:p),index.parts.map((p,i)=>i===0?{...p,bytes:p.bytes-1}:p)]) expect(()=>validateDistributionIndex({...index,parts})).toThrow();
  });
  it("rejects unsafe numbers, URLs, names, hashes and excessive index bytes", async () => {
    const {index}=await transport();
    for(const filename of ["../a.zip","/a.zip","https://a/a.zip","a\\b.zip","a\0.zip"]) expect(()=>validateDistributionIndex({...index,bundle:{...index.bundle,filename}})).toThrow();
    for(const bytes of [0,-1,1.5,Number.MAX_SAFE_INTEGER+1]) expect(()=>validateDistributionIndex({...index,bundle:{...index.bundle,bytes}})).toThrow();
    for(const changes of [{path:"https://x/part-00000.bin"},{index:1},{offset:1},{sha256:"A".repeat(64)}]) expect(()=>validateDistributionIndex({...index,parts:index.parts.map(p=>({...p,...changes}))})).toThrow();
    await expect(parseDistributionIndex(new Uint8Array(1048577))).rejects.toThrow(/1 MiB/);
  });
  it("rejects supplied disorder, duplicates, missing, wrong size and corrupt parts", async () => {
    const {index,inputs,zip}=await transport(); const input=inputs[0]; if(!input) throw new Error("fixture");
    for(const items of [[],[input,input],[{...input,index:1}],[{...input,bytes:zip.subarray(1)}],[{...input,bytes:new Uint8Array(zip.length)}]]) await expect(reassemblePackage(json(index),items)).rejects.toThrow(/Partes|Parte|Checksum/);
  });
  it("rejects wrong total hash before parsing, and wrong package identity afterwards", async () => {
    const {index,inputs}=await transport(); await expect(reassemblePackage(json({...index,bundle:{...index.bundle,sha256:"0".repeat(64)}}),inputs)).rejects.toThrow(/remontado/);
    for(const change of [{package_id:"wrong"},{package_version:"wrong"}]) await expect(reassemblePackage(json({...index,...change}),inputs)).rejects.toThrow(/Identidade/);
  });
});
