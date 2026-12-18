'use strict';
const {test}=require('node:test');
const assert=require('node:assert/strict');
const {writeProgress}=require('../probe_progress.cjs');
test('a transient reader lock retries rename without removing prior progress',()=>{
  const calls=[], waits=[];let failures=2;
  const io={writeFileSync:(...args)=>calls.push(['write',...args]),renameSync:(...args)=>{
    calls.push(['rename',...args]);if(failures-->0)throw Object.assign(Error('reader lock'),{code:'EPERM'});
  }};
  writeProgress('progress.json',{checks:7},io,ms=>waits.push(ms));
  assert.deepEqual(waits,[10,20]);assert.equal(calls.filter(c=>c[0]==='write').length,1);
  assert.equal(calls.filter(c=>c[0]==='rename').length,3);
  assert.deepEqual(calls[0],['write','progress.json.tmp','{"checks":7}']);
});
test('persistent access failures remain visible and retries are bounded',()=>{
  let attempts=0;const waits=[];
  const error=Object.assign(Error('permanent denial'),{code:'EACCES'});
  assert.throws(()=>writeProgress('progress.json',{}, {writeFileSync:()=>{},renameSync:()=>{attempts++;throw error;}},ms=>waits.push(ms)),e=>e===error);
  assert.equal(attempts,8);assert.equal(waits.reduce((a,b)=>a+b,0),450);
});
test('disk or serialization errors do not retry publication',()=>{
  let attempts=0;const error=Object.assign(Error('disk full'),{code:'ENOSPC'});
  assert.throws(()=>writeProgress('progress.json',{}, {writeFileSync:()=>{throw error;},renameSync:()=>attempts++}),e=>e===error);
  assert.equal(attempts,0);
});
