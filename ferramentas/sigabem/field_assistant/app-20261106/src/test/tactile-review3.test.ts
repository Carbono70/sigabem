// @vitest-environment node
import { readFileSync } from 'node:fs';
import { expect,it } from 'vitest';
import { sensorStatus } from '../lib/tactile/presentation3';
import { validateResult3 } from '../lib/tactile/contract3';
import { readResults } from '../lib/tactile/results';
it('maps actual collected and unreliable sensor states',()=>{
  expect(sensorStatus('collected')).toBe('Coletado');expect(sensorStatus('unreliable')).toBe('Leitura não confiável');
});
it('occurrence belongs to accepted half-open segment interval at transition',()=>{
  const e=readResults(new Uint8Array(readFileSync('tests/integration-results-modes/source/results-express-sequence-v3.zip'))).results.executions[0];
  if(!e)throw Error('execution');
  const fields=validateResult3(e);const first=fields.segment_results[0],second=fields.segment_results[1];if(!first || !second)throw Error('segments');
  const root={...e,segment_results:fields.segment_results};
  first.occurrences=[{description:'at boundary',seconds:2,media_id:fields.recordings[0]?.media_id}];
  expect(()=>validateResult3(root)).toThrow('intervalo');
  first.occurrences=[];second.occurrences=[{description:'at boundary',seconds:2,media_id:fields.recordings[0]?.media_id}];expect(()=>validateResult3(root)).not.toThrow();
  const mark=second.occurrences[0];if(!mark)throw Error('mark');
  mark.seconds=4;expect(()=>validateResult3(root)).toThrow('intervalo');
});
