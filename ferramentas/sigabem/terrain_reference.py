"""Install the digital twin's terrain as an optional, portable background.

The grid remains a source resource, never route elevations or accessibility data.
"""
import argparse
import hashlib
import io
import json
import math
from pathlib import Path
import uuid

LAYER_ID = 'relevo-mdt'
SOURCE_ID = 'source/relevo-mdt'
PALETTE = ['#277b8e', '#68b89a', '#c8d58b', '#dec27e', '#b37a58']


def render(grid):
    import numpy as np
    from PIL import Image
    if grid.get('schema') != 'sigabem-terrain-v1':
        raise ValueError('Contrato de relevo desconhecido.')
    cols, rows = grid.get('cols'), grid.get('rows')
    if type(cols) is not int or type(rows) is not int or min(cols, rows) < 2 or cols * rows > 25000000:
        raise ValueError('Dimensões de relevo inválidas.')
    if len(grid.get('elevations', [])) != cols * rows:
        raise ValueError('Grade de relevo incompleta.')
    origin, step = grid.get('origin'), grid.get('step')
    if not origin or not step or len(origin) != 2 or len(step) != 2 or not all(type(v) in (int, float) and math.isfinite(v) for v in origin + step) or min(step) <= 0:
        raise ValueError('Georreferenciamento de relevo inválido.')
    if any(v is not None and (type(v) not in (int, float) or not math.isfinite(v)) for v in grid['elevations']):
        raise ValueError('Altitude inválida.')
    z = np.array(grid['elevations'], dtype=float).reshape(rows, cols)
    valid = np.isfinite(z)
    if not valid.any():
        raise ValueError('Relevo sem altitudes disponíveis.')
    low, high = float(z[valid].min()), float(z[valid].max())
    t = np.clip((z - low) / max(high - low, 1e-9), 0, 1)
    palette = np.array([[int(c[i:i+2], 16) for i in (1, 3, 5)] for c in PALETTE])
    rgb = np.stack([np.interp(np.nan_to_num(t), np.linspace(0, 1, len(palette)), palette[:, i]) for i in range(3)], axis=-1)
    # North-up raster: source rows grow northwards, PNG rows grow southwards.
    # Use pixel-centre extents to avoid shifting the original grid by half a cell.
    dx = step[0] * 111320 * math.cos(math.radians(origin[1]))
    dy = step[1] * 111320
    gy, gx = np.gradient(z, dy, dx)
    light = np.maximum(0, (-gx * -.5 - gy * .5 + .7071) / np.sqrt(gx*gx + gy*gy + 1))
    shade = np.where(np.isfinite(light), .65 + .35 * light, 1)
    rgba = np.empty((rows, cols, 4), dtype=np.uint8)
    rgba[:, :, :3] = np.clip(rgb * shade[:, :, None], 0, 255).astype(np.uint8)
    rgba[:, :, 3] = valid * 255
    output = io.BytesIO()
    Image.fromarray(rgba[::-1]).save(output, format='PNG')
    extent = [origin[0]-step[0]/2, origin[1]-step[1]/2,
              origin[0]+step[0]*(cols-.5), origin[1]+step[1]*(rows-.5)]
    if not (-180 <= extent[0] < extent[2] <= 180 and -90 <= extent[1] < extent[3] <= 90):
        raise ValueError('Extensão de relevo inválida.')
    return output.getvalue(), extent, low, high


def install(store, terrain):
    raw = Path(terrain).read_bytes()
    grid = json.loads(raw)
    png, extent, low, high = render(grid)
    state = store.state()
    existing = {e['id']: e for e in state['entities']}
    digest = hashlib.sha256(raw).hexdigest()
    if existing.get(SOURCE_ID, {}).get('data', {}).get('media_hash') == digest and LAYER_ID in existing:
        return {'unchanged': True, 'revision': state['project']['revision']}
    store.backup('Antes de incorporar camada de relevo')
    image = store.save_media(png, 'relevo-mdt-sombreado.png', 'image/png')
    resource = store.save_media(raw, 'relevo-mdt-grade.json', 'application/json')
    metadata = {**grid.get('metadata', {}), 'minimum_m': low, 'maximum_m': high}
    source = dict(type='terrain_reference', schema='sigabem.terrain-reference/1', media_hash=resource['hash'],
                  metadata=metadata, usage='visual_reference_only', affects_routing=False)
    old_layer = existing.get(LAYER_ID)
    layer = dict(name='Relevo · MDT 2019', type='raster', parent='fundos', visible=True,
                 opacity=.6, locked=True, order=max((e['data'].get('order', 0) for e in existing.values() if e['kind']=='layer' and e['data'].get('type')=='raster'), default=0)+1,
                 media_hash=image['hash'], raster_projection='EPSG:4326', extent=extent,
                 clip_to_campus=True, purpose='terrain_reference', terrain_source_id=SOURCE_ID, terrain_grid_media_hash=resource['hash'],
                 terrain_metadata=metadata, terrain_palette=PALETTE, affects_routing=False)
    if old_layer:
        for key in ('visible', 'opacity', 'order', 'parent'):
            if key in old_layer['data']: layer[key] = old_layer['data'][key]
    changes = [dict(id=id, kind=kind, layer_id=None, expected_rev=existing.get(id, {}).get('rev', 0), data=data)
               for id, kind, data in [(SOURCE_ID, 'source', source), (LAYER_ID, 'layer', layer)]]
    return store.operate(dict(id=str(uuid.uuid4()), session='terrain-reference', actor='Ricardo / Editor',
                             description='Incorporar relevo MDT como camada de referência; preservar navegação',
                             expected_project_revision=state['project']['revision'], changes=changes))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data', type=Path, required=True)
    parser.add_argument('--terrain', type=Path, required=True)
    args = parser.parse_args()
    from server import Store
    print(json.dumps(install(Store(args.data), args.terrain), ensure_ascii=False))
