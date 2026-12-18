const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
const Group=require('../web/layer-groups.js'),Filters=require('../web/route-filters.js');
const source=fs.readFileSync(require('node:path').join(__dirname,'../web/app.js'),'utf8'),code=source.slice(source.indexOf('async function commit('),source.indexOf('\nasync function sendOperation'));
const layer=(id,parent,type,visible=true,filter)=>({id,kind:'layer',layer_id:null,rev:1,data:{parent,type,visible,filter}});
async function run(layers,activeLayer,change,fail=false){
 const entities=new Map(layers.map(e=>[e.id,e]));let operation;
 const before=JSON.stringify([...entities]);
 const ctx=vm.createContext({LayerGroups:Group,RouteFilters:Filters,RouteLegend:require("../web/route-legend.js"),RampMarkers:{follow:changes=>changes},Geo:{metric:x=>x},locked:()=>false,entities,activeLayer,session:'test',clone:x=>structuredClone(x),uuid:()=> 'operation',byKind:k=>[...entities.values()].filter(e=>e.kind===k),makeChange:(e,data)=>({id:e.id,kind:e.kind,expected_rev:e.rev,data:structuredClone(data)}),sendOperation:async op=>{operation=op;if(fail)throw Error('failure');return {operation_id:op.id,entities:op.changes.map(c=>({id:c.id,kind:c.kind,data:c.data}))}}});
 vm.runInContext(code,ctx);
 let result;try{result=await ctx.commit([change],'create')}catch(e){if(!fail)throw e;assert.equal(e.message,'failure')}
 assert.equal(JSON.stringify([...entities]),before,'Planning/failed persistence must not mutate current entities');
 return {operation,result};
}
(async()=>{
 const layers=[layer('rotas',null,'route'),layer('rua','rotas','filter',false,'rua'),layer('paved','rua','filter',true,'rua_pavimentada'),layer('dirt','rua','filter',true,'rua_terra'),layer('parking','rua','mixed')];
 const shape={id:'new',kind:'feature',layer_id:'parking',expected_rev:0,data:{type:'shape',geometry:{type:'Polygon'}}};
 let {operation,result}=await run(layers,'parking',shape);assert.deepEqual(Array.from(operation.changes,c=>c.id),['new','paved','dirt','rua']);assert.deepEqual(Array.from(result.entities,e=>e.id),['new']);
 for(const active of ['rua','paved','rotas']){
  const road={id:'road',kind:'feature',layer_id:'rotas',expected_rev:0,data:{type:'route',rua:true,rua_pavimentada:true,geometry:{type:'LineString'}}};
  ({operation,result}=await run(layers,active,road));const updates=new Map(operation.changes.map(c=>[c.id,c.data]));assert(updates.get('rua').visible);assert(!updates.has('paved'));assert.equal(updates.get('dirt').visible,false);assert.equal(updates.get('parking').visible,false);assert.deepEqual(Array.from(result.entities,e=>e.id),['road']);
 }
 await run(layers,'parking',shape,true);
 const existing={...shape,rev:1};({operation}=await run([...layers,existing],'parking',{...shape,expected_rev:1}));assert.equal(operation.changes.length,1,'Ordinary edits must not override manual visibility');
 console.log('PASS: actual creation transaction reveals hidden parking/route destinations, keeps other branches hidden, returns only requested objects, and preserves model on errors/ordinary edits.');
})().catch(e=>{console.error(e);process.exitCode=1});
