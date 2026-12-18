"""Lossless portable envelope for an already frozen full editor GeoJSON."""
import copy,hashlib,io,json,zipfile

def portable(raw):
    value=json.loads(raw.decode('utf-8-sig'))
    if value.get('type')!='FeatureCollection':raise ValueError('Expected complete editor GeoJSON')
    ext=value['gragoata']
    records=copy.deepcopy(ext['records'])
    for feature in value['features']:
        props=copy.deepcopy(feature.get('properties',{}));meta=props.pop('_gragoata',{})
        records.append({**meta,'id':feature['id'],'data':{**props,'geometry':feature['geometry']}})
    manifest={'format':'gragoata-portable','project':ext['project'],
              'map_metadata':ext.get('map_metadata'),'cover_images':ext.get('cover_images'),
              'original_geojson_sha256':hashlib.sha256(raw).hexdigest()}
    stream=io.BytesIO()
    with zipfile.ZipFile(stream,'w',zipfile.ZIP_DEFLATED) as z:
        extension={k:v for k,v in ext.items() if k!='records'}
        for name,item in [('manifest.json',manifest),('records.json',records),('geojson-extension.json',extension)]:
            z.writestr(name,json.dumps(item,ensure_ascii=False,separators=(',',':')))
    return stream.getvalue()
