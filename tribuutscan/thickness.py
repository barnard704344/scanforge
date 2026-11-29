"""Offset an open manifold scan patch into a validated closed cutting shell."""
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time

import numpy as np
from . import pointcloud, view3d

NAMES=('thickened.ply','thickened.stl','thickened.step','thickened.json')
MAX_STEP_FACES=30000


def freecad_backend():
    """Only known local FreeCAD Python libraries; no search of user-supplied paths."""
    executable=Path('/usr/bin/python3')
    for library in (Path('/usr/lib/freecad-python3/lib'),Path('/usr/lib/freecad/lib')):
        if executable.exists() and (library/'FreeCAD.so').is_file() and (library/'Part.so').is_file():
            return dict(executable=str(executable),library=str(library))
    return None


def settings(rule):
    if not isinstance(rule,dict):
        raise ValueError('Choose a thickness first')
    mm=rule.get('mm',5)
    detail=rule.get('detail_faces',5000)
    direction=rule.get('direction','backward')
    version=rule.get('mesh_version')
    if type(mm) not in (int,float) or not np.isfinite(mm) or not .1<=mm<=20:
        raise ValueError('Choose a thickness from 0.1 to 20 mm')
    if type(detail) is not int or detail not in (0,1000,5000,10000):
        raise ValueError('Choose full detail or a CAD detail level')
    if direction not in ('forward','backward','symmetric'):
        raise ValueError('Choose a thickness direction')
    if not isinstance(version,str) or not re.fullmatch('[0-9]{1,24}',version):
        raise ValueError('Reload the source surface before thickening')
    return dict(mm=float(mm),detail_faces=detail,direction=direction,mesh_version=version)


def _mesh(v,t):
    import open3d as o3d
    return o3d.geometry.TriangleMesh(o3d.utility.Vector3dVector(v),o3d.utility.Vector3iVector(t))


def _boundary(t):
    edges=np.concatenate([t[:,[0,1]],t[:,[1,2]],t[:,[2,0]]])
    _,first,counts=np.unique(np.sort(edges,axis=1),axis=0,return_index=True,return_counts=True)
    if (counts>2).any():
        raise ValueError('The surface has non-manifold edges; clean or crop the scan first')
    return edges[first[counts==1]]


def offset(vertices,triangles,mm=5,direction='backward'):
    """Input/output metres. The measured skin stays fixed for one-sided offsets."""
    v,t=np.asarray(vertices,float),np.asarray(triangles,np.int64)
    if (v.ndim!=2 or v.shape[1]!=3 or not len(v) or not np.isfinite(v).all()
            or t.ndim!=2 or t.shape[1]!=3 or not len(t) or (t<0).any() or (t>=len(v)).any()):
        raise ValueError('The source surface has invalid vertices or triangles')
    mesh=_mesh(v,t);mesh.remove_duplicated_vertices();mesh.remove_unreferenced_vertices()
    if not mesh.is_vertex_manifold() or not mesh.is_edge_manifold(allow_boundary_edges=True) or not mesh.orient_triangles():
        raise ValueError('Use an orientable manifold surface; remove islands or crop problem areas first')
    labels,counts,_=mesh.cluster_connected_triangles()
    if len(counts)!=1:
        raise ValueError('Thicken one connected surface at a time; remove floating islands or isolate a patch first')
    if mesh.is_self_intersecting():
        raise ValueError('The source surface intersects itself; clean or crop it before thickening')
    v,t=np.asarray(mesh.vertices).copy(),np.asarray(mesh.triangles).copy()
    cross=np.cross(v[t[:,1]]-v[t[:,0]],v[t[:,2]]-v[t[:,0]])
    if (np.linalg.norm(cross,axis=1)<1e-14).any():
        raise ValueError('The source has degenerate triangles; clean the mesh before thickening')
    edges=_boundary(t)
    if not len(edges):
        raise ValueError('This scan is already closed. Crop an open surface patch to make a thick cutting shell')
    mesh.compute_vertex_normals();normals=np.asarray(mesh.vertex_normals)
    if (np.linalg.norm(normals,axis=1)<.9).any():
        raise ValueError('The surface has ambiguous normals; crop a cleaner patch')
    distance=mm/1000
    low,high={'backward':(-distance,0),'forward':(0,distance),'symmetric':(-distance/2,distance/2)}[direction]
    n=len(v);result=np.concatenate([v+normals*low,v+normals*high])
    a,b=edges.T
    walls=np.concatenate([np.column_stack([a,b,b+n]),np.column_stack([a,b+n,a+n])])
    faces=np.concatenate([t[:,::-1],t+n,walls])
    shell=_mesh(result,faces)
    if (not shell.is_edge_manifold(allow_boundary_edges=False) or not shell.is_vertex_manifold()
            or not shell.is_orientable() or shell.is_self_intersecting()):
        raise ValueError('This offset folds or intersects itself. Reverse direction, reduce thickness, or clean/crop the surface')
    volume=float(np.einsum('ij,ij->i',result[faces[:,0]],np.cross(result[faces[:,1]],result[faces[:,2]])).sum()/6)
    if not np.isfinite(volume) or abs(volume)<1e-15:
        raise ValueError('The offset has no usable enclosed volume')
    if volume<0:
        faces=faces[:,::-1]
    rgb=np.empty((len(result),3),np.uint8);rgb[:n]=[83,185,255];rgb[n:]=[115,219,176]
    return result,faces,rgb,dict(boundary_edges=len(edges),volume_mm3=abs(volume)*1e9,edges_closed=True,
                                vertices=len(result),triangles=len(faces),reference_vertices=n)


def _deviation(original,reference):
    """Bounded, deterministic bidirectional vertex sampling, not a certified Hausdorff bound."""
    import open3d as o3d
    samples=[]
    for source,target in ((original,reference),(reference,original)):
        v=np.asarray(source.vertices);v=v[::max(1,int(np.ceil(len(v)/20000)))]
        scene=o3d.t.geometry.RaycastingScene()
        scene.add_triangles(o3d.t.geometry.TriangleMesh.from_legacy(target))
        samples.append(scene.compute_distance(o3d.core.Tensor(v.astype(np.float32))).numpy()*1000)
    d=np.concatenate(samples)
    return dict(samples=len(d),mean_mm=float(d.mean()),p95_mm=float(np.quantile(d,.95)),sampled_max_mm=float(d.max()))


def generate(directory,rule,output):
    rule=settings(rule);directory,output=Path(directory),Path(output);source=directory/'mesh.ply'
    if view3d.mesh_version(source)!=rule['mesh_version']:
        raise ValueError('The source mesh changed; preview again')
    payload=source.read_bytes();digest=hashlib.sha256(payload).hexdigest();rec,t=view3d.read_ply(source,faces=True)
    if t is None or not len(t):raise ValueError('Generate a surface mesh first')
    v=np.column_stack([rec[k] for k in ('x','y','z')])
    if not np.isfinite(v).all() or (t<0).any() or (t>=len(v)).any() or len(t)>3000000:
        raise ValueError('Use a finite surface with at most 3 million source triangles')
    original=_mesh(v,t);reference=original
    if rule['detail_faces'] and len(t)>rule['detail_faces']:
        reference=original.simplify_quadric_decimation(rule['detail_faces'],boundary_weight=10)
    if len(reference.triangles)>500000:
        raise ValueError('Choose a CAD detail level for surfaces above 500,000 triangles')
    print('Checking surface and constructing offset walls…',flush=True)
    xyz,tri,rgb,report=offset(np.asarray(reference.vertices),np.asarray(reference.triangles),rule['mm'],rule['direction'])
    report.update(rule,source_hash=digest,source_triangles=len(t),reference_triangles=len(reference.triangles),
                  reduced=len(reference.triangles)<len(t),deviation=_deviation(original,reference),
                  reference_skin_fixed=rule['direction']!='symmetric',step_available=False)
    if view3d.mesh_version(source)!=rule['mesh_version'] or hashlib.sha256(source.read_bytes()).hexdigest()!=digest:
        raise ValueError('The source mesh changed during thickening; preview again')
    output.mkdir(parents=True,exist_ok=True)
    pointcloud.write_mesh_ply(output/'thickened.ply',xyz,rgb,tri,normals=pointcloud.vertex_normals(xyz,tri))
    # Validate float32 coordinates too: these are the exact vertices exported to PLY/STL.
    rounded=_mesh(xyz.astype(np.float32),tri)
    if not rounded.is_watertight():raise ValueError('The offset collapses at export precision; use a cleaner surface or larger thickness')
    (output/'thickened.stl').write_bytes(view3d.handoff_stl(output/'thickened.ply'))
    (output/'thickened.json').write_text(json.dumps(report,indent=2))
    return report


def export_step(directory,report):
    backend=freecad_backend()
    if not backend:raise ValueError('FreeCAD Python libraries are not installed on this host; export STL instead')
    if report['triangles']>MAX_STEP_FACES:raise ValueError('Choose CAD detail before STEP export; this shell exceeds 30,000 triangles')
    directory=Path(directory)
    spec=dict(library=backend['library'],source=str(directory/'thickened.stl'),output=str(directory/'thickened.step'))
    print('Building and validating CAD STEP with FreeCAD…',flush=True)
    result=subprocess.run([backend['executable'],str(Path(__file__).with_name('thickness_step.py'))],
                          input=json.dumps(spec),text=True,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=180)
    lines=result.stdout.splitlines()
    if result.returncode or not any(line.startswith('STEP_RESULT ') for line in lines):
        raise ValueError('CAD STEP conversion failed: '+(lines[-1][:300] if lines else 'FreeCAD unavailable'))
    report['step']=json.loads(next(line[len('STEP_RESULT '):] for line in lines if line.startswith('STEP_RESULT ')))
    report['step_available']=True
    (directory/'thickened.json').write_text(json.dumps(report,indent=2))


def apply(directory,rule):
    import tempfile
    directory=Path(directory);validated=settings(rule)
    if not isinstance(rule.get('source_hash'),str) or not re.fullmatch('[0-9a-f]{64}',rule['source_hash']):
        raise ValueError('Preview the shell before saving')
    if hashlib.sha256((directory/'mesh.ply').read_bytes()).hexdigest()!=rule['source_hash']:
        raise ValueError('The source mesh changed; preview again')
    if type(rule.get('step',False)) is not bool:raise ValueError('Invalid STEP option')
    with tempfile.TemporaryDirectory(prefix='.thicken-',dir=directory.parent) as tmp:
        report=generate(directory,validated,tmp)
        if rule.get('step'):export_step(tmp,report)
        for name in NAMES:
            (directory/name).unlink(missing_ok=True)
            if (Path(tmp)/name).exists():shutil.copy2(Path(tmp)/name,directory/name)
    session_path=directory/'session.json';session=json.loads(session_path.read_text());session['thickening']=report
    session_path.write_text(json.dumps(session,indent=2))
    return f"Saved {report['mm']:g} mm closed cutting shell ({report['triangles']:,} triangles)"+(' and validated CAD STEP.' if report['step_available'] else '. STL available.')


def available(directory):
    directory=Path(directory);path=directory/'thickened.json'
    try:
        report=json.loads(path.read_text())
        if report.get('mesh_version')!=view3d.mesh_version(directory/'mesh.ply'):return None
        if not (directory/'thickened.ply').is_file() or not (directory/'thickened.stl').is_file():return None
        return dict(report,version=view3d.mesh_version(path),step_available=bool(report.get('step_available') and (directory/'thickened.step').is_file()))
    except (OSError,ValueError,AttributeError):return None


def main():
    try:
        spec=json.load(sys.stdin);start=time.monotonic()
        report=generate(spec['directory'],spec['rule'],spec['output'])
        (Path(spec['output'])/'preview.json').write_text(json.dumps(dict(job=spec['job'],report=report)))
        print(f"Thickness preview ready: {report['mm']:g} mm, {report['triangles']:,} triangles · {time.monotonic()-start:.1f} s. No scan files changed.",flush=True)
    except Exception as error:
        print(str(error),flush=True);raise SystemExit(1)


if __name__=='__main__':main()
