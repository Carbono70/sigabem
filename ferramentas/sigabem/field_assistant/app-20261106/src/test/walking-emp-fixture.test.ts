// @vitest-environment node
import { readFileSync } from "node:fs";
import { expect,it } from "vitest";
import { unzipSync,zipSync,strToU8 } from "fflate";
import { parseWalking } from "../lib/walking/contract";
import { hash } from "../lib/tactile/contract";
const source=readFileSync("tests/integration-walking/source/empacotador-walking.zip");
it("EMP original ZIP is exactly 2280 bytes and canonical SHA; textual base64 decodes identically",()=>{expect(source.length).toBe(2280);expect(hash(source)).toBe("61a02dc4439d79c9c093fcf2f39c7d201c29a7f8beb25602e5d18a3f4e0ec2a0");expect(Buffer.from(readFileSync("tests/integration-walking/source/empacotador-walking.zip.base64.txt","utf8").trim(),"base64")).toEqual(source);});
it("real EMP canonical array imports all five exact missions incl exploratory no waypoints/path/manual start",async()=>{const parsed=await parseWalking(source);expect(parsed.missions).toHaveLength(5);expect(parsed.missions.map(m=>m.submode)).toEqual(["accessible_path","accessible_path","general_circulation","general_circulation","general_circulation"]);expect(parsed.missions[4]?.planned).toMatchObject({waypoints:[],suggested_path:null,start:{id:"manual-explore",coordinates:[-43.0001,-22.0001]}});expect(parsed.missions).toEqual(JSON.parse(new TextDecoder().decode(unzipSync(source)["missions.json"])));});
it("EMP array still rejects identity duplicates with checksums recomputed",async()=>{const files=unzipSync(source),missions=JSON.parse(new TextDecoder().decode(files["missions.json"]));missions[1]=missions[0];files["missions.json"]=strToU8(JSON.stringify(missions));const manifest=JSON.parse(new TextDecoder().decode(files["manifest.json"]));manifest.checksums["missions.json"]=hash(files["missions.json"]);files["manifest.json"]=strToU8(JSON.stringify(manifest));await expect(parseWalking(zipSync(files))).rejects.toThrow();});
it("original H264 fixture is 31859 bytes with provided SHA, no regeneration",()=>{const bytes=readFileSync("tests/integration-results-modes/source/synthetic-sequence.mp4");expect(bytes.length).toBe(31859);expect(hash(bytes)).toBe("1ce50edffd46f9de1692688a0709a67e15b8bc72af5263f44badcf7b97004d47");});
