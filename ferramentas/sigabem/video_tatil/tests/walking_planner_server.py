"""Isolated browser fixture. Never reads the operational Editor or mission data."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from http.server import ThreadingHTTPServer
from mission_exchange import encode
from tatil.server import AppState,Handler

folder=Path(sys.argv[1]);state=AppState(folder/'data',folder/'inbox')
geo=dict(type='FeatureCollection',features=[dict(type='Feature',id='point-'+str(i),geometry=dict(type='Point',coordinates=[-43.13+i*.0002,-22.9+(i%2)*.0002]),properties=dict(name='Ponto de teste '+str(i))) for i in range(4)],gragoata=dict(coordinate_system='EPSG:4326',project=dict(id='synthetic-project',name='Mapa sintético sem piso tátil',revision=12)))
state.map_bridge.export=lambda:encode(geo)
server=ThreadingHTTPServer(('127.0.0.1',0),Handler);server.state=state
print('URL=http://127.0.0.1:'+str(server.server_address[1]),flush=True)
server.serve_forever()
