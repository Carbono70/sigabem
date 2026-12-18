"""Frozen synthetic image bytes, Editor read-only access and historical drafts."""
import copy
import hashlib
import json
from pathlib import Path
import struct
import threading
import time
import unittest
import urllib.request
import zlib
import test_editor_library as fixture
from test_actions import fixture_toml
from test_scripting import editorial_config
from novo_empacotador.workspace import Workspace, set_toml, Conflict
from novo_empacotador.config import ConfigurationError, digest
from novo_empacotador.map_assets import dimensions, freeze_blob, read_blob
from novo_empacotador.server import make_server

COVER=(Path(__file__).parent/'fixtures/synthetic-cover-1600x900.jpg').read_bytes()


def png():
    def chunk(kind,data):return struct.pack('>I',len(data))+kind+data+struct.pack('>I',zlib.crc32(kind+data)&0xffffffff)
    return b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>IIBBBBB',512,512,8,2,0,0,0))+chunk(b'IDAT',zlib.compress(bytes(512*(512*3+1))))+chunk(b'IEND',b'')


class MapAssetsTests(fixture.EditorFixture,unittest.TestCase):
    def setUp(self):
        super().setUp();self.install(COVER);self.w=Workspace(self.root/'workspace')
        self.source=self.lib.import_snapshot('current',3);mapped=self.w.import_map(self.source)
        text=set_toml(fixture_toml(editorial_config()),'','project_id',self.source['project_id'])+'\n[selection]\nmode="explicit"\nlocality_ids=["unit1","other"]\n'
        config=self.w.import_configuration(text)
        job=self.w.start(mapped['key'],config['key'],[{'origin_id':'access','destination_id':'target','origin_locality_id':'unit1','destination_locality_id':'other'}])
        for _ in range(500):
            job=self.w.job(job['key'])
            if job['status'] not in ('queued','running'):break
            time.sleep(.01)
        self.assertEqual(job['status'],'completed')
        plan=self.w.prepare_actions(job['candidate_key']);self.story=self.w.prepare_narrative(plan['key'])
        self.adaptation=self.w.prepare_adaptation(self.story['key'])
    def install(self,data,mime='image/jpeg',caption='Foto inteiramente sintética para testes.'):
        self.media_hash=hashlib.sha256(data).hexdigest();folder=self.root/'editor/media';folder.mkdir(exist_ok=True);(folder/self.media_hash).write_bytes(data)
        with fixture.connection(self.db) as conn:
            photo=json.loads(conn.execute('SELECT data FROM entities WHERE id="photo"').fetchone()[0]);photo.update(media_hash=self.media_hash,caption=caption)
            conn.execute('UPDATE entities SET data=? WHERE id="photo"',(json.dumps(photo),));conn.execute('UPDATE project SET revision=3')
            conn.execute('INSERT OR REPLACE INTO media VALUES(?,?,?)',(self.media_hash,mime,len(data)))
    def capture(self):return self.w.capture_map_assets(self.adaptation['key'],self.lib)

    def test_original_bytes_are_copied_verified_and_editor_not_modified(self):
        before=hashlib.sha256(self.db.read_bytes()).hexdigest();record=self.capture();body=record['assets']
        self.assertEqual(body['status'],'ready');self.assertTrue(body['all_referenced_bytes_verified'])
        self.assertEqual(self.w.map_photo_bytes(record['key']),COVER)
        self.assertEqual(body['map_media']['photo']['alt'],'Foto inteiramente sintética para testes.')
        self.assertEqual(before,hashlib.sha256(self.db.read_bytes()).hexdigest())
        self.assertEqual((self.root/'editor/media'/self.media_hash).read_bytes(),COVER)

    def test_repeat_capture_is_idempotent_and_local_cache_reuses_exact_bytes(self):
        first=self.capture();(self.root/'editor/media'/self.media_hash).unlink()
        second=self.w.capture_map_assets(self.adaptation['key'],None)
        self.assertEqual(first,second);self.assertEqual(len(list((self.w.root/'asset_blobs').glob('[!.]*'))),1)

    def test_historical_set_reads_without_editor_source(self):
        record=self.capture();(self.root/'editor/media'/self.media_hash).unlink()
        self.assertEqual(self.w.map_assets(record['key']),record)

    def test_changed_original_is_not_copied_as_if_matching_inventory(self):
        (self.root/'editor/media'/self.media_hash).write_bytes(b'changed')
        result=self.capture();self.assertEqual(result['assets']['status'],'blocked')
        self.assertFalse(result['assets']['all_referenced_bytes_verified'])
        self.assertIsNone(result['assets']['map_media'])
        self.assertFalse((self.w.root/'asset_blobs'/self.media_hash).exists())

    def test_unavailable_editor_source_is_explicit_and_retry_can_create_new_set(self):
        missing=self.w.capture_map_assets(self.adaptation['key'],None)
        self.assertEqual(missing['assets']['entries'][0]['error'],'editor_source_unavailable')
        ready=self.capture();self.assertNotEqual(missing['key'],ready['key'])
        self.assertEqual(self.w.map_assets(missing['key']),missing)

    def test_corrupt_frozen_blob_is_not_silently_repaired(self):
        record=self.capture();(self.w.root/'asset_blobs'/self.media_hash).write_bytes(b'corrupt')
        with self.assertRaises(ConfigurationError):self.w.map_assets(record['key'])
        with self.assertRaises(ConfigurationError):self.capture()

    def test_rehashed_modified_asset_record_is_rejected(self):
        record=self.capture();record['assets']['entries'][0]['descriptor']['alt']='Changed';record['sha256']=digest(record['assets'])
        self.w._path('media_sets',record['key']).write_text(json.dumps(record),encoding='utf-8')
        with self.assertRaises(ConfigurationError):self.w.map_assets(record['key'])

    def test_snapshot_inventory_and_safe_hash_are_required_for_editor_read(self):
        for checksum in ('../file','A'*64,'b'*64):
            with self.assertRaises(ConfigurationError):self.lib.read_media(self.source,checksum)
        duplicate=copy.deepcopy(self.source);duplicate['media_inventory'].append(next(r for r in self.source['media_inventory'] if r['hash']==self.media_hash))
        with self.assertRaises(ConfigurationError):self.lib.read_media(duplicate,self.media_hash)

    def test_structural_png_crc_and_jpeg_dimensions(self):
        self.assertEqual(dimensions(COVER,'image/jpeg'),(1600,900));self.assertEqual(dimensions(png(),'image/png'),(512,512))
        bad=bytearray(png());bad[20]^=1
        for data,mime in ((bytes(bad),'image/png'),(COVER[:-1],'image/jpeg'),(b'<svg/>','image/jpeg')):
            with self.assertRaises(ConfigurationError):dimensions(data,mime)

    def test_png_original_can_be_frozen_but_requires_a_photo_derivative(self):
        data=png();checksum=freeze_blob(self.w.root,data)
        from novo_empacotador.map_assets import compose
        from novo_empacotador.package_preparation import asset_requirements
        source=copy.deepcopy(self.source);photo=next(r for r in source['editor_records'] if r['id']=='photo');photo['data']['media_hash']=checksum
        source['media_inventory'].append({'hash':checksum,'mime':'image/png','size':len(data)})
        requirements=asset_requirements(source);row=requirements['required'][0];row['status']='copied_verified'
        body=compose(source,self.adaptation,[row],self.w.root)
        self.assertTrue(body['all_referenced_bytes_verified']);self.assertEqual(body['status'],'blocked');self.assertIsNone(body['map_media'])
        self.assertIn('cover_app_format_not_ready',[i['code'] for i in body['issues']])

    def test_media_set_is_bound_to_new_preparation_and_cannot_replace_same_version(self):
        old=self.w.prepare_package(self.adaptation['key'],'synthetic-media','1-rc1','guidance')
        media=self.capture()
        with self.assertRaises(Conflict):self.w.prepare_package(self.adaptation['key'],'synthetic-media','1-rc1','guidance',media['key'])
        new=self.w.prepare_package(self.adaptation['key'],'synthetic-media','1-rc2','guidance',media['key'])
        self.assertEqual(new['preparation']['manifest_draft']['map_media'],media['assets']['map_media'])
        self.assertTrue(new['preparation']['asset_requirements']['bytes_verified']);self.assertTrue(new['preparation']['export_blocked'])
        self.assertEqual(self.w.package_preparation(old['key']),old)

    def test_package_method_one_stays_reproducible(self):
        values={'package_id':'legacy-media','package_version':'1','purpose':'guidance'}
        body=self.w._package_body(self.adaptation['key'],values,'2026-11-21T00:00:00+00:00',method_version='package-preparation/1')
        key=digest(['legacy-media','1']);record={'key':key,'sha256':digest(body),'preparation':body}
        self.w._write('package_series',digest('legacy-media'),{'key':digest('legacy-media'),'package_id':'legacy-media','owner':body['owner']})
        self.w._write('package_preparations',key,record);self.capture()
        self.assertEqual(self.w.package_preparation(key),record);self.assertNotIn('asset_set_key',body)

    def test_http_capture_and_photo_are_exact_verified_bytes(self):
        server=make_server(self.w,editor_library=self.lib);thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        try:
            base=f'http://127.0.0.1:{server.server_port}'
            request=urllib.request.Request(base+'/api/capture-map-assets',data=json.dumps({'adaptation_key':self.adaptation['key']}).encode(),headers={'Content-Type':'application/json','X-SigaBem-Local':'1'})
            with urllib.request.urlopen(request) as response:record=json.load(response)
            with urllib.request.urlopen(base+'/api/map-assets/'+record['key']+'/photo') as response:
                self.assertEqual(response.headers['Content-Type'],'image/jpeg');self.assertEqual(response.read(),COVER)
        finally:server.shutdown();server.server_close();thread.join()
