const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
const app=fs.readFileSync(require.resolve('../web/app.js'),'utf8');
// Exercise the actual release handler, including linked ramp records and refresh.
const start=app.indexOf("handleInteraction.on('translateend',async()=>{");
const end=app.indexOf('\n  });',start);
const handler=app.slice(start+"handleInteraction.on('translateend',".length,end)+'}';
(async()=>{
 const records=new Map(['crosswalk','rampA','rampB'].map(id=>[id,{id,rev:4,data:{id}}]));
 const pending=new Map([...records].map(([id,e])=>[id,{...e.data,moved:true}]));let saved=null,refreshes=0;
 const context={pending,error:null,rotation:false,interacting:true,entities:records,$:()=>({classList:{add(){}}}),makeChange:(e,data)=>({id:e.id,expected_rev:e.rev,data}),bulkCheckpoint:()=>{throw Error('An individual endpoint must not require batch confirmation')},commit:async changes=>{saved=changes},refresh:async()=>{refreshes++},toast:message=>{throw Error(message)},renderMap(){},renderTools(){}};
 await vm.runInNewContext('('+handler+')()',context);
 assert.equal(saved.length,3);assert(saved.every(e=>e.data.moved&&e.expected_rev===4));assert.equal(refreshes,1);assert.equal(context.interacting,false);
 console.log('PASS: releasing one terminal commits the route and both ramps without a batch dialog, then refreshes.');
})().catch(e=>{console.error(e);process.exitCode=1});
