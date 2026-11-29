from pathlib import Path
import tempfile
from unittest.mock import Mock,patch


def test_marker_start_seeds_select_the_marked_surface_instead_of_the_background():
    import numpy as np
    from tribuutscan import cloud
    from test_cloud import _off_centre_scene
    xyz, pix, shape, scene, box = _off_centre_scene()
    dots = np.array([[110., -20., 240.], [145., -10., 240.], [130., 20., 240.]])
    seeds = cloud.marker_start_seeds(xyz, dots)
    assert seeds is not None and not seeds[:box.start].any()
    keep, _ = cloud.isolate_mask(xyz, pix, shape, np.random.default_rng(0), seeds=seeds)
    assert keep[box].mean() > .99 and keep[:box.start].sum() == 0
    assert cloud.marker_start_seeds(xyz, dots[:2]) is None
    assert cloud.marker_start_seeds(xyz, dots + [0., 0., -100.]) is None


def test_explicit_pick_overrides_automatic_marker_start_and_dots_are_found_only_once():
    import numpy as np
    from test_recovery import scanner
    from tribuutscan import cloud
    with scanner(cpu=True) as s:
        s.prev = None; s.auto_marker_aim = True; s.refind_needed = False
        s.take_pick = Mock(return_value=(120., 80.))
        s.gpu_source = Mock()
        s.frame_markers.return_value = np.array([[-30., -10., 300.], [20., -10., 300.], [0., 25., 300.]])
        seeds = np.ones(1300, bool)
        with patch.object(cloud, 'marker_start_seeds', return_value=seeds), \
                patch.object(cloud, 'isolate_mask', return_value=(seeds, None)) as isolate:
            s.feed({'t': 2.})
        assert isolate.call_args.kwargs['at'] == (120., 80.)
        assert isolate.call_args.args[4] is None  # explicit click clears automatic seeds
        s.frame_markers.assert_called_once()


def test_raw_replay_preserves_automatic_marker_start_and_older_recordings_keep_their_target():
    import json
    from tribuutscan import cloud
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        assert not cloud.recording_automatic_aim(root)
        for value in [False, True]:
            (root / 'info.json').write_text(json.dumps({'automatic_aim': value, 'aim': [500., 364.]}))
            assert cloud.recording_automatic_aim(root) is value
            assert cloud.recording_aim(root) == (500., 364.)


def test_lost_automatic_target_uses_measured_marker_surface_and_reuses_detections():
    import numpy as np
    from test_recovery import scanner
    from tribuutscan import cloud
    with scanner(cpu=True) as s:
        s.auto_marker_aim = True
        s.frame_markers.return_value = np.array([[-30., -10., 300.], [20., -10., 300.], [0., 25., 300.]])
        seeds = np.ones(1300, bool)
        with patch.object(cloud, 'marker_start_seeds', return_value=seeds), \
                patch.object(cloud, 'isolate_mask', return_value=(seeds, None)) as isolate:
            assert not s.feed({'t': 2.})
        assert isolate.call_args.args[4] is seeds
        assert s.stats['marker_seeded'] == 1
        s.frame_markers.assert_called_once()


def test_detail_profile_keeps_dense_output_separate_from_tracking_sampling():
    from tribuutscan import cloud,gputrack
    with patch.object(gputrack,'kind',return_value='gpu'):
        scanner=cloud.Scanner('detail',track_with='gpu',log=lambda m:None)
    try:
        assert scanner.cloud.point_mm == .25 and scanner.stride == 1
        assert scanner.seg_stride == 4
    finally:scanner.discard()


def test_mesh_uses_the_selected_detail_spacing_without_coarsening_other_profiles():
    from tribuutscan import optimise,fusion
    from types import SimpleNamespace as NS
    report=dict(triangles=12,frames=4,fuse_s=0,extract_s=0)
    with tempfile.TemporaryDirectory() as tmp,patch.object(fusion,'make_mesh',return_value=report) as mesh:
        for preset,voxel in [('detail',.25),('small',.5),('large',.5)]:
            optimise.process(NS(preset=preset),Path(tmp),'mesh',log=lambda m:None)
            assert mesh.call_args.kwargs['voxel_mm'] == voxel


def test_distance_warns_when_back_of_object_reaches_range_limit_even_if_median_is_good():
    from tribuutscan import controller as c,calib
    near,far=calib.CAMERA.window_mm
    piece=dict(z=(near+far)/2,z_bounds=[near+20,far-2],coverage=.9,mode=calib.CAMERA.mode,at=None)
    r=c.distance_reading(piece,{},calib.CAMERA.mode,False,100.)
    assert r['zone'] == 2 and 'Parts may be missing' in r['text'] and 'Move closer' in r['text']


def test_tracking_hint_reports_visible_markers_without_usable_depth():
    from tribuutscan.livescan import ScanProgress
    progress=ScanProgress()
    progress.observe(10,2,100,False,dict(marker_depth=dict(checked=True,detected=6,located=2)),now=10.)
    status=progress.status(now=10.1)
    assert '2 of 6 usable' in status['hint']


def test_detail_capture_retains_more_points_from_the_same_raw_frames():
    from tribuutscan import cloud,calib,frames,synth,gputrack
    if not gputrack.kind():return
    before=calib.CAMERA.spec
    calib.use(calib.ESTIMATES)
    counts=[]
    try:
        with tempfile.TemporaryDirectory() as tmp:
            rec=synth.generate(Path(tmp)/'rec',n_frames=12)
            for preset in ('small','detail'):
                scanner=cloud.Scanner(preset,track_with='gpu',merge_min_s=0.,log=lambda m:None)
                try:
                    for index,frame in enumerate(frames.read_recording(rec,yuyv=True)):
                        scanner.feed(frame,index)
                    scanner.flush()
                    assert scanner.stats['lost'] == 0
                    counts.append(len(scanner.cloud.points(3)[0]))
                finally:scanner.discard()
        assert counts[1] > counts[0] * 1.5, counts
    finally:calib.use(before)
