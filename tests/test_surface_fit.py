"""Spline mathematics, error reporting, true CAD geometry and reversible host integration."""
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
import time
from types import SimpleNamespace
from unittest.mock import patch
import numpy as np
from tribuutscan import alignment,edit_session,frames,mesh_exports,pointcloud,surface_fit,thickness,view3d
from test_alignment import make_session,hashes,rejected


def scan(directory,noise=0):
    x,y=np.meshgrid(np.linspace(-20,20,31),np.linspace(-15,15,27));z=200+.002*x*x+.003*y*y
    if noise:z+=np.random.default_rng(12).normal(0,noise,z.shape)
    xyz=np.column_stack([x.ravel(),y.ravel(),z.ravel()])/1000
    pointcloud.write_ply(directory/'cloud.ply',xyz,np.full(xyz.shape,150,np.uint8))
    return xyz


def rule(directory,**changes):
    return surface_fit.settings(dict(region=dict(kind='box',center=[0,0,.2],half=[.1,.1,.1]),
                                     cloud_version=view3d.mesh_version(directory/'cloud.ply'),**changes))


def test_cubic_basis_and_convex_envelope():
    for n in (4,6,10):
        u=np.linspace(0,1,101);b=surface_fit.basis(u,n)
        assert b.shape==(101,n) and np.allclose(b.sum(axis=1),1) and (b>=0).all()
        knots=surface_fit.knot_vector(n);g=np.array([knots[i+1:i+4].mean() for i in range(n)])
        assert np.allclose(b@g,u) and b[0,0]==1 and b[-1,-1]==1
    outline=surface_fit.convex_outline(np.array([[0,0],[1,0],[1,1],[0,1],[.5,.5],[0,0]]))
    assert len(outline)==4


def test_surface_fit_holds_out_points_reduces_noise_and_rejects_ambiguous_patches():
    with tempfile.TemporaryDirectory() as tmp:
        p=Path(tmp);xyz=scan(p,.03);r=rule(p)
        model,report,samples,colours=surface_fit.fit_points(xyz,r)
        assert model['degree']==3 and np.asarray(model['poles_mm']).shape==(6,6,3)
        assert report['training']['samples']+report['validation']['samples']==len(xyz)
        assert report['validation']['rms_mm']<.06 and report['validation']['within_percent']>90
        assert len(samples)==len(colours)==len(xyz)
        flat=xyz.copy();flat[:,2]=.2
        _,plane,_,_=surface_fit.fit_points(flat,rule(p,kind='plane'))
        assert plane['validation']['max_mm']<1e-8
        rejected(lambda:surface_fit.fit_points(xyz[:10],r))
        line=np.column_stack([np.linspace(0,1,100),np.zeros(100),np.zeros(100)])
        rejected(lambda:surface_fit.fit_points(line,r))
        normals=np.tile([0,0,1.],(len(xyz),1));normals[::2]*=-1
        rejected(lambda:surface_fit.fit_points(xyz,r,normals))
        for field,value in [('controls',True),('controls',11),('smoothness',float('nan')),('mm',.01),('direction','symmetric'),('cloud_version','bad')]:
            bad=dict(r);bad[field]=value;rejected(lambda:surface_fit.settings(bad))


def test_smooth_step_is_bspline_and_can_be_thickened_and_subtracted():
    backend=thickness.freecad_backend()
    if not backend:return
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp);source=make_session(root,'source-scan');scan(source)
        before=hashes(source);out=root/'preview'
        report=surface_fit.generate(source,rule(source,mm=5),out)
        assert report['surface_type']=='BSplineSurface' and report['body_available'] and report['body_valid']
        assert report['body_faces']<100 and 5000<report['volume_mm3']<7500
        assert report['validation']['rms_mm']<.06 and hashes(source)==before
        code="""import sys
sys.path.insert(0,sys.argv[1])
import FreeCAD,Part
shape=Part.Shape();shape.read(sys.argv[2])
block=Part.makeBox(60,50,20,FreeCAD.Vector(-30,-25,190))
result=block.cut(shape)
assert result.isValid() and abs(result.Volume-(60000-shape.Volume))<.01
print('Smooth fitted STEP Boolean verified')
"""
        result=subprocess.run([backend['executable'],'-c',code,backend['library'],str(out/'fitted-body.step')],capture_output=True,text=True,timeout=30)
        assert result.returncode==0,result.stdout+result.stderr
        plane=surface_fit.generate(source,rule(source,kind='plane'),root/'plane')
        assert plane['surface_type']=='Plane' and not plane['body_available']


def test_fitted_exports_history_stale_source_and_retirement():
    if not thickness.freecad_backend():return
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp);source=make_session(root,'source-scan');scan(source)
        before=hashes(source);copy=root/'edited-scan';edit_session.clone(source,copy,alignment.version(source))
        spec=dict(rule(copy,mm=5),source_hash=before['cloud.ply'])
        edit_session.edit(copy,'fit-surface',spec)
        assert surface_fit.available(copy)['body_available'] and hashes(source)==before
        assert (copy/'cloud.ply').read_bytes()==(source/'cloud.ply').read_bytes()
        assert (copy/'merged.npz').read_bytes()==(source/'merged.npz').read_bytes()
        body=(copy/'fitted-body.step').read_bytes()
        edit_session.edit(copy,'undo');assert not surface_fit.available(copy)
        edit_session.edit(copy,'redo');assert (copy/'fitted-body.step').read_bytes()==body
        unchanged=hashes(copy)
        rejected(lambda:edit_session.edit(copy,'fit-surface',dict(spec,source_hash='0'*64)))
        assert hashes(copy)==unchanged
        mesh_exports.retire(copy);assert not any((copy/name).exists() for name in surface_fit.NAMES)
        assert not surface_fit.available(copy)


def test_paired_preview_source_identity_and_real_save_worker():
    if not thickness.freecad_backend():return
    from test_webapp import running_service,client
    with running_service() as (service,base):
        source=make_session(frames.CAPTURES,'source-scan');scan(source);before=hashes(source)
        service.retry_at=float('inf');service.demo=False;request=client(base);guest=client(base,paired=False)
        def command(action,**data):
            state=service.state();return request('/api/command',dict(action=action,instance=state['instance'],revision=state['revision'],**data))
        def finish():
            for _ in range(500):
                state=service.state()
                if not state['processing']:break
                time.sleep(.05)
            assert not state['job_failed'],state.get('job_result')
        assert guest('/api/surface-fit/result?job=test')[0]==401
        assert guest('/model/fitted.step?name=x&version=x')[0]==401
        assert command('open',name=source.name)[0]==200
        info=json.loads(request('/model/info.json')[1]);r=rule(source)
        data=dict(name=source.name,model_version=info['version'],operation='preview-surface-fit',rule=r)
        with patch.object(service,'processing',SimpleNamespace(poll=lambda:None)):
            assert command('edit-operation',**data)[0]==409
        assert command('edit-operation',**dict(data,rule=dict(r,cloud_version='1')))[0]==409
        status,body,_=command('edit-operation',**data);assert status==200
        job=json.loads(body)['job'];finish()
        result=json.loads(request('/api/surface-fit/result?job='+job)[1]);assert result['report']['surface_type']=='BSplineSurface'
        assert request('/api/surface-fit/surface.bin?job='+job)[0]==200
        assert request('/api/surface-fit/error.bin?job='+job)[0]==200
        assert request('/api/surface-fit/result?job=old')[0]==404 and hashes(source)==before
        copy=source.with_name('edited-scan');edit_session.clone(source,copy,alignment.version(source))
        assert command('open',name=copy.name)[0]==200
        assert request('/api/surface-fit/surface.bin?job='+job)[0]==409
        info=json.loads(request('/model/info.json')[1])
        assert command('edit-operation',name=copy.name,model_version=info['version'],operation='fit-surface',rule=dict(r,source_hash=before['cloud.ply']))[0]==200
        finish();info=json.loads(request('/model/info.json')[1]);report=info['surface_fit']
        query='?name='+copy.name+'&version='+report['version']
        assert request('/model/fitted.step'+query)[0]==200
        assert request('/model/fitted.bin'+query)[0]==200
        definition=json.loads(request('/model/fitted.json'+query)[1]);assert definition['rule']['kind']=='bspline' and definition['model']['degree']==3
        assert request('/model/fitted-body.step'+query)[0]==404
        assert request('/model/fitted.step?name=other&version='+report['version'])[0]==409
        (copy/'cloud.ply').touch()
        assert request('/model/fitted.step'+query)[0]==409 and hashes(source)==before
