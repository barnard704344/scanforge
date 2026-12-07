"""Narrow surfaces survive meshing; flying pixels, speckle and transient returns do not."""
from contextlib import contextmanager
import numpy as np
from tribuutscan import calib, prep, fusion, gpu


@contextmanager
def camera():
    before = calib.CAMERA.spec, calib.CAMERA.mode
    calib.use({**calib.ESTIMATES, 'size': [128, 96],
               'depth': {'fx': 1000., 'fy': 1000., 'cx': 63.5, 'cy': 47.5,
                         'dist': [.02, -.01, 0, 0, 0]}})
    try:
        yield calib.CAMERA
    finally:
        calib.use(before[0]); calib.use_mode(before[1])


def raw(z):
    return np.where(z > 0, calib.CAMERA.raw_from_mm(np.maximum(z, 1)), 0).astype(np.float32)


def test_narrow_surfaces_and_discontinuities_are_preserved_without_interpolating_depth():
    with camera():
        for background in (0., 290.):
            z = np.full((96, 128), background)
            z[:, 63:65] = 250.
            frame = raw(z)
            out = prep.clean_mesh(frame)
            assert (out[10:-10, 63:65] == frame[10:-10, 63:65]).all()
            assert not prep.clean(frame)[10:-10, 63:65].any()
            assert np.array_equal(out[out > 0], frame[out > 0])
        # A shallow raised rib and adjoining face are both measured, not smoothed together.
        z = np.full((96, 128), 250.); z[:, 63:65] = 249.
        out = prep.clean_mesh(raw(z))
        assert (out[10:-10, 63:65] > 0).all()
        assert np.max(abs(calib.CAMERA.depth_mm(out[10:-10, 63:65])-249)) < .001


def test_flying_pixels_sparse_clusters_invalid_depth_and_grazing_noise_are_rejected():
    with camera():
        z = np.full((96, 128), 250.); z[:, 65:] = 290.; z[:, 64] = 270.
        out = prep.clean_mesh(raw(z))
        assert not out[10:-10, 64].any()
        assert (out[10:-10, 63] > 0).all() and (out[10:-10, 65] > 0).all()
        z = np.zeros((96, 128)); z[20:22, 20:22] = 250.; z[40, 40] = 250.
        assert not prep.clean_mesh(raw(z)).any()
        z[:] = 0; z[20:25, 20:25] = 100.; z[40:45, 40:45] = 400.
        frame=raw(z); frame[60,60]=np.nan; frame[61,61]=np.inf
        assert not prep.clean_mesh(frame).any()
        # A nearly edge-on plane, with same-surface neighbours, is still rejected.
        v,u=np.mgrid[:96,:128]; rays=(u-63.5)/1000
        z=250/(1-rays*np.tan(np.radians(85)))
        assert not prep.clean_mesh(raw(z))[20:-20,55:72].any()


def test_repeated_narrow_surface_fuses_but_one_frame_blobs_do_not():
    with camera():
        for spacing in (.25, .125):
            engine=fusion.Engine(calib.CAMERA.intrinsic_matrix(),voxel_mm=spacing,blocks=2000)
            for index in range(4):
                z=np.zeros((96,128)); z[:,63:65]=250.
                z[20+index*15:25+index*15,15:20]=220. # a different isolated return each frame
                depth,rgb=fusion.frame_images({'depth':raw(z),'color':np.full((96,128,3),128,np.uint8)},cleaner=prep.clean_mesh)
                engine.integrate(depth,rgb,np.eye(4))
            vertices,triangles,colours=engine.mesh(min_weight=4)
            assert len(triangles)>50
            assert np.max(abs(vertices[:,2]-250))<.05 # no transient 220 mm surface
            assert np.ptp(vertices[:,0])<1 and np.ptp(vertices[:,1])>15


def test_small_observed_component_is_retained_and_explicit_cleanup_still_applies():
    v=np.array([[0,0,0],[10,0,0],[0,10,0],[20,0,0],[20.5,0,0],[20,.5,0],
                [30,0,0],[30.01,0,0],[30,.01,0]],float)
    t=np.array([[0,1,2],[3,4,5],[6,7,8]])
    class Surface:
        voxel_mm=.25
        def mesh(self,weight):
            assert weight==4
            return v,t,np.full(v.shape,128,np.uint8)
    report={}
    result,faces,_=fusion.extract(Surface(),component_report=report)
    assert len(faces)==2 and len(result)==6
    assert report['rejected_components']==1 and report['min_area_mm2']==.0625
    result,faces,_=fusion.extract(Surface(),lambda points:points[:,0]<15)
    assert len(faces)==1 and len(result)==3


def test_native_gpu_mesh_filter_matches_cpu_and_keeps_legacy_tracking_filter():
    from tribuutscan import gpu_wgpu
    adapters=gpu_wgpu.adapters()
    if not adapters:return
    kind='cpu' if 'cpu' in adapters else 'gpu'
    with camera():
        z=np.zeros((96,128));z[:,:40]=250.;z[:,40]=270.;z[:,41:50]=290.
        z[:,63:65]=250.;z[20:22,80:82]=250.;z[40:48,90:98]=250.
        frame=raw(z); frame[30:33,10:12]=0
        labels=np.ones((12,16),np.uint8);labels[:3,:3]=0
        mask=fusion.label_mask(labels,8,frame.shape)
        pin=fusion.Pinhole()
        yuyv=np.full(128*96*2,128,np.uint8).tobytes()
        for detail,cleaner in ((False,prep.clean),(True,prep.clean_mesh)):
            expected,_=fusion.frame_images({'depth':frame,'color':np.full((96,128,3),128,np.uint8)},mask,cleaner=cleaner)
            with gpu_wgpu.Engine(gpu.Layout([-30,-30,180],[30,30,320],capacity=2000),pin.K,
                                  (128,96),kind,timestamps=False) as e:
                e.set_camera(calib.CAMERA,pin.index,mesh_detail=detail)
                e.fuse_frame({'depth':frame,'yuyv':yuyv},labels,np.eye(4))
                actual,_=e.prepared()
                assert np.array_equal(actual>0,pin(expected)>0)
                assert np.max(abs(actual-pin(expected)))<.001
