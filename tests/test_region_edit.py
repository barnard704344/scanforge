"""Local selections, mesh smoothing, transactional history and guarded browser commands."""
import json
from pathlib import Path
import tempfile
import time
from unittest.mock import patch

import numpy as np
from tribuutscan import alignment, cleanup, edit_session, frames, pointcloud, region_edit, view3d
from test_alignment import make_session, hashes, rejected


def brush():
    return dict(kind='brush', stamps=[[0,0,0,.011],[0,0,0,-.002]])


def test_regions_use_viewer_metres_and_ordered_brush_erase_with_fusion_axes():
    xyz=np.array([[0,0,0],[.01,0,0],[.03,0,0],[0,.02,0],[0,0,.02]])
    rules=[(brush(),[0,1,0,0,0]),
           (dict(kind='box',center=[0,0,0],half=[.015,.01,.01]),[1,1,0,0,0]),
           (dict(kind='cylinder',center=[0,0,0],axis=[0,2,0],radius=.015,half_length=.03),[1,1,0,1,0]),
           (dict(kind='plane',normal=[0,0,1],offset=.01),[1,1,1,1,0])]
    for rule,expected in rules:
        valid=cleanup.validate(rule)
        assert cleanup.selected(xyz,valid).tolist()==list(map(bool,expected))
        assert cleanup.keep(xyz*[1000,-1000,-1000],[valid]).tolist()==list(map(lambda v:not v,expected))
        if rule['kind']!='brush':
            inverse=cleanup.validate(dict(rule,invert=True))
            assert cleanup.selected(xyz,inverse).tolist()==list(map(lambda v:not v,expected))
    for rule in [dict(kind='brush',stamps=[]),dict(kind='brush',stamps=[[0,0,0,0]]),
                 dict(kind='brush',stamps=[[0,0,0,.01]]*97),dict(kind='plane',normal=[0,0,0],offset=0),
                 dict(kind='box',center=[0,0,0],half=[1,-1,1]),dict(kind='plane',normal=[0,1,0],offset=float('nan'))]:
        rejected(lambda:cleanup.validate(rule))


def grid(directory):
    x,y=np.meshgrid(np.linspace(-.02,.02,21),np.linspace(-.02,.02,21))
    z=.0004*np.sin(np.arange(x.size)*1.7).reshape(x.shape)
    xyz=np.column_stack([x.ravel(),y.ravel(),z.ravel()])
    triangles=[]
    for row in range(20):
        for col in range(20):
            a=row*21+col;triangles.extend([[a,a+1,a+21],[a+1,a+22,a+21]])
    triangles=np.asarray(triangles,np.int32);rgb=np.full((len(xyz),3),130,np.uint8)
    pointcloud.write_mesh_ply(directory/'mesh.ply',xyz,rgb,triangles,normals=np.tile([0,0,1],(len(xyz),1)))
    return xyz,triangles


def test_smoothing_reduces_noise_keeps_rims_and_caps_movement():
    with tempfile.TemporaryDirectory() as tmp:
        xyz,t=grid(Path(tmp));mask=np.abs(xyz[:,0])<.016
        result,movable=region_edit.smooth(xyz,t,mask,iterations=8,strength=.4,max_mm=.15)
        assert movable.sum()>0 and np.array_equal(result[~movable],xyz[~movable])
        assert result[movable,2].std()<xyz[movable,2].std()
        assert np.linalg.norm(result-xyz,axis=1).max()<=.000150000001
        assert not movable.reshape(21,21)[[0,-1]].any()
        # A cube consists entirely of sharp creases; do not round its corners.
        from test_islands import mesh
        source=Path(tmp);mesh(source);rec,tri=view3d.read_ply(source/'mesh.ply',faces=True)
        q=np.column_stack([rec[k] for k in ('x','y','z')])
        rejected(lambda:region_edit.smooth(q,tri,np.ones(len(q),bool)))


def test_named_regions_and_mesh_smoothing_are_undoable_and_preserve_originals():
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp);source=make_session(root,'source-scan');grid(source)
        (source/'mesh.stl').write_bytes(b'old STL');(source/'solid.ply').write_bytes(b'old solid')
        original=hashes(source);copy=root/'edited-scan';edit_session.clone(source,copy,alignment.version(source))
        region=dict(kind='box',center=[0,0,0],half=[.015,.015,.005])
        edit_session.edit(copy,'save-region',dict(name='Mounting face',region=region))
        saved=region_edit.regions(copy);assert len(saved)==1 and saved[0]['name']=='Mounting face'
        # Reprocessing can rewrite session metadata; the catalogue still comes from regions.json.
        session=json.loads((copy/'session.json').read_text());session.pop('saved_regions');(copy/'session.json').write_text(json.dumps(session))
        assert view3d.FileSource(copy).current()[2]['session']['saved_regions'][0]['name']=='Mounting face'
        version=view3d.mesh_version(copy/'mesh.ply');before=view3d.read_ply(copy/'mesh.ply')
        edit_session.edit(copy,'smooth-region',dict(region=region,mesh_version=version,max_mm=.1))
        after,tri=view3d.read_ply(copy/'mesh.ply',faces=True)
        assert len(after)==len(before) and len(tri)==800
        assert np.array_equal(after['red'],before['red']) and not np.array_equal(after['z'],before['z'])
        assert (copy/'cloud.ply').read_bytes()==(source/'cloud.ply').read_bytes()
        assert not (copy/'mesh.stl').exists() and not (copy/'solid.ply').exists()
        assert hashes(source)==original
        rejected(lambda:edit_session.edit(copy,'smooth-region',dict(region=region,mesh_version=version)))
        edit_session.edit(copy,'undo');assert view3d.read_ply(copy/'mesh.ply').tobytes()==before.tobytes()
        assert (copy/'mesh.stl').read_bytes()==b'old STL'
        edit_session.edit(copy,'redo');assert view3d.read_ply(copy/'mesh.ply').tobytes()==after.tobytes()
        edit_session.edit(copy,'remove-region',dict(id=saved[0]['id']));assert not region_edit.regions(copy)
        edit_session.edit(copy,'undo');assert region_edit.regions(copy)==saved
        assert hashes(source)==original


def test_primitive_cuts_survive_saved_rebuild_and_reject_emptying_scan():
    from tribuutscan import cloud
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp);source=make_session(root,'source-scan');copy=root/'edited-scan'
        edit_session.clone(source,copy,alignment.version(source))
        region=dict(kind='plane',normal=[1,0,0],offset=.007)
        edit_session.edit(copy,'delete-region',region)
        reduced=len(view3d.read_ply(copy/'cloud.ply'));assert 0<reduced<len(view3d.read_ply(source/'cloud.ply'))
        sc=cloud.Scanner.restore(copy,log=lambda *_:None)
        try:
            assert sc.cleanup[0]['kind']=='plane'
            sc.remerge({});assert len(sc.output_cloud().points(3)[0])==reduced
        finally:sc.discard()
        before=hashes(copy)
        rejected(lambda:edit_session.edit(copy,'delete-region',dict(region,offset=10)))
        assert hashes(copy)==before


def test_region_api_checks_pairing_busy_stale_mesh_and_runs_real_worker():
    from test_webapp import running_service,client
    from types import SimpleNamespace
    with running_service() as (service,base):
        source=make_session(frames.CAPTURES,'source-scan');grid(source);copy=source.with_name('edited-scan')
        edit_session.clone(source,copy,alignment.version(source));service.retry_at=float('inf');service.demo=False
        request=client(base);guest=client(base,paired=False)
        def command(action,**data):
            state=service.state();return request('/api/command',dict(action=action,instance=state['instance'],revision=state['revision'],**data))
        assert guest('/model/regions.json')[0]==401
        assert command('open',name=copy.name)[0]==200
        for _ in range(150):
            if not service.state()['processing']:break
            time.sleep(.1)
        assert not service.state()['job_failed'],service.state().get('job_result')
        info=json.loads(request('/model/info.json')[1]);region=dict(kind='plane',normal=[0,1,0],offset=0)
        data=dict(name=copy.name,model_version=info['version'],operation='save-region',rule=dict(name='Top',region=region))
        assert command('edit-operation',**dict(data,model_version='stale'))[0]==409
        with patch.object(service,'processing',SimpleNamespace(poll=lambda:None)):
            assert command('edit-operation',**data)[0]==409
        assert command('edit-operation',**data)[0]==200
        for _ in range(150):
            state=service.state()
            if not state['processing']:break
            time.sleep(.1)
        assert not state['job_failed'],state.get('job_result')
        assert json.loads(request('/model/regions.json')[1])['regions'][0]['name']=='Top'
        assert request('/model/region-tools.js')[0]==200
        info=json.loads(request('/model/info.json')[1])
        data.update(model_version=info['version'],operation='smooth-region',rule=dict(region=region,mesh_version='123'))
        assert command('edit-operation',**data)[0]==409
        data['rule']['mesh_version']=info['mesh'];data['rule']['iterations']=float('nan')
        assert command('edit-operation',**data)[0]==400
