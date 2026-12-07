"""MeshLab previews preserve measured geometry and commit through source-bound Undo."""
import json
from pathlib import Path
import tempfile
import time
from unittest.mock import patch
import numpy as np
from tribuutscan import mesh_tools,pointcloud,view3d,alignment,edit_session
from test_auto_cleanup import point_session
from test_alignment import hashes,rejected


def surface(directory,size=25):
    path=Path(directory);path.mkdir(exist_ok=True)
    x,y=np.meshgrid(np.arange(size)*.001,np.arange(size)*.001)
    v=np.column_stack([x.ravel(),y.ravel(),np.zeros(x.size)])
    t=[]
    for row in range(size-1):
        for col in range(size-1):
            if (row==6 and col==6) or (12<=row<15 and 12<=col<15):continue
            i=row*size+col;t.extend([[i,i+1,i+size],[i+1,i+size+1,i+size]])
    t=np.array(t);pointcloud.write_mesh_ply(path/'mesh.ply',v,np.full(v.shape,150,np.uint8),t,pointcloud.vertex_normals(v,t))
    return v,t


def test_quality_and_repair_use_physical_sizes_and_keep_large_boundaries():
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp);source,*_=point_session(root,base=False);v,t=surface(source)
        before=hashes(source);version=view3d.mesh_version(source/'mesh.ply')
        q=mesh_tools.generate(source,dict(kind='quality',mesh_version=version),root/'quality','q')
        assert q['boundary_edges']>0 and q['closed_boundary_loops']==3
        assert hashes(source)==before
        r=mesh_tools.generate(source,dict(kind='repair',mesh_version=version,max_hole_mm=2),root/'repair','r')
        assert r['filled_holes']==1 and r['added_triangles']==2 and r['protected_loops']==2,r
        w,f,_=mesh_tools.read(root/'repair/result.ply')
        assert np.allclose(w,v) and np.array_equal(f[:len(t)],t)
        original,_=mesh_tools.edges(t,len(v));after,_=mesh_tools.edges(f,len(v))
        loops=mesh_tools.loops(original);protected=[c for c in loops if np.linalg.norm(np.ptp(v[c],axis=0))*1000>2]
        assert all(np.isin(c,np.unique(after)).all() for c in protected)
        assert hashes(source)==before
        out=root/'edit-scan';edit_session.clone(source,out,alignment.version(source))
        edit_session.edit(out,'mesh-tool-apply',dict(cache=str(root/'repair'),job='r'))
        assert len(view3d.read_ply(out/'mesh.ply',faces=True)[1])==len(t)+2
        assert (out/'cloud.ply').read_bytes()==(source/'cloud.ply').read_bytes()
        inspection=mesh_tools.generate(out,dict(kind='quality',mesh_version=view3d.mesh_version(out/'mesh.ply')),root/'after','a')
        assert inspection['repaired_triangles']==2
        edit_session.edit(out,'undo');assert (out/'mesh.ply').read_bytes()==(source/'mesh.ply').read_bytes()
        edit_session.edit(out,'redo');assert (out/'mesh-tools.json').is_file()
        assert hashes(source)==before


def test_simplification_bounds_deviation_and_rejects_stale_and_invalid_proposals():
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp);source,*_=point_session(root,base=False);v,t=surface(source,55);before=hashes(source)
        version=view3d.mesh_version(source/'mesh.ply');rule=dict(kind='simplify',mesh_version=version,target_faces=1500,max_error_mm=.05)
        result=mesh_tools.generate(source,rule,root/'preview','s')
        assert result['triangles']<len(t) and result['deviation']['sampled_max_mm']<=.05
        assert result['deviation']['boundary_max_mm']<.002
        assert hashes(source)==before
        rejected(lambda:mesh_tools.generate(source,{**rule,'mesh_version':'123'},root/'stale','s'))
        with patch.object(mesh_tools,'deviation',return_value=dict(sampled_max_mm=2,boundary_max_mm=0,p95_mm=1)):
            rejected(lambda:mesh_tools.generate(source,rule,root/'bad','bad'))
        (source/'mesh.ply').write_bytes((source/'mesh.ply').read_bytes()+b'\n')
        rejected(lambda:mesh_tools.apply(source,dict(cache=str(root/'preview'),job='s')))
        for bad in [{},dict(kind='repair',mesh_version=version,max_hole_mm=20),dict(kind='simplify',mesh_version=version,target_faces=True),dict(kind='simplify',mesh_version=version,max_error_mm=float('nan'))]:rejected(lambda:mesh_tools.settings(bad))


def test_printable_solid_uses_existing_surface_and_leaves_source_mesh_unchanged():
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp);source,*_=point_session(root,base=False);v,t=surface(source);before=(source/'mesh.ply').read_bytes()
        from tribuutscan import solid,fusion
        with patch.object(solid,'close',return_value=(v*[1000,-1000,-1000],t,np.full(v.shape,150,np.uint8),dict(edges_closed=True,triangles=len(t)))) as close,patch.object(fusion,'fuse_scan',side_effect=AssertionError('Must not re-fuse raw frames')):
            mesh_tools.make_solid(source);close.assert_called_once()
        assert (source/'mesh.ply').read_bytes()==before and (source/'solid.ply').is_file() and (source/'mesh.stl').is_file()
        assert json.loads((source/'mesh.json').read_text())['solid']['edges_closed']


def test_mesh_tool_api_auth_busy_stale_preview_and_apply_lifecycle():
    from test_webapp import running_service,client
    from tribuutscan import frames
    with running_service() as (service,base):
        request=client(base);guest=client(base,paired=False)
        assert guest('/api/mesh-tools/result?job=no')[0]==401
        assert request('/api/mesh-tools/result?job=no')[0]==404
        service.retry_at=float('inf');service.demo=False
        source,*_=point_session(frames.CAPTURES,base=False);surface(source)
        out=frames.CAPTURES/'edit-scan';edit_session.clone(source,out,alignment.version(source));service.model.file=view3d.FileSource(out)
        def command(operation,rule):
            state=service.state();return request('/api/command',dict(action='edit-operation',name=out.name,operation=operation,rule=rule,instance=state['instance'],revision=state['revision']))
        def finish():
            deadline=time.monotonic()+20
            while time.monotonic()<deadline:
                state=json.loads(request('/api/state')[1])
                if not state['processing']:return state
                time.sleep(.03)
            raise AssertionError('Mesh worker did not finish')
        rule=dict(kind='repair',mesh_version=view3d.mesh_version(out/'mesh.ply'),max_hole_mm=2)
        assert command('preview-mesh-tool',{**rule,'mesh_version':'1'})[0]==409
        assert command('mesh-tool-apply',dict(job='old'))[0]==409
        with patch('tribuutscan.webapp.core.mesh_scope',return_value=[]):
            code,body,_=command('preview-mesh-tool',rule);assert code==200,body
            assert command('preview-mesh-tool',rule)[0]==409
            state=finish();assert not state['job_failed'],state
            job=json.loads(body)['job'];result=json.loads(request('/api/mesh-tools/result?job='+job)[1]);assert result['report']['filled_holes']==1
            assert request('/api/mesh-tools/mesh.bin?job='+job)[0]==200
            assert request('/api/mesh-tools/lines.bin?job='+job)[0]==200
            assert command('mesh-tool-apply',dict(job=job))[0]==200
            assert not finish()['job_failed']
        assert request('/api/mesh-tools/result?job='+job)[0]==409
        assert (out/'mesh-tools.json').is_file()


def test_surface_only_generation_skips_closing_and_keeps_legacy_mesh_available():
    from types import SimpleNamespace
    from tribuutscan import optimise,fusion
    report=dict(triangles=12,frames=4,fuse_s=1,extract_s=.1)
    with tempfile.TemporaryDirectory() as tmp,patch.object(fusion,'make_mesh',return_value=report) as build:
        message=optimise.process(SimpleNamespace(preset='detail'),tmp,'mesh-surface')
        assert build.call_args.kwargs['close'] is False and 'left open' in message
        optimise.process(SimpleNamespace(preset='detail'),tmp,'mesh')
        assert build.call_args.kwargs['close'] is True
