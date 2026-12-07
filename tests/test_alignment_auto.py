"""Global pose recovery and the boundaries around asynchronous preview jobs."""
import json
from pathlib import Path
import subprocess
import tempfile
import time
from unittest.mock import patch
import numpy as np
from tribuutscan import alignment, alignment_auto, frames, webapp
from test_alignment import hashes, rejected
from test_alignment_refine import surfaces, surface_session


def global_pair():
    reference,_,_=surfaces(5000)
    reference[:,2]+=.012*np.sin(reference[:,0]*80+reference[:,1]*60)+.008*np.cos(reference[:,1]*130+reference[:,2]*110)
    reference[:500]+=[.025,.013,.01]
    x,y,z=np.radians([48,-28,73])
    rx=np.array([[1,0,0],[0,np.cos(x),-np.sin(x)],[0,np.sin(x),np.cos(x)]])
    ry=np.array([[np.cos(y),0,np.sin(y)],[0,1,0],[-np.sin(y),0,np.cos(y)]])
    rz=np.array([[np.cos(z),-np.sin(z),0],[np.sin(z),np.cos(z),0],[0,0,1]])
    expected=np.eye(4);expected[:3,:3]=rz@ry@rx;expected[:3,3]=[.15,-.06,.09]
    moving=(reference-expected[:3,3])@expected[:3,:3]
    return reference,moving,expected


def test_global_recovers_large_rotation_translation_partial_overlap_and_noise():
    a,b,expected=global_pair();rng=np.random.default_rng(8)
    b=b[a[:,0]>-.035];b+=rng.normal(0,.00008,b.shape)
    a=a[a[:,0]<.04];originals=a.copy(),b.copy()
    result=alignment_auto.register(a,b,'open3d',log=lambda *_:None)
    recovered=np.asarray(result['transform'])
    assert np.allclose(recovered[:3,3],expected[:3,3],atol=.0005),recovered
    assert np.linalg.norm(recovered[:3,:3]-expected[:3,:3])<.01
    assert result['after_overlap']>.6 and result['reference_overlap']>.6
    assert np.array_equal(a,originals[0]) and np.array_equal(b,originals[1])


def test_auto_falls_back_when_opengr_unavailable_and_explicit_engine_reports_error():
    a,b,expected=global_pair()
    with patch.object(alignment_auto,'opengr_binary',return_value=None):
        result=alignment_auto.register(a,b,'auto',log=lambda *_:None)
        assert np.allclose(result['transform'],expected,atol=.0001) and result['warnings']
        rejected(lambda:alignment_auto.register(a,b,'opengr',log=lambda *_:None))
    for engine,overlap in [('unknown',.4),('auto',.1),('auto',True),('auto',float('nan'))]:
        rejected(lambda:alignment_auto.settings(engine,overlap))
    rejected(lambda:alignment_auto.register(a[:5],b[:5]))


def test_planar_geometry_does_not_generate_a_false_success():
    x,y=np.meshgrid(np.linspace(-.05,.05,35),np.linspace(-.05,.05,35))
    plane=np.column_stack([x.ravel(),y.ravel(),np.zeros(x.size)])
    rejected(lambda:alignment_auto.register(plane,plane+[0,0,.001],'open3d',log=lambda *_:None))


def test_opengr_parser_validates_rounding_direction_and_timeout():
    with tempfile.TemporaryDirectory() as tmp:
        p=Path(tmp)/'matrix.txt';a,b,expected=global_pair()
        def write(m):p.write_text('VERSION\t=\t1\nMATRIX\t=\n'+'\n'.join(' '.join(f'{v:.6f}' for v in row) for row in m)+'\n')
        write(expected);assert np.allclose(alignment_auto.matrix_file(p),expected,atol=1e-6)
        for m in [np.diag([2.,1,1,1]),np.diag([-1.,1,1,1]),np.full((4,4),float('nan'))]:
            write(m);rejected(lambda:alignment_auto.matrix_file(p))
        p.write_text('garbage');rejected(lambda:alignment_auto.matrix_file(p))
    import open3d as o3d
    clouds=[o3d.geometry.PointCloud(o3d.utility.Vector3dVector(p)) for p in (a,b)]
    with patch.object(alignment_auto,'opengr_binary',return_value='/fake/Super4PCS'),patch.object(alignment_auto.subprocess,'run',side_effect=subprocess.TimeoutExpired('Super4PCS',1)):
        rejected(lambda:alignment_auto.super4pcs(*clouds,.003,.4,seconds=1))
    # Exercise the native adapter when the optional build exists, including its PLY float types.
    if alignment_auto.opengr_binary():
        matrix=alignment_auto.super4pcs(*clouds,.0015,.8,seconds=6)
        # Coarse native output is then checked/refined, not trusted as a finished alignment.
        from tribuutscan import alignment_refine
        result=alignment_refine.refine(a,b,matrix,10)
        assert np.allclose(result['transform'],expected,atol=.001),result


def test_auto_worker_preserves_sources_and_rejects_stale_results():
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp);a,b,expected=global_pair()
        first,second=surface_session(root,'a-scan',a),surface_session(root,'b-scan',b)
        before=hashes(first),hashes(second)
        spec=dict(reference=str(first),moving=str(second),versions=[alignment.version(first),alignment.version(second)],engine='open3d')
        result=alignment_auto.run(spec)
        assert np.allclose(result['transform'],expected,atol=.0001)
        assert (hashes(first),hashes(second))==before
        rejected(lambda:alignment_auto.run({**spec,'versions':['old','old']}))
        def changed(*args,**kw):
            p=first/'session.json';p.write_text(p.read_text()+'\n');return {}
        with patch.object(alignment_auto,'register',side_effect=changed):rejected(lambda:alignment_auto.run(spec))


def test_auto_api_pairs_guards_busy_invalid_and_stale_and_returns_preview_only():
    from test_webapp import running_service,client
    with running_service() as (service,base):
        request=client(base)
        def command(**data):
            state=service.state();return request('/api/command',dict(action='alignment-auto',instance=state['instance'],revision=state['revision'],**data))
        assert client(base,paired=False)('/api/command',dict(action='alignment-auto'))[0]==401
        assert command()[0]==409
        service.retry_at=float('inf');service.demo=False
        a,b,expected=global_pair()
        first,second=surface_session(frames.CAPTURES,'a-scan',a),surface_session(frames.CAPTURES,'b-scan',b)
        spec=dict(reference=first.name,moving=second.name,versions=[alignment.version(first),alignment.version(second)],engine='open3d')
        assert command(**{**spec,'versions':['stale','stale']})[0]==409
        assert command(**{**spec,'engine':'bad'})[0]==400
        before=hashes(first),hashes(second)
        with patch.object(webapp.core,'mesh_scope',return_value=[]):
            code,body,_=command(**spec);assert code==200,body
            assert command(**spec)[0]==409
            deadline=time.monotonic()+20
            while time.monotonic()<deadline:
                state=json.loads(request('/api/state')[1])
                if not state['processing']:break
                time.sleep(.03)
            else:raise AssertionError('Automatic worker did not finish')
        proposal=state['alignment_refinement']
        assert proposal['job']==json.loads(body)['job'] and not proposal['pending'],state
        assert np.allclose(proposal['result']['transform'],expected,atol=.0001),state
        assert (hashes(first),hashes(second))==before
        assert not list(frames.CAPTURES.glob('*-aligned-*-scan'))
