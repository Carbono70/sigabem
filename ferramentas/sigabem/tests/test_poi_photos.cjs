const assert=require('node:assert/strict');
const api=require('../web/poi-photos.js');
const point={id:'p',kind:'feature',layer_id:'poi-simbolos',data:{type:'point',geometry:{type:'Point',coordinates:[-43.13,-22.89]}}};
const photo=(id,extra={})=>({id,kind:'photo',layer_id:'poi-fotos',data:{feature_id:'p',captured_at:'2026-10-20',geometry:{type:'Point',coordinates:[-43.131,-22.891]},media_hash:'original',...extra}});
const a=photo('a'),b=photo('b',{captured_at:'2026-10-19'}),records=new Map([point,a,b].map(e=>[e.id,e]));
const before=JSON.stringify([...records]);let groups=api.groups(records);
assert.equal(groups.size,1);assert.deepEqual(groups.get('p').photos.map(p=>p.id),['b','a']);
assert.equal(JSON.stringify([...records]),before,'Grouping must never change coordinates or metadata');
assert.equal(api.groups(records,e=>e.id!=='a').get('p').photos.length,1);
assert.equal(api.groups(records,()=>false).size,0);
point.deleted=true;assert.equal(api.groups(records).size,0);point.deleted=false;
point.data.geometry.coordinates=[-43.14,-22.88];groups=api.groups(records);assert.deepEqual(groups.get('p').point.data.geometry.coordinates,[-43.14,-22.88]);assert.deepEqual(a.data.geometry.coordinates,[-43.131,-22.891]);
records.set('orphan',photo('orphan',{feature_id:'missing'}));records.set('field',{...photo('field'),layer_id:'fotos-campo'});records.set('deleted',{...photo('deleted'),deleted:true});
assert.equal(api.groups(records).get('p').photos.length,2);
records.set('c',photo('c'));assert.equal(api.groups(records).get('p').photos.length,3);records.delete('c');assert.equal(api.groups(records).get('p').photos.length,2);
point.data.geometry={type:'LineString',coordinates:[[0,0],[1,1]]};assert.equal(api.groups(records).size,0);
assert.match(api.icon(145),/>145<\/text>/);assert.doesNotMatch(api.icon('<img onerror=x>'),/onerror/);
// Simulate overlay lifecycle and listener reuse without a browser or database.
let listeners=0,removed=0,overlays=[],mapRecords=new Map([point,a,b].map(e=>[e.id,e]));point.data.geometry={type:'Point',coordinates:[-43.13,-22.89]};
global.document={createElement:()=>({dataset:{},style:{},classList:{toggle(){}},addEventListener(){},setAttribute(){}})};
class Overlay{constructor(o){this.options=o;this.position=null}setPosition(p){this.position=p}getPosition(){return this.position}}
const f={on(_name,fn){listeners++;this.fn=fn},un(){listeners--},getGeometry:()=>({getCoordinates:()=>point.data.geometry.coordinates})};
const gallery=api.create({ol:{Overlay},map:{addOverlay(o){overlays.push(o)},removeOverlay(){removed++}},metric:x=>x,records:()=>mapRecords,visible:()=>true,opacity:()=>1,selection:()=>[]});
const source={getFeatureById:()=>f};gallery.prepare();gallery.update(source);gallery.prepare();gallery.update(source);assert.equal(overlays.length,1);assert.equal(listeners,1);
point.data.geometry.coordinates=[-43.15,-22.87];f.fn();assert.deepEqual(overlays[0].position,[-43.15,-22.87]);assert.deepEqual(a.data.geometry.coordinates,[-43.131,-22.891]);
point.deleted=true;gallery.prepare();gallery.update(source);assert.equal(removed,1);assert.equal(listeners,0);assert.equal(gallery.isGrouped('a'),false);
console.log('POI photos: grouping, visibility, orphan fallback, immutable coordinates, dynamic counts, safe icon, overlay following and listener cleanup passed.');
