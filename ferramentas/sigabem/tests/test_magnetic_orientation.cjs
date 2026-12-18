const assert=require('node:assert/strict'),fs=require('node:fs');global.proj4=require('../web/vendor/proj4');require('../web/geometry');const G=require('../web/vendor/geomagnetism'),M=require('../web/magnetic-orientation');
const rows=fs.readFileSync('tests/fixtures/WMM2025_TEST_VALUES.txt','utf8').split(/\r?\n/).filter(s=>s.trim()&&!s.trim().startsWith('#'));
for(const row of rows){const v=row.trim().split(/\s+/).map(Number);const year=Math.floor(v[0]);const date=new Date(Date.UTC(year,0,1)+(v[0]-year)*(Date.UTC(year+1,0,1)-Date.UTC(year,0,1)));const p=G.model(date).point([v[2],v[3],v[1]]);assert(Math.abs(p.decl-v[10])<.01,`Official declination: ${p.decl} vs ${v[10]}`);assert(Math.abs(p.x-v[4])<.2);assert(Math.abs(p.y-v[5])<.2);assert(Math.abs(p.z-v[6])<.2);}
const d={geometry:{type:'LineString',coordinates:[[-43.13,-22.895],[-43.1301,-22.894]]},compass_date:'2026-11-01'},geometry=JSON.stringify(d.geometry);
M.apply(d,'compass_azimuth_deg','130');assert.equal(d.compass_azimuth_deg,-50);assert.equal(d.measured_magnetic_azimuth_deg,-50);assert(Math.abs(d.measured_azimuth_deg-(-73.0263))<.01);assert.equal(JSON.stringify(d.geometry),geometry);assert.equal(d.magnetic_model,'WMM2025');
const old=structuredClone(d);d.geometry.coordinates[0][0]+=.001;M.html(d,30);assert.equal(d.measured_azimuth_deg,old.measured_azimuth_deg);assert.deepEqual(d.compass_location,old.compass_location);
M.apply(d,'compass_date','2027-11-01');assert.notEqual(d.magnetic_declination_deg,old.magnetic_declination_deg);assert.deepEqual(d.compass_location,old.compass_location);assert.equal(d.compass_azimuth_deg,-50);
M.apply(d,'compass_reference','geographic');assert.equal(d.measured_azimuth_deg,-50);assert(Math.abs(d.measured_magnetic_azimuth_deg-(-50-d.magnetic_declination_deg))<1e-9);
assert.throws(()=>M.apply(structuredClone(d),'compass_date','2030-01-01'));assert.throws(()=>M.apply(structuredClone(d),'compass_date','2026-02-30'));
M.apply(d,'compass_azimuth_deg','');assert.equal(d.measured_azimuth_deg,undefined);assert.equal(d.measured_magnetic_azimuth_deg,undefined);
assert.equal(M.pair(180,'magnetic',-23).geographic,-23);assert.equal(M.pair(0,'geographic',-23).magnetic,23);
assert.equal(M.html({...d,measured_azimuth_deg:15},10).includes('Valor geográfico anterior preservado'),true);
console.log('PASS:',rows.length,'official NOAA WMM2025 vectors; local correction, signs, both references, axial wrapping, dates, frozen observation location, legacy preservation and clearing.');
fs.writeFileSync('tmp/compass-test-observation.json',JSON.stringify(old));
