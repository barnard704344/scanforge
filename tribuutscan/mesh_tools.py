"""Source-bound mesh diagnostics, bounded hole repair and boundary-preserving reduction.

PyMeshLab is GPL-3.0 licensed and is loaded only by processing workers. All
proposals are temporary; applying one uses the exact preview inside edit history.
"""
import hashlib
import json
from pathlib import Path
import re
import shutil
import sys
import time
import numpy as np
from . import view3d, pointcloud, mesh_exports


def digest(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def settings(rule):
    if not isinstance(rule,dict) or rule.get('kind') not in ('quality','repair','simplify'):
        raise ValueError('Choose Inspect, Repair small holes or Simplify')
    version=rule.get('mesh_version')
    if not isinstance(version,str) or not re.fullmatch(r'[0-9]{1,24}',version):raise ValueError('Generate or reload the surface mesh first')
    result=dict(kind=rule['kind'],mesh_version=version)
    if rule['kind']=='repair':
        mm=rule.get('max_hole_mm',1)
        if type(mm) not in (int,float) or not np.isfinite(mm) or not .1<=mm<=10:raise ValueError('Choose a maximum hole diameter from 0.1 to 10 mm')
        result['max_hole_mm']=float(mm)
    if rule['kind']=='simplify':
        target=rule.get('target_faces',500000);maximum=rule.get('max_error_mm',.15)
        if type(target) is not int or not 1000<=target<=2000000:raise ValueError('Choose 1,000–2,000,000 target triangles')
        if type(maximum) not in (int,float) or not np.isfinite(maximum) or not .01<=maximum<=1:raise ValueError('Choose a deviation limit from 0.01 to 1 mm')
        result.update(target_faces=target,max_error_mm=float(maximum))
    return result


def read(path):
    rec,t=view3d.read_ply(path,faces=True)
    if t is None or not len(t) or len(t)>5000000:raise ValueError('Use a surface with 1–5,000,000 triangles')
    v=np.column_stack([rec[k] for k in ('x','y','z')]).astype(float)
    if not np.isfinite(v).all() or (t<0).any() or (t>=len(v)).any():raise ValueError('The mesh contains invalid vertices or faces')
    rgb=np.column_stack([rec[k] for k in ('red','green','blue')]) if 'red' in rec.dtype.names else np.full(v.shape,180,np.uint8)
    return v,t,rgb


def edges(t,n):
    e=np.sort(np.concatenate([t[:,[0,1]],t[:,[1,2]],t[:,[2,0]]]),axis=1).astype(np.int64)
    keys,count=np.unique(e[:,0]*n+e[:,1],return_counts=True)
    unpack=lambda k:np.column_stack([k//n,k%n])
    return unpack(keys[count==1]),unpack(keys[count>2])


def loops(boundary):
    adjacent={}
    for a,b in boundary:
        adjacent.setdefault(int(a),[]).append(int(b));adjacent.setdefault(int(b),[]).append(int(a))
    seen=set();result=[]
    for first in adjacent:
        if first in seen:continue
        component=[];pending=[first]
        while pending:
            vertex=pending.pop()
            if vertex in seen:continue
            seen.add(vertex);component.append(vertex);pending.extend(v for v in adjacent[vertex] if v not in seen)
        if any(len(adjacent[v])!=2 for v in component):continue
        ordered=[first];previous=None;current=first
        for _ in range(len(component)):
            following=next(v for v in adjacent[current] if v!=previous)
            if following==first:break
            ordered.append(following);previous,current=current,following
        if len(ordered)==len(component):result.append(np.array(ordered,np.int64))
    return result


def _native(v,t,rgb,quality=None):
    try:import pymeshlab as ml
    except ImportError as error:raise ValueError('Mesh tools need the mesh-tools optional dependency; install pymeshlab') from error
    args=dict(vertex_matrix=v,face_matrix=t,v_color_matrix=np.column_stack([rgb/255,np.ones(len(v))]))
    if quality is not None:args['f_scalar_array']=quality
    ms=ml.MeshSet();ms.add_mesh(ml.Mesh(**args));return ms


def _write(path,v,t,rgb):
    pointcloud.write_mesh_ply(path,np.asarray(v,np.float32),np.asarray(rgb,np.uint8),np.asarray(t,np.int32),pointcloud.vertex_normals(v,t))


def _distance(v,t,q):
    import open3d as o3d
    scene=o3d.t.geometry.RaycastingScene(nthreads=2)
    scene.add_triangles(o3d.core.Tensor(v.astype(np.float32)),o3d.core.Tensor(t.astype(np.uint32)))
    return scene.compute_distance(o3d.core.Tensor(np.asarray(q,np.float32)),nthreads=2).numpy()*1000


def deviation(v,t,w,f,boundary):
    rng=np.random.default_rng(14)
    samples=[]
    for p,faces in ((v,t),(w,f)):
        used=np.unique(faces);pick=used[rng.choice(len(used),min(len(used),15000),False)]
        face_pick=rng.choice(len(faces),min(len(faces),15000),False)
        samples.append(np.concatenate([p[pick],p[faces[face_pick]].mean(axis=1)]))
    d=np.r_[_distance(w,f,samples[0]),_distance(v,t,samples[1])]
    boundary_d=_distance(w,f,v[np.unique(boundary)]) if len(boundary) else np.zeros(1)
    return dict(sampled_vertices=len(d),p95_mm=float(np.percentile(d,95)),sampled_max_mm=float(d.max()),boundary_max_mm=float(boundary_d.max()))


def generate(directory,rule,output,job):
    start=time.monotonic();rule=settings(rule);directory=Path(directory);output=Path(output);source=directory/'mesh.ply'
    if view3d.mesh_version(source)!=rule['mesh_version']:raise ValueError('The surface changed; preview again')
    source_hash=digest(source);v,t,rgb=read(source);boundary,nonmanifold=edges(t,len(v));cycles=loops(boundary)
    ms=_native(v,t,rgb);topology=ms.get_topological_measures()
    report=dict(kind=rule['kind'],source_hash=source_hash,source_triangles=len(t),triangles=len(t),
        boundary_edges=len(boundary),nonmanifold_edges=len(nonmanifold),nonmanifold_vertices=int(topology['non_two_manifold_vertices']),
        closed_boundary_loops=len(cycles),components=int(topology['connected_components_number']),
        note='Orange: open boundaries. Red: non-manifold connections. These indicate mesh defects, not measured dimensional accuracy.')
    bad_vertices=np.empty(0,np.int64)
    if rule['kind']=='quality' and report['nonmanifold_vertices']:
        ms.compute_selection_by_non_manifold_per_vertex();bad_vertices=np.flatnonzero(ms.current_mesh().vertex_selection_array())
    w,f,colours=v,t,rgb;added=np.zeros(len(t),bool)
    print('Inspecting mesh boundaries and topology…',flush=True)
    if rule['kind']=='repair':
        sizes=np.array([np.linalg.norm(np.ptp(v[c],axis=0))*1000 for c in cycles])
        # The largest closed boundary is always protected, even under an excessive threshold.
        selected=[c for i,c in enumerate(cycles) if sizes[i]<=rule['max_hole_mm'] and i!=int(np.argmax(sizes))]
        report.update(eligible_holes=len(selected),max_hole_mm=rule['max_hole_mm'],protected_loops=len(cycles)-len(selected))
        if selected:
            eligible=np.concatenate(selected);face_mask=np.isin(t,eligible).any(1)
            ms=_native(v,t,rgb,face_mask.astype(float))
            ms.compute_selection_by_condition_per_face(condselect='fq > 0.5')
            print(f'Previewing {len(selected)} small holes; the largest boundary stays protected…',flush=True)
            ms.meshing_close_holes(maxholesize=max(map(len,selected))+1,selected=True,newfaceselected=True,selfintersection=True,refinehole=False)
            mesh=ms.current_mesh();w,f=mesh.vertex_matrix(),mesh.face_matrix();colours=(mesh.vertex_color_matrix()[:,:3]*255).round().clip(0,255).astype(np.uint8)
            if not np.array_equal(w,v):raise ValueError('Repair moved measured vertices; the proposal was rejected')
            # Native selection can touch a neighbouring boundary through a shared face.
            # Retain only inserted triangles wholly within one explicitly eligible loop.
            before=np.sort(t,axis=1);current=np.sort(f,axis=1)
            dt=np.dtype([('a','<i8'),('b','<i8'),('c','<i8')])
            packed=lambda values:np.ascontiguousarray(values,np.int64).view(dt).ravel()
            if not np.isin(packed(before),packed(current)).all():raise ValueError('Repair altered measured faces; proposal rejected')
            candidates=f[~np.isin(packed(current),packed(before))]
            labels=np.full(len(v),-1,np.int64)
            for index,cycle in enumerate(selected):labels[cycle]=index
            assigned=labels[candidates]
            safe=(assigned[:,0]>=0)&np.all(assigned==assigned[:,:1],axis=1)
            new_faces=candidates[safe]
            f=np.concatenate([t,new_faces]);w=v;colours=rgb
            added=np.r_[np.zeros(len(t),bool),np.ones(len(new_faces),bool)]
            report['filled_holes']=int(len(np.unique(labels[new_faces[:,0]]))) if len(new_faces) else 0
            after,bad=edges(f,len(w));allowed=set(map(int,eligible))
            protected=np.array([e for e in boundary if not all(int(i) in allowed for i in e)],np.int64).reshape(-1,2)
            keys=lambda e:e[:,0]*len(v)+e[:,1]
            if len(protected) and not np.isin(keys(protected),keys(after)).all():raise ValueError('Repair changed a protected boundary; proposal rejected')
            if len(bad)>len(nonmanifold) or _native(w,f,colours).get_topological_measures()['non_two_manifold_vertices']>report['nonmanifold_vertices']:raise ValueError('Repair introduced non-manifold connections; proposal rejected')
        report.update(added_triangles=int(added.sum()),triangles=len(f),boundary_edges_after=len(edges(f,len(w))[0]),
            note='Magenta: new repair faces. Measured vertices and protected boundaries stay fixed. Intentional small openings may qualify: inspect before applying.')
    elif rule['kind']=='simplify':
        if rule['target_faces']>=len(t):raise ValueError('The target must be below the current triangle count')
        print('Reducing triangles with boundaries, topology and normals protected…',flush=True)
        ms.meshing_decimation_quadric_edge_collapse(targetfacenum=rule['target_faces'],preserveboundary=True,boundaryweight=5,preservenormal=True,preservetopology=True,planarquadric=True)
        mesh=ms.current_mesh();w,f=mesh.vertex_matrix(),mesh.face_matrix();colours=(mesh.vertex_color_matrix()[:,:3]*255).round().clip(0,255).astype(np.uint8)
        d=deviation(v,t,w,f,boundary)
        if d['boundary_max_mm']>.002:raise ValueError(f"Reduction moved an original boundary by {d['boundary_max_mm']:.3f} mm; proposal rejected")
        if d['sampled_max_mm']>rule['max_error_mm']:raise ValueError(f"Reduction exceeded the chosen deviation limit ({d['sampled_max_mm']:.3f} mm sampled maximum). Increase the target triangles")
        after=ms.get_topological_measures()
        if after['non_two_manifold_vertices']>report['nonmanifold_vertices'] or after['connected_components_number']!=report['components']:raise ValueError('Reduction changed mesh topology; proposal rejected')
        report.update(triangles=len(f),deviation=d,note='Reduced surface preview. Boundaries are protected; deviation checks are sampled, not a guarantee for every point.')
    prior_repairs=np.empty(0,np.int64)
    if rule['kind'] in ('quality','repair') and (directory/'mesh-tools.json').is_file() and (directory/'mesh-repairs.npz').is_file():
        saved=json.loads((directory/'mesh-tools.json').read_text())
        if saved.get('report',{}).get('result_hash')==source_hash:
            with np.load(directory/'mesh-repairs.npz',allow_pickle=False) as tags:
                repaired=tags['faces'];repaired=repaired[(repaired>=0)&(repaired<len(t))]
            prior_repairs=repaired
            if rule['kind']=='quality':
                added[repaired]=True;report['repaired_triangles']=int(added.sum())
    output.mkdir(parents=True,exist_ok=True)
    lines=[];line_colours=[]
    for e,colour in [(boundary,[255,170,45]),(nonmanifold,[255,65,85])]:
        lines.append(v[e].reshape(-1,3));line_colours.append(np.tile(colour,(len(e)*2,1)))
    if len(bad_vertices):
        radius=float(np.clip(np.linalg.norm(np.ptp(v,axis=0))/400,.0003,.002))
        for axis in np.eye(3)*radius:
            markers=np.stack([v[bad_vertices]-axis,v[bad_vertices]+axis],axis=1).reshape(-1,3)
            lines.append(markers);line_colours.append(np.tile([255,65,85],(len(markers),1)))
    if added.any():
        e=np.concatenate([f[added][:,[0,1]],f[added][:,[1,2]],f[added][:,[2,0]]])
        lines.append(w[e].reshape(-1,3));line_colours.append(np.tile([255,75,170],(len(e)*2,1)))
    if lines:
        xyz=np.concatenate(lines);c=np.concatenate(line_colours).astype(np.uint8)
        (output/'lines.bin').write_bytes(np.array([len(xyz),0],'<u4').tobytes()+xyz.astype('<f4').tobytes()+c.tobytes())
    _write(output/'result.ply',w,f,colours)
    preview_colour=np.full(w.shape,170,np.uint8)
    if added.any():preview_colour[np.unique(f[added])]=[255,75,170]
    _write(output/'preview.ply',w,f,preview_colour)
    np.savez_compressed(output/'repair.npz',faces=np.union1d(np.flatnonzero(added),prior_repairs))
    if view3d.mesh_version(source)!=rule['mesh_version'] or digest(source)!=source_hash:raise ValueError('The source changed while preparing the preview; retry')
    report.update(seconds=round(time.monotonic()-start,2),result_hash=digest(output/'result.ply'))
    (output/'preview.json').write_text(json.dumps(dict(job=job,rule=rule,report=report),indent=2))
    return report


def apply(directory,rule):
    directory=Path(directory);cache=Path(rule['cache']);result=json.loads((cache/'preview.json').read_text())
    if result['job']!=rule.get('job') or result['rule']['kind']=='quality':raise ValueError('Preview this change before applying it')
    report=result['report']
    if digest(directory/'mesh.ply')!=report['source_hash']:raise ValueError('The source surface changed; preview again')
    if digest(cache/'result.ply')!=report['result_hash']:raise ValueError('The preview changed; preview again')
    mesh_exports.retire(directory)
    shutil.copy2(cache/'result.ply',directory/'mesh.ply')
    if result['rule']['kind']=='repair':shutil.copy2(cache/'repair.npz',directory/'mesh-repairs.npz')
    (directory/'mesh-tools.json').write_text(json.dumps(result,indent=2))
    (directory/'mesh.stl').write_bytes(view3d.handoff_stl(directory/'mesh.ply'))
    (directory/'mesh.json').write_text(json.dumps(dict(method='meshlab-'+result['rule']['kind'],triangles=report['triangles'],mesh_tools=report,solid={'edges_closed':False}),indent=2))
    session_path=directory/'session.json';session=json.loads(session_path.read_text());session['mesh_tools']=report;session_path.write_text(json.dumps(session,indent=2))
    return f"Saved {result['rule']['kind']} result: {report['triangles']:,} triangles. Source points unchanged. Undo is available."


def make_solid(directory):
    from . import cloud,solid,fusion
    directory=Path(directory);v,t,rgb=read(directory/'mesh.ply');scanner=None
    try:
        if (directory/'keyframes.npz').exists():scanner=cloud.Scanner.restore(directory,log=lambda *_:None)
        elif (directory/'session.json').exists():
            from . import cleanup,auto_cleanup
            session=json.loads((directory/'session.json').read_text())
            scanner=cloud.Scanner(session.get('preset','small'),mode=session.get('mode','free'),remove_base=session.get('remove_base',False),log=lambda *_:None)
            if (directory/'scene.json').exists():scanner.scene.load(json.loads((directory/'scene.json').read_text()))
            scanner.crop=session.get('crop');scanner.automatic=auto_cleanup.load(directory)
            if (directory/'cleanup.json').exists():scanner.cleanup=[cleanup.validate(v) for v in json.loads((directory/'cleanup.json').read_text())]
        world=v*[1000,-1000,-1000]
        planes=fusion.printing_planes(scanner,world) if scanner is not None else []
        print('Closing the existing surface into a printable solid; raw frames are not re-fused…',flush=True)
        w,f,c,report=solid.close(world,t,rgb,planes)
        if not report['edges_closed']:raise ValueError('This surface could not be closed safely; inspect and repair its boundaries first')
        if scanner is not None and not scanner.output_mask(w,connect=False).all():raise ValueError('Closing crossed a cleanup boundary; keep the scanned surface or repair locally')
        xyz=w*[.001,-.001,-.001];c=np.full(xyz.shape,180,np.uint8) if c is None else c
        _write(directory/'solid.ply',xyz,f,c)
        (directory/'mesh.stl').write_bytes(view3d.handoff_stl(directory/'solid.ply'))
        path=directory/'mesh.json';note=json.loads(path.read_text()) if path.exists() else {};note['solid']=report;path.write_text(json.dumps(note,indent=2))
        session_path=directory/'session.json'
        if session_path.exists():
            session=json.loads(session_path.read_text());session['printable_solid']=report;session_path.write_text(json.dumps(session,indent=2))
        return f"Printable solid saved: {len(f):,} triangles. The scanned surface is unchanged."
    finally:
        if scanner is not None:scanner.discard()


def main():
    try:
        spec=json.load(sys.stdin);report=generate(spec['directory'],spec['rule'],spec['output'],spec['job'])
        print(f"Mesh {report['kind']} preview ready; source scan unchanged.",flush=True)
    except Exception as error:print(str(error),flush=True);raise SystemExit(1)

if __name__=='__main__':main()
