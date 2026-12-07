"""Offline capacity loss must trigger complete replay, never a lower-resolution export."""
from unittest.mock import patch
import numpy as np
from tribuutscan import calib, fusion, gpu


def test_exhausted_native_volume_replays_on_cpu_at_identical_resolution():
    from tribuutscan import gpu_wgpu
    adapters = gpu_wgpu.adapters()
    if not adapters:
        return
    kind = 'cpu' if 'cpu' in adapters else 'gpu'
    before = calib.CAMERA.spec, calib.CAMERA.mode
    native = []
    opened = []
    real_open = fusion.open_engine
    w, h = 160, 100
    spec = {**calib.ESTIMATES, 'size': [w, h],
            'depth': {'fx': 120., 'fy': 120., 'cx': 80., 'cy': 50.}}
    calls = []
    masked = []
    def items():
        calls.append(True)
        raw = np.full((h, w), calib.CAMERA.raw_from_mm(250.), np.float32)
        for i in range(4):
            yield {'depth': raw, 'color': np.full((h, w, 3), 128, np.uint8), '_scan_index': i}, np.eye(4), None
    def source_mask(index, world):
        masked.append(index)
        return world[:, 0] >= 0
    def limited(K, size, voxel, trunc, far, bounds, log):
        opened.append((voxel, bounds))
        if bounds is None:
            return real_open(K, size, voxel, trunc, far, None, log)
        engine = gpu_wgpu.Engine(gpu.Layout(*bounds, voxel_mm=voxel, capacity=50),
                                 K, size, kind, far, timestamps=False)
        native.append(engine)
        return engine
    engine = None
    try:
        calib.use(spec)
        with patch.object(fusion, 'open_engine', limited):
            engine, timing, fallback = fusion.fuse_complete(items, voxel_mm=.25,
                bounds=([-150, -100, 200], [150, 100, 300]), source_mask=source_mask, log=lambda _: None)
        assert len(calls) == 2 and [v for v, _ in opened] == [.25, .25]
        assert opened[-1][1] is None and engine.name == 'open3d-cpu'
        assert fallback['pool_full_refused'] > 0 and native[0].device is None
        assert masked == [0, 1, 2, 3, 0, 1, 2, 3]
        assert engine.frames == 4
        vertices, triangles, colours = engine.mesh(min_weight=3)
        assert len(triangles) > 1000 and np.max(abs(vertices[:, 2]-250)) < .05
        assert vertices[:, 0].min() >= -.25
    finally:
        if engine is not None and hasattr(engine, 'close'):
            engine.close()
        for e in native:
            e.close()
        calib.use(before[0]); calib.use_mode(before[1])


def test_complete_gpu_result_is_kept_and_failed_retry_does_not_return_partial_geometry():
    class Volume:
        name = 'wgpu-test'
        closed = False
        refused = 0
        def report(self):
            return {'pool_full_refused': self.refused, 'pool_bricks': 50}
        def close(self):
            self.closed = True
    volume = Volume()
    with patch.object(fusion, 'fuse', return_value=(volume, {'integrate': 1.})) as run:
        result, timing, fallback = fusion.fuse_complete(lambda: iter(()), voxel_mm=.25)
        assert result is volume and not fallback and not volume.closed and run.call_count == 1
    volume.refused = 7
    with patch.object(fusion, 'fuse', side_effect=[(volume, {}), MemoryError('no CPU volume')]):
        try:
            fusion.fuse_complete(lambda: iter(()), voxel_mm=.25, log=lambda _: None)
        except MemoryError:
            pass
        else:
            raise AssertionError('A failed full replay must not return the partial GPU mesh')
    assert volume.closed
