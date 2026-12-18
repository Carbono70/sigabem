"""Recorta pontos LAS de terreno e prepara uma grade local para a cena 3D.

Requer numpy, scipy e pyproj. Não modifica o banco do Editor.
"""
import argparse
import hashlib
import json
import math
import struct
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
from pyproj import Transformer
from scipy.spatial import cKDTree


def coordinates(c):
    if isinstance(c[0], (int, float)):
        yield c[:2]
    else:
        for child in c:
            yield from coordinates(child)


def read_ground(path):
    raw = path.read_bytes()
    if raw[:4] != b'LASF' or raw[104] not in (0, 1, 2, 3):
        raise ValueError('LAS não comprimido, formato 0–3, exigido.')
    offset = struct.unpack_from('<I', raw, 96)[0]
    count = struct.unpack_from('<I', raw, 107)[0]
    size = struct.unpack_from('<H', raw, 105)[0]
    if offset + count * size != len(raw):
        raise ValueError('Tamanho LAS inesperado ou arquivo incompleto.')
    dtype = np.dtype(dict(names=['x', 'y', 'z', 'classification'],
                         formats=['<i4', '<i4', '<i4', 'u1'],
                         offsets=[0, 4, 8, 15], itemsize=size))
    points = np.frombuffer(raw, dtype=dtype, count=count, offset=offset)
    ground = points[(points['classification'] & 31 == 2) & (points['classification'] & 128 == 0)]
    scale = np.array(struct.unpack_from('<3d', raw, 131))
    origin = np.array(struct.unpack_from('<3d', raw, 155))
    xyz = np.column_stack([ground[k] for k in ('x', 'y', 'z')]) * scale + origin
    # Os GeoKeys desta fonte devem identificar EPSG:31983 e unidade vertical metro.
    pos = struct.unpack_from('<H', raw, 94)[0]
    keys = {}
    for _ in range(struct.unpack_from('<I', raw, 100)[0]):
        _, user, record, length, _ = struct.unpack_from('<H16sHH32s', raw, pos)
        pos += 54
        if record == 34735 and user.startswith(b'LASF_Projection'):
            values = struct.unpack_from('<' + 'H' * (length // 2), raw, pos)
            keys = {values[i]: values[i + 3] for i in range(4, len(values), 4) if values[i + 1] == 0}
        pos += length
    if keys.get(3072) != 31983 or keys.get(4099) != 9001:
        raise ValueError('CRS/unidade vertical diferentes da fonte esperada.')
    return xyz, dict(file=path.name, bytes=len(raw), sha256=hashlib.sha256(raw).hexdigest(),
                     point_count=count, ground_point_count=len(ground), geokeys=keys)


def prepare(source, campus, output, spacing=0.5):
    snapshot = json.loads(campus.read_text(encoding='utf-8'))
    points = np.array([p for f in snapshot['features'] for p in coordinates(f['geometry']['coordinates'])])
    origin = points.mean(axis=0)
    steps = np.array([spacing / (111320 * math.cos(math.radians(origin[1]))), spacing / 111320])
    low, high = points.min(axis=0) - steps * 8, points.max(axis=0) + steps * 8
    cols, rows = np.ceil((high - low) / steps).astype(int) + 1
    lon, lat = np.meshgrid(low[0] + np.arange(cols) * steps[0], low[1] + np.arange(rows) * steps[1])
    transform = Transformer.from_crs(4326, 31983, always_xy=True)
    x, y = transform.transform(lon, lat)
    locations = np.column_stack([x.ravel(), y.ravel()])
    lo, hi = locations.min(axis=0) - 80, locations.max(axis=0) + 80
    chunks, manifests = [], []
    for path in sorted(source.glob('*.las')):
        xyz, manifest = read_ground(path)
        xyz = xyz[np.all((xyz[:, :2] >= lo) & (xyz[:, :2] <= hi), axis=1)]
        manifest['points_in_crop'] = len(xyz)
        manifests.append(manifest)
        chunks.append(xyz)
    if not chunks:
        raise ValueError('Nenhuma folha LAS encontrada.')
    xyz = np.concatenate(chunks)
    # Elimina duplicatas nas bordas das folhas.
    _, indices = np.unique(xyz[:, :2], axis=0, return_index=True)
    xyz = xyz[indices]
    # Blocos limitam o uso de memória da grade de 0,5 m.
    tree = cKDTree(xyz[:, :2])
    z = np.empty(len(locations), dtype=np.float64)
    for start in range(0, len(locations), 65536):
        stop = min(start + 65536, len(locations))
        distance, neighbors = tree.query(locations[start:stop], k=12)
        weights = 1 / np.maximum(distance, 0.001)**2
        values = np.sum(xyz[neighbors, 2] * weights, axis=1) / weights.sum(axis=1)
        # Não cobre vazios sem apoio próximo. Interpolação não equivale a medição.
        values[distance[:, 0] > 30] = np.nan
        z[start:stop] = values
    finite = np.isfinite(z)
    base = float(np.floor(np.nanmin(z)))
    result = dict(schema='sigabem-terrain-v1', origin=low.tolist(), step=steps.tolist(),
                  cols=int(cols), rows=int(rows), elevations=[round(float(v), 3) if np.isfinite(v) else None for v in z],
                  reference_elevation_m=base,
                  metadata=dict(source='Prefeitura de Niterói / SIGeo — LiDAR MDT 2019',
                                source_url='https://www.sigeo.niteroi.rj.gov.br/pages/ortofotos',
                                survey_year=2019, source_crs='EPSG:31983', grid_crs='EPSG:4326',
                                units='m', vertical_datum='Não confirmado nos metadados consultados',
                                vertical_accuracy_m=None, grid_spacing_approx_m=spacing,
                                native_raster_resolution_m=None,
                                method='IDW (12 vizinhos, potência 2) de pontos LAS classe 2; apoio mais próximo limitado a 30 m; vazios maiores ficam sem dados',
                                note='Grade de visualização derivada, não medição de rampas ou certificação de acessibilidade. Espaçamento da grade não equivale à precisão vertical.',
                                campus_snapshot_revision=snapshot['metadata']['revision'],
                                generated_at=datetime.now(timezone.utc).isoformat(),
                                minimum_m=round(float(np.nanmin(z)), 3), maximum_m=round(float(np.nanmax(z)), 3),
                                valid_vertices=int(finite.sum()), missing_vertices=int((~finite).sum()),
                                ground_points_used=len(xyz), sources=manifests))
    output.parent.mkdir(parents=True, exist_ok=True)
    pending = output.with_suffix('.tmp')
    pending.write_text(json.dumps(result, ensure_ascii=False, separators=(',', ':'), allow_nan=False), encoding='utf-8')
    pending.replace(output)
    print(json.dumps({k: v for k, v in result['metadata'].items() if k != 'sources'}, ensure_ascii=True))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, required=True)
    parser.add_argument('--campus', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--spacing', type=float, default=0.5)
    args = parser.parse_args()
    if not 0.5 <= args.spacing <= 20:
        parser.error('Espaçamento deve estar entre 0,5 e 20 m.')
    prepare(args.source, args.campus, args.output, args.spacing)
