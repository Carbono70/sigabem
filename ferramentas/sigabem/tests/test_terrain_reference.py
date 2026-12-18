"""Terrain placement, missing data and portable round trip without graph changes."""
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from PIL import Image
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from server import Store, file_sha
from terrain_reference import install, render, LAYER_ID, SOURCE_ID


class TerrainTest(unittest.TestCase):
    def test_render_and_roundtrip(self):
        grid = dict(schema='sigabem-terrain-v1', cols=2, rows=2,
                    origin=[-43.13, -22.9], step=[.001, .001], reference_elevation_m=0,
                    elevations=[None, 1, 2, 3], metadata=dict(survey_year=2019))
        png, extent, low, high = render(grid)
        image = Image.open(io.BytesIO(png))
        self.assertEqual(image.getpixel((0, 1))[3], 0)  # southwest void stays southwest
        self.assertEqual(image.getpixel((0, 0))[3], 255)
        self.assertAlmostEqual(extent[0], -43.1305)
        self.assertAlmostEqual(extent[3], -22.8985)
        self.assertEqual((low, high), (1, 3))
        with tempfile.TemporaryDirectory() as root:
            root = Path(root)
            source = Store(root/'original')
            source.operate(dict(id='fixture', changes=[dict(id='point-test', kind='feature', layer_id='poi-simbolos', data=dict(type='point', geometry=dict(type='Point', coordinates=[-43.13, -22.9])))]))
            before = {e['id']: e for e in source.state()['entities']}
            features = source.geojson()['features']
            terrain = root/'terrain.json'
            terrain.write_text(json.dumps(grid), encoding='utf-8')
            install(source, terrain)
            after = {e['id']: e for e in source.state()['entities']}
            for key, value in before.items(): self.assertEqual(value, after[key])
            self.assertEqual(source.geojson()['features'], features)
            self.assertEqual(set(after)-set(before), {LAYER_ID, SOURCE_ID})
            self.assertTrue(install(source, terrain)['unchanged'])
            payload = source.portable()
            target = Store(root/'restored')
            plan, _, _ = target.import_plan(payload, 'terrain.zip')
            target.import_apply(payload, dict(filename='terrain.zip', expected_revision=plan['revision'], checksum=plan['checksum'], confirm_collisions=True))
            restored = {e['id']: e for e in target.state()['entities']}
            for key in (LAYER_ID, SOURCE_ID): self.assertEqual(after[key]['data'], restored[key]['data'])
            for key in ('media_hash', 'terrain_grid_media_hash'):
                digest = after[LAYER_ID]['data'][key]
                self.assertEqual(file_sha(target.media/digest), digest)
            for patch in [dict(elevations=[0]), dict(step=[0, .001]), dict(elevations=[None]*4)]:
                with self.assertRaises(ValueError): render({**grid, **patch})


if __name__ == '__main__': unittest.main()
