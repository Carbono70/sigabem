"""Frozen non-recording files, deterministic transport core and binding guards."""
import copy,io,json,threading,unittest,urllib.request,zipfile,sys
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from novo_empacotador.config import ConfigurationError,digest
from novo_empacotador.package_files import collect,inventory,manifest_bytes,assemble_non_recording_files,sha,MANIFEST,PHOTO
from novo_empacotador.server import make_server
from test_manifest_validation import manifest,preparation
import test_map_assets as asset_fixture
COVER=asset_fixture.COVER


def record():
 r=preparation(manifest());body=r['preparation'];body.update(blockers=[{'code':'synthetic_review_pending'}],asset_requirements={'cover_reference_present':False,'required':[],'issues':[]})
 r['sha256']=digest(body);return r


def covered():
 r=record();body=r['preparation'];body.update(adaptation_key='a'*64,adaptation_sha256='b'*64)
 descriptor={'path':PHOTO,'mime_type':'image/jpeg','bytes':len(COVER),'sha256':sha(COVER),'width':1600,'height':900,'alt':'Capa inteiramente sintética.'}
 media={'schema_version':1,'photo':descriptor};body['manifest_draft']['map_media']=copy.deepcopy(media)
 value={'adaptation_key':body['adaptation_key'],'adaptation_sha256':body['adaptation_sha256'],'map_media':media}
 asset={'key':digest(value),'sha256':digest(value),'assets':value};body.update(asset_set_key=asset['key'],asset_set_sha256=asset['sha256'])
 body['asset_requirements'].update(cover_reference_present=True,required=[{'photo_id':'synthetic'}])
 r['sha256']=digest(body);return r,asset


class PackageFilesTests(unittest.TestCase):
 def test_inventory_is_exact_repeatable_and_never_grants_export(self):
  r=record();before=copy.deepcopy(r);out=inventory(r);body=out['files']
  self.assertEqual(r,before);self.assertEqual(out,inventory(r));self.assertEqual(out['sha256'],digest(body))
  self.assertEqual(body['entries'],[{'path':MANIFEST,'role':'manifest','bytes':len(manifest_bytes(r['preparation']['manifest_draft'])),'sha256':digest(r['preparation']['manifest_draft'])}])
  self.assertTrue(body['non_recording_files_complete']);self.assertFalse(body['archive_built']);self.assertFalse(body['operational_export_available']);self.assertFalse(body['recording_files_included'])
  self.assertEqual(body['preparation_blockers'],r['preparation']['blockers'])

 def test_cover_keeps_original_bytes_and_exact_bound_descriptor(self):
  r,asset=covered();files,pending=collect(r,asset,COVER);self.assertEqual(files[PHOTO],COVER);self.assertEqual(pending,[])
  out=inventory(r,asset,COVER)['files'];self.assertEqual(out['verified_uncompressed_bytes'],sum(map(len,files.values())))

 def test_pending_cover_is_not_silently_omitted_or_replaced_by_a_new_capture(self):
  r=record();r['preparation']['asset_requirements'].update(cover_reference_present=True,required=[{'photo_id':'old-cover'}],issues=[{'code':'cover_bytes_not_frozen'}]);r['sha256']=digest(r['preparation'])
  out=inventory(r)['files'];self.assertFalse(out['non_recording_files_complete']);self.assertEqual(out['pending_assets'][0]['references'][0]['photo_id'],'old-cover')
  with self.assertRaises(ConfigurationError):inventory(r,covered()[1],COVER)

 def test_rehashed_asset_or_foreign_binding_is_rejected(self):
  for change in ('key','adaptation','descriptor','source_hash'):
   r,a=covered()
   if change=='key':a['key']='c'*64
   if change=='adaptation':a['assets']['adaptation_key']='c'*64;a['sha256']=digest(a['assets']);r['preparation']['asset_set_sha256']=a['sha256'];r['sha256']=digest(r['preparation'])
   if change=='descriptor':a['assets']['map_media']['photo']['alt']='Changed';a['sha256']=digest(a['assets']);r['preparation']['asset_set_sha256']=a['sha256'];r['sha256']=digest(r['preparation'])
   if change=='source_hash':r['sha256']='c'*64
   with self.assertRaises(ConfigurationError):inventory(r,a,COVER)

 def test_missing_altered_or_wrong_size_photo_fails_before_assembly(self):
  r,a=covered()
  for data in (None,COVER[:-1],b'x'*len(COVER)):
   with self.assertRaises(ConfigurationError):inventory(r,a,data)

 def test_zip_core_is_deterministic_preserves_bytes_and_does_not_approve(self):
  r,a=covered();files,_=collect(r,a,COVER);before=copy.deepcopy(files)
  receipt,data=assemble_non_recording_files(files,sha(files[MANIFEST]))
  self.assertEqual((receipt,data),assemble_non_recording_files(files,sha(files[MANIFEST])));self.assertEqual(files,before)
  self.assertEqual(receipt['archive_sha256'],sha(data));self.assertEqual(receipt['archive_bytes'],len(data));self.assertFalse(receipt['operational_export_available']);self.assertFalse(receipt['approval_granted'])
  with zipfile.ZipFile(io.BytesIO(data)) as archive:
   self.assertEqual(archive.namelist(),sorted(files));self.assertIsNone(archive.testzip())
   for name,original in files.items():self.assertEqual(archive.read(name),original);self.assertEqual(archive.getinfo(name).date_time,(1980,1,1,0,0,0))

 def test_writer_rejects_extra_paths_recording_resources_and_wrong_expected_bytes(self):
  files={MANIFEST:manifest_bytes(manifest())}
  for name in ('../bad','/bad','MANIFEST.JSON','audio/anything.mp3','assets/map-icon.png'):
   with self.assertRaises(ConfigurationError):assemble_non_recording_files({**files,name:b'x'},sha(files[MANIFEST]))
  with self.assertRaises(ConfigurationError):assemble_non_recording_files(files,'0'*64)
  value=manifest();value['audio']=[{'id':'declared-only'}];raw=manifest_bytes(value)
  with patch('novo_empacotador.manifest_validation.validate_manifest') as validate:
   with self.assertRaises(ConfigurationError):assemble_non_recording_files({MANIFEST:raw},sha(raw))
   validate.assert_not_called()

 def test_unsafe_or_noncanonical_manifest_and_structural_errors_are_rejected(self):
  value=manifest()
  raw=json.dumps(value,indent=2).encode()
  with self.assertRaises(ConfigurationError):assemble_non_recording_files({MANIFEST:raw},sha(raw))
  raw=b'{"x":1,"x":2}'
  with self.assertRaises(ConfigurationError):assemble_non_recording_files({MANIFEST:raw},sha(raw))
  value['instructions'][0]['text']=None;raw=manifest_bytes(value)
  with self.assertRaises(ConfigurationError):assemble_non_recording_files({MANIFEST:raw},sha(raw))

 def test_zip_core_refuses_unreferenced_or_unsafe_cover_path(self):
  value=manifest();raw=manifest_bytes(value)
  with self.assertRaises(ConfigurationError):assemble_non_recording_files({MANIFEST:raw,PHOTO:COVER},sha(raw))
  r,a=covered();r['preparation']['manifest_draft']['map_media']['photo']['path']='../cover.jpg';raw=manifest_bytes(r['preparation']['manifest_draft'])
  with self.assertRaises(ConfigurationError):assemble_non_recording_files({MANIFEST:raw,PHOTO:COVER},sha(raw))


class PackageFilesWorkspaceTests(unittest.TestCase):
 def setUp(self):
  self.fx=asset_fixture.MapAssetsTests();self.fx.setUp();self.w=self.fx.w;self.adaptation=self.fx.adaptation
 def tearDown(self):self.fx.tearDown()
 def capture(self):return self.fx.capture()
 def test_new_asset_set_cannot_change_an_old_preparation_and_http_is_read_only(self):
  old=self.w.prepare_package(self.adaptation['key'],'synthetic-file-plan','1','interface_test')
  assets=self.capture();new=self.w.prepare_package(self.adaptation['key'],'synthetic-file-plan','2','interface_test',assets['key'])
  self.assertEqual(len(self.w.package_files(old['key'])['files']['entries']),1)
  direct=self.w.package_files(new['key']);self.assertEqual(len(direct['files']['entries']),2)
  before={str(p.relative_to(self.w.root)):p.read_bytes() for p in self.w.root.rglob('*.json')}
  server=make_server(self.w,0);thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
  try:
   with urllib.request.urlopen(f'http://127.0.0.1:{server.server_port}/api/package-files/{new["key"]}') as response:self.assertEqual(json.load(response),direct)
  finally:server.shutdown();server.server_close();thread.join()
  self.assertEqual(before,{str(p.relative_to(self.w.root)):p.read_bytes() for p in self.w.root.rglob('*.json')})
  self.assertEqual(self.w.package_preparation(old['key']),old)
  blob=self.w.root/'asset_blobs'/sha(COVER);blob.write_bytes(COVER[:-1])
  with self.assertRaises(ConfigurationError):self.w.package_files(new['key'])

if __name__=='__main__':unittest.main()
