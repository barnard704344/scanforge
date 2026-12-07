"""Physical shell thickness, CAD cutting solids, history and authenticated preview/export."""
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
import time
from types import SimpleNamespace
from unittest.mock import patch
import numpy as np
from tribuutscan import alignment,edit_session,frames,mesh_exports,pointcloud,thickness,view3d
from test_alignment import make_session,hashes,rejected


def patch_mesh(directory):
    v=np.array([[0,0,.25],[.02,0,.25],[.02,.02,.25],[0,.02,.25]])
    t=np.array([[0,1,2],[0,2,3]])
    pointcloud.write_mesh_ply(directory/'mesh.ply',v,np.full((4,3),150,np.uint8),t)
    return v,t


def test_shell_physical_thickness_sides_and_boundary_walls():
    import open3d as o3d
    with tempfile.TemporaryDirectory() as tmp:
        v,t=patch_mesh(Path(tmp))
        for direction,lo,hi in [('backward',.245,.25),('forward',.25,.255),('symmetric',.2475,.2525)]:
            xyz,tri,rgb,report=thickness.offset(v,t,5,direction)
            assert xyz.shape==(8,3) and tri.shape==(12,3) and report['edges_closed']
            assert np.isclose(xyz[:,2].min(),lo) and np.isclose(xyz[:,2].max(),hi)
            assert np.isclose(report['volume_mm3'],2000)
            assert thickness._mesh(xyz,tri).is_watertight()
            if direction=='forward':assert np.array_equal(xyz[:4],v)
            if direction=='backward':assert np.array_equal(xyz[4:],v)
        # Independent islands, already-closed bodies, invalid and folded input are rejected.
        box=o3d.geometry.TriangleMesh.create_box(.01,.01,.01)
        rejected(lambda:thickness.offset(np.asarray(box.vertices),np.asarray(box.triangles)))
        rejected(lambda:thickness.offset(v,np.array([[0,1,9]])))
        rejected(lambda:thickness.offset(np.r_[v,v+[1,0,0]],np.r_[t,t+4]))
        bad=v.copy();bad[0]=float('nan');rejected(lambda:thickness.offset(bad,t))
        # A spherical cap offset past its centre crosses itself or degenerates.
        ball=o3d.geometry.TriangleMesh.create_sphere(.002,resolution=8)
        tri=np.asarray(ball.triangles);tri=tri[np.asarray(ball.vertices)[tri].mean(axis=1)[:,2]>.0001]
        rejected(lambda:thickness.offset(np.asarray(ball.vertices),tri,2,'backward'))


def test_thickness_settings_bound_work_and_source_identity():
    base=dict(mesh_version='123')
    for extra in [dict(mm=0),dict(mm=True),dict(mm=21),dict(mm=float('nan')),dict(detail_faces=123),dict(direction='scale'),dict(mesh_version='bad')]:
        rejected(lambda:thickness.settings(dict(base,**extra)))
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp);source=make_session(root,'source-scan');patch_mesh(source)
        before=hashes(source);out=root/'preview'
        rule=dict(mesh_version=view3d.mesh_version(source/'mesh.ply'),mm=5,detail_faces=0)
        report=thickness.generate(source,rule,out)
        assert report['triangles']==12 and report['deviation']['sampled_max_mm']<.001
        assert hashes(source)==before
        rejected(lambda:thickness.generate(source,dict(rule,mesh_version='1'),out))
        stl=(out/'thickened.stl').read_bytes();assert len(stl)==84+50*12
        assert report['source_hash']==hashlib.sha256((source/'mesh.ply').read_bytes()).hexdigest()


def test_saved_shell_preserves_scan_undo_redo_and_retires_when_source_changes():
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp);source=make_session(root,'source-scan');patch_mesh(source)
        original=hashes(source);copy=root/'edited-scan';edit_session.clone(source,copy,alignment.version(source))
        rule=dict(mesh_version=view3d.mesh_version(copy/'mesh.ply'),source_hash=original['mesh.ply'],mm=5)
        edit_session.edit(copy,'thicken',rule)
        report=thickness.available(copy);assert report and report['mm']==5
        assert (copy/'mesh.ply').read_bytes()==(source/'mesh.ply').read_bytes()
        assert (copy/'cloud.ply').read_bytes()==(source/'cloud.ply').read_bytes()
        assert hashes(source)==original
        edit_session.edit(copy,'undo');assert not thickness.available(copy)
        edit_session.edit(copy,'redo');assert thickness.available(copy)
        before=hashes(copy);rejected(lambda:edit_session.edit(copy,'thicken',dict(rule,source_hash='0'*64)));assert hashes(copy)==before
        # Regeneration/smoothing/island cleanup share this retirement path.
        mesh_exports.retire(copy);assert not any((copy/name).exists() for name in thickness.NAMES)
        assert not thickness.available(copy) and hashes(source)==original


def test_cad_step_roundtrip_and_actual_boolean_subtraction():
    backend=thickness.freecad_backend()
    if not backend:return
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp);source=make_session(root,'source-scan');patch_mesh(source)
        original=hashes(source);copy=root/'edited-scan';edit_session.clone(source,copy,alignment.version(source))
        edit_session.edit(copy,'thicken',dict(mesh_version=view3d.mesh_version(copy/'mesh.ply'),source_hash=original['mesh.ply'],step=True))
        report=thickness.available(copy);assert report['step_available'] and report['step']['valid']
        code="""import sys,json
sys.path.insert(0,sys.argv[1])
import FreeCAD,Part
cutting=Part.Shape();cutting.read(sys.argv[2])
block=Part.makeBox(20,20,10,FreeCAD.Vector(0,0,244))
result=block.cut(cutting)
assert result.isValid() and len(result.Solids)==2
assert abs(result.Volume-2000)<.001
print('Valid CAD subtraction, volume 2000 mm3')
"""
        result=subprocess.run([backend['executable'],'-c',code,backend['library'],str(copy/'thickened.step')],capture_output=True,text=True,timeout=30)
        assert result.returncode==0,result.stdout+result.stderr
        saved_step=(copy/'thickened.step').read_bytes()
        edit_session.edit(copy,'undo');assert not (copy/'thickened.step').exists()
        edit_session.edit(copy,'redo');assert (copy/'thickened.step').read_bytes()==saved_step
        assert hashes(source)==original


def test_preview_routes_and_source_bound_downloads_are_paired_stale_and_busy_guarded():
    from test_webapp import running_service,client
    with running_service() as (service,base):
        source=make_session(frames.CAPTURES,'source-scan');patch_mesh(source);before=hashes(source)
        service.retry_at=float('inf');service.demo=False
        request=client(base);guest=client(base,paired=False)
        def command(action,**data):
            state=service.state();return request('/api/command',dict(action=action,instance=state['instance'],revision=state['revision'],**data))
        def finish():
            for _ in range(250):
                state=service.state()
                if not state['processing']:break
                time.sleep(.05)
            assert not state['job_failed'],state.get('job_result')
        for url in ['/api/thickness/result?job=test','/api/thickness/mesh.bin?job=test','/model/thickened.step?name=test&version=test']:
            assert guest(url)[0]==401
        assert command('open',name=source.name)[0]==200;finish()
        info=json.loads(request('/model/info.json')[1]);rule=dict(mesh_version=info['mesh'])
        data=dict(name=info['name'],model_version=info['version'],operation='preview-thickness',rule=rule)
        with patch.object(service,'processing',SimpleNamespace(poll=lambda:None)):
            assert command('edit-operation',**data)[0]==409
        assert command('edit-operation',**dict(data,rule=dict(mesh_version='1')))[0]==409
        status,body,_=command('edit-operation',**data);assert status==200
        job=json.loads(body)['job'];finish()
        result=json.loads(request('/api/thickness/result?job='+job)[1]);assert result['report']['mm']==5
        assert request('/api/thickness/mesh.bin?job='+job)[0]==200 and hashes(source)==before
        assert request('/api/thickness/result?job=old')[0]==404
        # A stale original selection cannot edit the prepared working copy.
        assert command('edit-operation',**dict(data,name=source.name,operation='thicken',rule=dict(rule,source_hash=before['mesh.ply'])))[0]==409
        copy=source.with_name('edited-scan');edit_session.clone(source,copy,alignment.version(source))
        assert command('open',name=copy.name)[0]==200;finish()
        assert request('/api/thickness/mesh.bin?job='+job)[0]==409
        info=json.loads(request('/model/info.json')[1])
        assert command('edit-operation',name=copy.name,model_version=info['version'],operation='thicken',rule=dict(rule,source_hash=before['mesh.ply']))[0]==200
        finish();report=json.loads(request('/model/info.json')[1])['thickening']
        query='?name='+copy.name+'&version='+report['version']
        assert request('/model/thickened.stl'+query)[0]==200
        assert request('/model/thickened.bin'+query)[0]==200
        assert request('/model/thickened.step'+query)[0]==404
        assert request('/model/thickened.stl?name=other&version='+report['version'])[0]==409
        (copy/'mesh.ply').touch()
        assert request('/model/thickened.stl'+query)[0]==409
        assert hashes(source)==before
