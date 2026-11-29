import numpy as np

from tribuutscan import gpu


def tracker_or_none():
    """gputrack when wgpu and an adapter are there (else these tests pass by)."""
    try:
        from tribuutscan import gputrack
    except ImportError:
        return None
    return gputrack if gputrack.kind() else None


def scene_depth(pose, K, size):
    """Depth (mm) of three balls in front of a tilted wall, seen from `pose` (camera -> world, mm): a
    scene that pins all six directions of motion."""
    d = gpu.rays(K, size) @ pose[:3, :3].T
    o = pose[:3, 3]
    best = np.full(d.shape[:2], np.inf)
    for c, r in (((0, 0, 250), 30.0), ((45, -25, 265), 14.0), ((-40, 30, 255), 18.0)):
        oc = o - np.array(c, float)
        a, b, cc = (d * d).sum(-1), 2 * (d @ oc), oc @ oc - r * r
        disc = b * b - 4 * a * cc
        with np.errstate(invalid="ignore"):
            s = np.where(disc > 0, (-b - np.sqrt(np.maximum(disc, 0))) / (2 * a), np.inf)
        best = np.minimum(best, s)
    n, c0 = np.array([0.15, -0.1, -1.0]) / np.linalg.norm([0.15, -0.1, -1.0]), 300.0  # wall n . x + c0 = 0
    with np.errstate(divide="ignore"):
        s = -(o @ n + c0) / (d @ n)
    best = np.minimum(best, np.where(s > 0, s, np.inf))
    return np.where(np.isfinite(best), best, 0.0)  # along the rays (x/z, y/z, 1): this is z


def test_the_gpu_solve_finds_a_known_motion():
    """One frame fused, the next seen from 1.5 mm and 1 degree away: the solve (projective ICP on the GPU,
    the 6x6 on the CPU) finds the second pose from the first, on the GPU and on the CPU fallback."""
    gputrack = tracker_or_none()
    if gputrack is None:
        return
    from tribuutscan import calib, track
    w, h = 320, 200
    spec = {"size": [w, h], "depth": {"fx": 300.0, "fy": 300.0, "cx": 159.5, "cy": 99.5, "dist": [0, 0, 0, 0, 0]},
            "law": {"a_mm": 289570.0, "b": 873.4}, "window_mm": [150.0, 330.0],
            "colour_from_depth": {"ax": 1.0, "bx": 0.0, "ay": 1.0, "by": 0.0}}
    cam = calib.Camera(spec)
    K = cam.intrinsic_matrix()
    first = np.eye(4)
    move = track.exp_se3(np.r_[np.radians([0.6, -0.5, 0.5]), [1.0, -0.8, 0.7]])
    second = first @ move
    raw = lambda pose: np.where(scene_depth(gpu.pose_mm(pose), K, (w, h)) > 0,
                                cam.raw_from_mm(np.maximum(scene_depth(gpu.pose_mm(pose), K, (w, h)), 1)), 0).astype(np.float32)
    for kind in ("gpu", "cpu"):
        try:
            t = gputrack.Tracker(cam, (w, h), (0, 0, 260), kind)
        except KeyError:  # no adapter of this kind
            continue
        t.fuse({"depth": raw(first)}, None, first)
        frame = {"depth": raw(second)}
        t.source(frame, np.argwhere(np.ones((h // 2, w // 2), bool))[:, ::-1] * 2, 2)
        found, info = t.solve(first, centre_mm=(0, 0, 255), radius_mm=60)
        err = np.linalg.inv(second) @ found
        assert np.linalg.norm(err[:3, 3]) * 1000 < 0.05, (kind, err[:3, 3] * 1000)
        assert np.degrees(np.arccos(np.clip((np.trace(err[:3, :3]) - 1) / 2, -1, 1))) < 0.02
        assert info["fitness"] > 0.8 and info["rmse_mm"] < 0.1 and info["degeneracy"] > 0.001
        t.close()


def test_sparse_tracking_grid_keeps_known_motion_accuracy():
    from unittest.mock import patch
    gputrack = tracker_or_none()
    if gputrack is None:
        return
    original = gputrack.Tracker.__init__
    def start(self, *args, **kwargs):
        original(self, *args, **kwargs)
        self.track_step = 2
    with patch.object(gputrack.Tracker, '__init__', start):
        test_the_gpu_solve_finds_a_known_motion()


def test_keyframe_points_are_one_per_cell():
    gputrack = tracker_or_none()
    if gputrack is None:
        return
    rng = np.random.default_rng(0)
    xyz = rng.uniform(0, 10, (5000, 3))
    pts = gputrack.grid_points(xyz, 2.0)
    assert len(pts) == 125 and len(np.unique(np.floor(pts / 2), axis=0)) == 125


def test_the_ghost_shows_the_whole_model_at_the_last_good_pose():
    """While lost, the live view shows the scan so far from the last good pose over the whole view (ghost);
    the preview after a solve covers only the ray cast's window around the frame's piece."""
    gputrack = tracker_or_none()
    if gputrack is None:
        return
    from tribuutscan import calib
    w, h = 320, 200
    spec = {"size": [w, h], "depth": {"fx": 300.0, "fy": 300.0, "cx": 159.5, "cy": 99.5, "dist": [0, 0, 0, 0, 0]},
            "law": {"a_mm": 289570.0, "b": 873.4}, "window_mm": [150.0, 330.0],
            "colour_from_depth": {"ax": 1.0, "bx": 0.0, "ay": 1.0, "by": 0.0}}
    cam = calib.Camera(spec)
    K = cam.intrinsic_matrix()
    first = np.eye(4)
    depth = scene_depth(gpu.pose_mm(first), K, (w, h))
    frame = {"depth": np.where(depth > 0, cam.raw_from_mm(np.maximum(depth, 1)), 0).astype(np.float32)}
    every = np.argwhere(np.ones((h // 2, w // 2), bool))[:, ::-1] * 2
    patch = every[(every[:, 0] >= 150) & (every[:, 0] < 170) & (every[:, 1] >= 90) & (every[:, 1] < 110)]
    for kind in ("gpu", "cpu"):
        try:
            t = gputrack.Tracker(cam, (w, h), (0, 0, 260), kind)
        except KeyError:  # no adapter of this kind
            continue
        t.fuse(frame, None, first)
        t.source(frame, every, 2)  # the whole view: the preview's ray cast covers it all
        t.solve(first, centre_mm=(0, 0, 255), radius_mm=60)
        full = t.preview(None, 1.0)
        # Observation strength must rise with repeated fusion, irrespective of facing.
        weak = t.observation_preview(None, 4.)
        both = t.engine.preview(t.ref, min_weight=4., step=2, observations='both')
        assert np.array_equal(both[0], t.preview(None, 4.)), kind
        assert np.array_equal(both[1], weak), kind
        assert np.array_equal(weak > 0, full >= 2), kind
        for _ in range(3):
            t.fuse(frame, None, first)
        strong = t.observation_preview(None, 4.)
        assert np.all(strong[weak > 0] >= weak[weak > 0]), kind
        assert np.mean(strong[weak > 0]) > np.mean(weak[weak > 0]), kind
        t.reset((0, 0, 260))
        t.fuse(frame, None, first)
        t.source(frame, every, 2)
        t.solve(first, centre_mm=(0, 0, 255), radius_mm=60)
        full_vertices, full_normals = t.engine.model_maps()
        t.source(frame, patch, 2, near_mm=240.0)  # a small piece: the ray cast only around it
        t.solve(first, centre_mm=(0, 0, 255), radius_mm=60)
        clipped = t.preview(None, 1.0)
        ghost = t.ghost(first, None, 1.0)
        assert (full >= 2).sum() > 3 * (clipped >= 2).sum(), kind
        sparse_vertices, sparse_normals = t.engine.model_maps()
        hits = sparse_vertices[..., 3] > 0
        assert np.allclose(sparse_vertices[hits], full_vertices[hits], atol=1e-5), kind
        assert np.allclose(sparse_normals[hits], full_normals[hits], atol=1e-5), kind
        assert np.array_equal(ghost >= 2, full >= 2), kind
        # Coverage's sparse maps must not change the next full-resolution tracking map.
        t.engine.raycast(gpu.pose_mm(first))
        restored_vertices, restored_normals = t.engine.model_maps()
        assert np.allclose(restored_vertices, full_vertices, atol=1e-5), kind
        assert np.allclose(restored_normals, full_normals, atol=1e-5), kind
        # A base hit in the first subpixel must not hide an object hit later in the cell.
        plane = (np.array([1., 0., 0.]), -0.15)
        expected_cut = t.engine.preview(gpu.pose_mm(first), (*plane[0], plane[1]), 1., 2)
        cut = t.ghost(first, plane, 1.)
        assert np.array_equal(cut >= 2, expected_cut >= 2), kind
        t.close()


def test_a_reset_volume_is_empty_and_can_move():
    """A scan's new piece empties the tracking volume in place (no second ~560 MB engine): nothing of the
    old surface is left to ray cast, and it fills again where the new piece puts it."""
    gputrack = tracker_or_none()
    if gputrack is None:
        return
    from tribuutscan import calib
    w, h = 320, 200
    spec = {"size": [w, h], "depth": {"fx": 300.0, "fy": 300.0, "cx": 159.5, "cy": 99.5, "dist": [0, 0, 0, 0, 0]},
            "law": {"a_mm": 289570.0, "b": 873.4}, "window_mm": [150.0, 330.0],
            "colour_from_depth": {"ax": 1.0, "bx": 0.0, "ay": 1.0, "by": 0.0}}
    cam = calib.Camera(spec)
    K = cam.intrinsic_matrix()
    first = np.eye(4)
    depth = scene_depth(gpu.pose_mm(first), K, (w, h))
    frame = {"depth": np.where(depth > 0, cam.raw_from_mm(np.maximum(depth, 1)), 0).astype(np.float32)}
    try:
        t = gputrack.Tracker(cam, (w, h), (0, 0, 260), "gpu")
    except KeyError:
        return
    try:
        dims = t.engine.layout.dims.copy()
        t.fuse(frame, None, first)
        assert t.engine.counts()[0] > 0 and (t.ghost(first, None, 1.0) >= 2).sum() > 1000
        t.reset((7.0, -3.0, 251.0))  # another centre, off the brick lattice: the same size
        assert np.array_equal(t.engine.layout.dims, dims) and t.engine.counts() == (0, 0, 0)
        assert (t.ghost(first, None, 1.0) >= 2).sum() == 0  # nothing left of the old surface
        t.fuse(frame, None, first)
        assert (t.ghost(first, None, 1.0) >= 2).sum() > 1000
    finally:
        t.close()


def test_empty_space_skipping_and_early_ray_casts_change_nothing():
    """The ray cast crosses never-touched 16 mm cells at once (gpu_wgpu SUPER): the same hits as marching
    every brick (all cells marked occupied); a ray cast submitted early (prefetch) is the one solve uses,
    and a fusion in between makes solve cast again; a coverage collected later is the coverage."""
    gputrack = tracker_or_none()
    if gputrack is None:
        return
    from tribuutscan import calib
    w, h = 320, 200
    spec = {"size": [w, h], "depth": {"fx": 300.0, "fy": 300.0, "cx": 159.5, "cy": 99.5, "dist": [0, 0, 0, 0, 0]},
            "law": {"a_mm": 289570.0, "b": 873.4}, "window_mm": [150.0, 330.0],
            "colour_from_depth": {"ax": 1.0, "bx": 0.0, "ay": 1.0, "by": 0.0}}
    cam = calib.Camera(spec)
    K = cam.intrinsic_matrix()
    pose = np.eye(4)
    z = scene_depth(gpu.pose_mm(pose), K, (w, h))
    raw = np.where(z > 0, cam.raw_from_mm(np.maximum(z, 1)), 0).astype(np.float32)
    t = gputrack.Tracker(cam, (w, h), (0, 0, 260), "gpu")
    e = t.engine
    t.fuse({"depth": raw}, None, pose)
    occupied = np.frombuffer(e.device.queue.read_buffer(e.occupied), np.uint32).copy()
    assert 0 < occupied.sum() < 0.2 * len(occupied)  # (most of the volume is empty space)
    side = gpu.pose_mm(np.eye(4))
    side[:3, 3] = (20.0, -10.0, -15.0)
    maps = []
    for marks in (occupied, np.ones_like(occupied)):
        e.device.queue.write_buffer(e.occupied, 0, marks)
        e.raycast(side)
        maps.append(e.model_maps())
    e.device.queue.write_buffer(e.occupied, 0, occupied)
    (v1, n1), (v0, n0) = maps
    assert (v1[..., 3] > 0).sum() > 0.5 * w * h
    assert np.array_equal(v1[..., 3] > 0, v0[..., 3] > 0)
    assert np.abs(v1 - v0).max() < 0.01 and np.abs(n1 - n0).max() < 1e-3

    t.source({"depth": raw}, np.argwhere(np.ones((h // 2, w // 2), bool))[:, ::-1] * 2, 2, near_mm=200.0)
    t.prefetch(pose)
    calls = []
    run = e._run
    e._run = lambda passes, **k: (calls.append(passes[0][0]), run(passes, **k))[1]
    try:
        found, _ = t.solve(pose, centre_mm=(0, 0, 255))
        assert "raycast" not in calls and calls  # the early ray cast was used
        t.prefetch(pose)
        t.fuse({"depth": raw}, None, pose)
        calls.clear()
        t.solve(pose, centre_mm=(0, 0, 255))
        assert calls[0] == "raycast"  # the volume changed: cast again
    finally:
        e._run = run
    assert np.linalg.norm(found[:3, 3] - pose[:3, 3]) * 1000 < 0.05

    now = t.coverage(pose, None, 1.0)
    later = t.coverage(pose, None, 1.0, later=True)
    assert callable(later)
    codes, strength = later()
    assert np.array_equal(codes, now[0]) and np.array_equal(strength, now[1])
    t.close()
