"""Native tactile landmarks, distinct from technical nodes and geometric bends."""
import math
from .config import digest


def _point(value):
    if isinstance(value,dict):value=value.get('coordinate')
    if not isinstance(value,(list,tuple)) or len(value)<2:return None
    if any(type(n) not in (int,float) or not math.isfinite(n) for n in value[:2]):return None
    return value[:2]


def junction(graph,node,coordinates=None):
    arms=[]
    expected=_point((coordinates or {}).get(node))
    for edge in graph.edges.values():
        if node not in (edge.a,edge.b) or edge.attributes.get('piso_tatil') is not True:continue
        geometry=edge.attributes.get('geometry',{})
        if geometry.get('type')!='LineString':continue
        points=geometry.get('coordinates',[])
        if node==edge.b:points=points[::-1]
        if not points:continue
        origin=_point(points[0])
        if origin is None:continue
        if expected is None:expected=origin
        if any(abs(x-y)>1e-9 for x,y in zip(origin,expected)):continue
        target=next((_point(p) for p in points[1:] if _point(p) is not None and _point(p)!=origin),None)
        if target is None:continue
        bearing=math.degrees(math.atan2(target[1]-origin[1],(target[0]-origin[0])*math.cos(math.radians(origin[1]))))
        arms.append({'segment_id':edge.id,'bearing_degrees':bearing,'geometry_sha256':digest(geometry)})
    distinct=[]
    for arm in sorted(arms,key=lambda a:a['segment_id']):
        if all(abs((arm['bearing_degrees']-a['bearing_degrees']+180)%360-180)>5 for a in distinct):distinct.append(arm)
    return {'node_id':node,'tactile_arm_count':len(distinct),'arms':distinct,
            'is_junction':len(distinct)>=3,'physical_approval_granted':False,
            'basis':'explicit_native_tactile_edges_and_distinct_outward_geometry/1'}


def route_landmarks(graph,nodes,edges,coordinates=None):
    result=[]
    for offset,node in enumerate(nodes):
        before=edges[offset-1].attributes if offset else {}
        after=edges[offset].attributes if offset<len(edges) else {}
        proof=junction(graph,node,coordinates);features=[]
        if proof['is_junction']:features.append('junction')
        for field,prefix in (('rampa','ramp'),('escada','stairs')):
            if before.get(field) is not True and after.get(field) is True:features.append(prefix+'_start')
            if before.get(field) is True and after.get(field) is not True:features.append(prefix+'_end')
        if before.get('piso_tatil') is True and after.get('piso_tatil') is False:features.append('tactile_end')
        if before.get('piso_tatil') is False and after.get('piso_tatil') is True:features.append('tactile_resume')
        if before.get('vehicle_crossing') is not True and after.get('vehicle_crossing') is True:features.append('crossing_start')
        if before.get('vehicle_crossing') is True and after.get('vehicle_crossing') is not True:features.append('crossing_end')
        kind='origin' if offset==0 else 'destination' if offset==len(edges) else next((k for k in ('tactile_end','tactile_resume','junction','ramp_start','ramp_end','stairs_start','stairs_end','crossing_start','crossing_end') if k in features),None)
        if kind is not None:result.append({'offset':offset,'node_id':node,'kind':kind,'features':features,
            'junction':proof,'physical_approval_granted':False,'source':'frozen_native_map'})
    return result
