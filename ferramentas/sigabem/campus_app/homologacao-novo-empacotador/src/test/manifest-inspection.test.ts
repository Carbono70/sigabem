import {describe,it,expect} from 'vitest';
import {inspectManifest,validateManifest} from '../lib/package/schema';
import {fixture} from './access-choice-fixture';
describe('read-only manifest inspection',()=>{
 it('does not hide content errors behind missing voice metadata and never accepts that import',()=>{
  const m=fixture();m.schema_version=2;m.instructions[0]!.text=null as never;const before=JSON.stringify(m);
  const result=inspectManifest(m);expect(result.valid).toBe(false);expect(result.structure_check_ran).toBe(true);
  expect(result.errors.some(e=>e.includes('voice_info'))).toBe(true);expect(result.errors.some(e=>e.includes('instructions[0]'))).toBe(true);
  expect(validateManifest(m).ok).toBe(false);expect(JSON.stringify(m)).toBe(before);expect(m.voice_info).toBeUndefined();
 });
 it('rejects unsupported or malformed compatibility before dependent checks',()=>{
  const m=fixture();m.compatibility!.required_features=['unsupported'];expect(inspectManifest(m).structure_check_ran).toBe(false);
  m.compatibility!.required_features={} as never;expect(inspectManifest(m).valid).toBe(false);
 });
 it('agrees with acceptance from the ordinary validator for a valid manifest',()=>{
  const m=fixture();expect(inspectManifest(m)).toEqual({valid:true,errors:[],structure_check_ran:true});expect(validateManifest(m).ok).toBe(true);
 });
});
