"""Loss/reacquisition acceptance and pacing, without requiring a physical GPU."""
from contextlib import contextmanager
from unittest.mock import Mock, patch
import numpy as np
from tribuutscan import cloud as cl, livescan
from tribuutscan.recovery import SearchBudget


def test_ambiguous_mug_recovery_never_fuses_and_weak_confirmation_rolls_back():
    from tribuutscan import track
    with scanner() as s:
        # A cylinder can have excellent overlap and residual at the wrong yaw.
        weak = dict(fitness=.95, rmse_mm=.2, markers_used=0,
                    marker_rmse_mm=None, degeneracy=track.DEGENERATE / 10)
        strong = dict(weak, degeneracy=track.DEGENERATE * 2)
        step = np.eye(4); step[0, 3] = .004
        s.accepted = cl.Scanner.accepted.__get__(s)
        s.floor_agrees = Mock(return_value=True)
        s.relock = Mock(return_value=False)
        s.recovery_search.choose = Mock(return_value=None)
        original = s.pose.copy()
        s.gpu_step.return_value = step, weak
        assert not s.feed({'t': 2.})
        assert not s.stats['tracking'] and s.unconfirmed is None
        assert np.array_equal(s.pose, original) and s.gpu_fused == 0
        assert not s.frame_poses()
        s.gpu_step.return_value = step, strong
        assert not s.feed({'t': 2.03})
        assert s.unconfirmed is not None
        s.gpu_step.return_value = step, weak
        assert not s.feed({'t': 2.06})
        assert s.unconfirmed is None and s.stats['recovery_rejected'] == 1
        assert np.array_equal(s.pose, original) and not s.frame_poses()
        assert s.gpu_fused == 0 and s.stats['merged'] == 3


def test_recovery_needs_constrained_shape_or_three_fitted_markers():
    from tribuutscan import track
    with scanner() as s:
        xyz = np.array([[0., 0., 250.]])
        info = dict(fitness=.95, rmse_mm=.2, markers_used=0,
                    marker_rmse_mm=None, degeneracy=track.DEGENERATE * 2)
        s.floor_agrees = Mock(return_value=True)
        step = np.eye(4)
        accepted = cl.Scanner.accepted.__get__(s)
        assert accepted(info, step, xyz)
        for degeneracy in [None, 0., track.DEGENERATE / 2, float('nan')]:
            weak = dict(info, degeneracy=degeneracy)
            assert not accepted(weak, step, xyz)
            assert not accepted(dict(weak, markers_used=2, marker_rmse_mm=.3), step, xyz)
            assert accepted(dict(weak, markers_used=3, marker_rmse_mm=.3), step, xyz)
            assert not accepted(dict(weak, markers_used=3, marker_rmse_mm=None), step, xyz)
        # Preserve continuous tracking through an uninformative view; this guard
        # governs recovery, not an already established uninterrupted pose chain.
        s.lost_run = 0
        assert accepted(dict(info, degeneracy=0.), step, xyz)


def test_frame_colour_motion_uses_prepared_features_without_decoding_depth_again():
    with scanner() as s:
        s.scene.mode = 'still'
        s.scene.observe = Mock()
        s.scene.masks = Mock(return_value=(np.ones(1300, bool), np.zeros(1300, bool)))
        s.colours.learn = Mock()
        s.room_settled = Mock(return_value=True)
        s.lost_run = 0
        s.orb = 'frame'
        s.features = Mock()
        s.features.extract.side_effect = AssertionError('prepared frame must not be extracted again')
        s.prev_feat = None
        features = (np.ones((30, 3)), np.zeros((30, 32), np.uint8))
        assert not s.feed({'t': 1.03, 'tracking_features': features})
        assert s.prev_feat is features and s.gpu_fused == 1
        s.features.extract.assert_not_called()


def test_object_only_tracking_does_not_use_prepared_whole_scene_features():
    with scanner() as s:
        s.lost_run, s.orb = 0, 'frame'
        s.features = Mock()
        features = (np.ones((30, 3)), np.zeros((30, 32), np.uint8))
        s.features.extract.return_value = features
        s.prev_feat = None
        assert not s.feed({'t': 1.03, 'depth': np.zeros((2, 2)), 'tracking_features': ('stale scene', None)})
        assert s.prev_feat is features
        assert s.features.extract.call_args.args[2] is not None


def test_local_icp_relock_rejects_ambiguous_high_overlap_without_changing_pose():
    from tribuutscan import track
    with scanner() as s:
        xyz = np.array([[0., 0., 250.]])
        s.background_models = True
        s.recovery_models = Mock(return_value=(object(), None))
        s.fuse = Mock()
        found = np.eye(4); found[0, 3] = .004
        s.fuse.icp.return_value = Mock(fitness=.95, transformation=found)
        info = dict(fitness=.95, rmse_mm=.2, markers_used=0,
                    marker_rmse_mm=None, degeneracy=track.DEGENERATE / 10)
        s.gpu_step.return_value = found, info
        s.floor_agrees = Mock(return_value=True)
        original = s.pose.copy()
        assert not s.relock(None, xyz)
        assert np.array_equal(s.pose, original)
        info['degeneracy'] = track.DEGENERATE * 2
        assert s.relock(None, xyz)
        assert np.array_equal(s.pose, found)


def test_input_gap_cannot_resume_fusion_from_an_ambiguous_surface_fit():
    from tribuutscan import track
    with scanner() as s:
        s.lost_run = 0
        s.accepted = cl.Scanner.accepted.__get__(s)
        s.floor_agrees = Mock(return_value=True)
        s.relock = Mock(return_value=False)
        s.recovery_search.choose = Mock(return_value=None)
        s.gpu_step.return_value = np.eye(4), dict(fitness=.95, rmse_mm=.2,
            markers_used=0, marker_rmse_mm=None, degeneracy=track.DEGENERATE / 10)
        assert not s.feed({'t': 2.})  # last_t=1: no failed frame, but the motion prior expired
        assert not s.stats['tracking'] and s.unconfirmed is None and s.gpu_fused == 0
        assert not s.frame_poses()


def test_search_budget_rotates_available_methods_and_caps_timestamp_and_frame_cadence():
    budget=SearchBudget()
    methods={'object features','scene features','shape'}
    assert budget.choose(1.,0,methods)=='object features'
    assert budget.choose(1.01,1,methods) is None
    assert budget.choose(1.2,2,methods)=='scene features'
    assert budget.choose(1.4,3,methods)=='shape'
    assert budget.choose(1.6,4,{'object features'})=='object features'
    assert budget.choose(1.8,5,set()) is None
    assert budget.choose(1.8,6,{'shape'})=='shape'
    # A restarted input clock must not silence recovery indefinitely.
    assert budget.choose(.1,7,methods)=='object features'
    budget=SearchBudget()
    tries=[budget.choose(None,i,methods) for i in range(30)]
    assert sum(method is not None for method in tries)==5


def test_marker_recovery_gets_a_turn_without_starving_other_methods():
    budget = SearchBudget()
    methods = {'markers', 'object features', 'scene features', 'shape'}
    assert [budget.choose(1. + i * .2, i, methods) for i in range(8)] == [
        'markers', 'object features', 'scene features', 'shape'] * 2


def test_fast_grid_failure_gets_a_native_retry_and_restores_grid_even_on_error():
    with scanner() as s:
        s.gpu.track_step = 2; s.lost_run = 0; s.last_t = 1.9
        step = np.eye(4); step[0, 3] = .004
        s.gpu_step.side_effect = [(step, {'markers_used': 0}), (step, {'markers_used': 0})]
        s.accepted.side_effect = [False, True]
        s.relock = Mock()
        assert not s.feed({'t': 2.})
        assert s.gpu_step.call_count == 2 and s.gpu.track_step == 2
        assert s.stats['full_resolution_retries'] == 1 and s.stats['tracking']
        s.relock.assert_not_called()
    with scanner() as s:
        s.gpu.track_step = 2; s.lost_run = 0
        s.accepted.return_value = False
        s.gpu_step.side_effect = [(np.eye(4), {'markers_used': 0}), RuntimeError('test failure')]
        try:
            s.feed({'t': 2.})
        except RuntimeError:
            pass
        else:
            raise AssertionError('expected native solve failure')
        assert s.gpu.track_step == 2


def test_marker_pattern_recovers_without_a_valid_motion_prediction_and_checks_the_model():
    from tribuutscan.markermap import MarkerMap, apply
    world = np.array([[-40., -20., 300.], [35., -25., 302.], [-25., 40., 297.], [50., 30., 304.]])
    pose = np.eye(4); pose[0, 3] = .040
    current = apply(np.linalg.inv(pose), world)
    good = dict(fitness=.85, rmse_mm=.4, degeneracy=0., markers_used=4, marker_rmse_mm=.3)
    s = cl.Scanner(track_with='joint', mode='free', log=lambda *_: None)
    try:
        s.gpu = Mock(); s.stats.update(merged=3, frames=10); s.last_t = 1.
        s.marker_map = MarkerMap()
        s.marker_map.add(world, np.eye(4))
        s.gpu_step = Mock(return_value=(pose, good))
        # A single observation cannot become a global recovery reference.
        assert not s.refind_markers(current, current, 2.)
        s.gpu_step.assert_not_called()
        s.marker_map.add(world, np.eye(4))
        assert s.refind_markers(current, current, 2.)
        assert np.allclose(s.pose, pose) and s.cue['markers'] == 4
        # A unique pattern still needs enough model overlap and marker support.
        for bad in [dict(good, fitness=.4), dict(good, markers_used=2),
                    dict(good, marker_rmse_mm=3.), dict(good, rmse_mm=10.)]:
            s.pose = np.eye(4)
            s.gpu_step.return_value = (pose, bad)
            assert not s.refind_markers(current, current, 2.)
            assert np.array_equal(s.pose, np.eye(4))
        # Reject a model solve that drifts away from the independently matched pattern.
        drift = pose.copy(); drift[1, 3] += .012
        s.gpu_step.return_value = (drift, good)
        assert not s.refind_markers(current, current, 2.)
    finally:
        s.gpu = None; s.discard()


def test_failed_tracking_tries_marker_pattern_then_quarantines_recovery_frames():
    with scanner() as s:
        markers = np.array([[-40., -20., 300.], [35., -25., 302.], [-25., 40., 297.], [50., 30., 304.]])
        s.marker_map.add(markers, np.eye(4)); s.marker_map.add(markers, np.eye(4))
        s.frame_markers.return_value = markers
        s.accepted.return_value = False
        s.likeness = Mock(return_value='object'); s.relock = Mock(return_value=False)
        s.refind_markers = Mock(return_value=True)
        s.marker_check = Mock(return_value=None)
        assert not s.feed({'t': 2.})
        s.refind_markers.assert_called_once()
        assert s.cue['recovery_method'] == 're-found by markers'
        assert s.unconfirmed is not None and s.gpu_fused == 0
        assert not s.frame_poses()
        s.accepted.return_value = True
        for i in range(cl.REFIND_HOLD):
            assert not s.feed({'t': 2.03 + i * .03})
        assert s.unconfirmed is None and s.stats['marker_refinds'] == 1
        assert s.gpu_fused == 0


@contextmanager
def scanner(cpu=False):
    from test_cloud import lump
    s=cl.Scanner(log=lambda *_:None,track_with='joint',mode='free')
    xyz=lump(np.random.default_rng(33),1300,50,300)
    pix=np.c_[np.arange(len(xyz))%640,np.arange(len(xyz))//640]
    s.prev=True;s.last_t=1.;s.lost_run=5;s.last_merged=np.eye(4);s.stats.update(merged=3,tracking=False)
    s.merge_t=1e9
    s.features=None;s.frame_markers=Mock(return_value=np.empty((0,3)))
    step=np.eye(4);step[0,3]=.004
    if cpu:
        s.step_due=Mock(return_value=True);s.joint_step=Mock(return_value=(step,True))
    else:
        s.gpu=Mock();s.track_with='gpu';s.gpu_source=Mock();s.note=Mock()
        s.gpu_step=Mock(return_value=(step,{'markers_used':0}))
        s.accepted=Mock(return_value=True);s.odd_markers=Mock(return_value=False)
        s.shape_candidate=Mock(return_value=None)
    try:
        with patch.object(cl,'frame_points',return_value=(xyz,None,pix)),patch.object(cl,'frame_shape',return_value=(800,1280)),patch.object(cl,'isolate_mask',return_value=(np.ones(len(xyz),bool),None)):
            yield s
    finally:
        s.gpu=None;s.discard()


def test_local_recovery_quarantines_gpu_and_cpu_frames_until_confirmed():
    for cpu in [False,True]:
        with scanner(cpu) as s:
            original=s.cloud
            assert not s.feed({'t':2.})
            assert s.cue['recovery_pending'] and s.hold==cl.REFIND_HOLD
            assert not s.frame_poses()  # provisional poses must not reach saved meshing
            for i in range(cl.REFIND_HOLD):
                assert not s.feed({'t':2.03+i*.03})
                assert s.cloud is original and s.stats['merged']==3 and s.gpu_fused==0
            assert s.unconfirmed is None and not s.cue.get('recovery_pending')
            assert s.stats['recovery_confirmed']==1 and len(s.frame_poses())==cl.REFIND_HOLD+1
            if not cpu:
                assert not s.feed({'t':2.15})
                assert s.gpu_fused==1


def test_interrupted_recovery_restores_pose_and_excludes_all_provisional_frames():
    for next_t in [2.,1.9,2.8,float('nan')]:
        with scanner() as s:
            original=s.pose.copy();old_prev=s.prev
            assert not s.feed({'t':2.})
            assert not s.feed({'t':next_t})
            assert np.array_equal(s.pose,original) and s.prev is old_prev
            assert not s.stats['tracking'] and s.stats['recovery_rejected']==1
            assert not s.frame_poses() and not s.cue.get('recovery_pending')
            assert s.gpu_fused==0 and s.stats['merged']==3
    with scanner() as s:
        assert not s.feed({'t':2.})
        s.close()  # stopping during confirmation must discard it as well
        assert s.unconfirmed is None and not s.frame_poses()


def test_confirmation_loss_does_not_jump_to_another_global_hypothesis():
    with scanner() as s:
        assert not s.feed({'t':2.})
        s.accepted.return_value=False
        s.relock=Mock(return_value=True);s.refind_anywhere=Mock(return_value=True)
        assert not s.feed({'t':2.03})
        s.relock.assert_not_called();s.refind_anywhere.assert_not_called()
        assert s.unconfirmed is None and not s.stats.get('recovery_confirmed')
        assert s.gpu_fused==0


def test_anchor_bank_preserves_old_angles_when_stationary_views_repeat():
    with scanner() as s:
        points=np.c_[np.linspace(-20,20,60),np.zeros(60),np.full(60,300)]
        feat=(points,np.zeros((60,32),np.uint8))
        s.object_features=Mock(return_value=feat)
        for i in range(40):
            s.stats['merged']=i*cl.OBJECT_ANCHOR_EVERY
            s.pose=np.eye(4);s.pose[0,3]=0 if i==0 else .05
            s.remember_object_features({},i,None)
        assert len(s.feature_anchors)==2
        assert s.feature_anchors[0][0]==0 and s.feature_anchors[1][0]==1
        for i in range(40,70):
            s.stats['merged']=i*cl.OBJECT_ANCHOR_EVERY;s.pose[0,3]=i*.03
            s.remember_object_features({},i,None)
        assert len(s.feature_anchors)==cl.OBJECT_ANCHORS


def test_progress_reports_recovery_only_after_confirmation_not_first_candidate():
    progress=livescan.ScanProgress()
    progress.observe(1,1,100,False,{},now=1.)
    progress.observe(2,1,100,True,{'recovery_pending':True},now=1.03)
    state=progress.status(now=1.03)
    assert state['tracking']=='Confirming recovered position' and state['geometry']=='On hold'
    assert not state['recovered']
    progress.observe(3,1,100,True,{'recovery_confirmed':True},now=1.06)
    assert progress.status(now=1.06)['recovered']


def test_gpu_local_and_wide_recovery_share_a_budget_instead_of_stacking_on_every_loss():
    with scanner() as s:
        s.accepted.return_value=False;s.likeness=Mock(return_value='object')
        s.features=Mock();s.orb='keyframe';s.orb_guess=Mock(return_value=(None,None))
        s.feature_anchors.append((0,np.eye(4),None));s.keyframes=[(0,np.eye(4),None,True,None)]
        s.relock=Mock(return_value=False)
        s.refind_object_features=Mock(return_value=None)
        s.refind_anywhere=Mock(return_value=False);s.refind_shape=Mock(return_value=False)
        for t in [2.,2.03,2.21,2.24,2.42,2.45,2.63]:
            assert not s.feed({'t':t})
        assert s.refind_object_features.call_count==1
        assert s.refind_anywhere.call_count==1 and s.refind_shape.call_count==1
        assert s.relock.call_count==1 and s.orb_guess.call_count==0
        assert s.stats['recovery_searches']==4 and s.gpu_fused==0
    with scanner() as s:
        s.accepted.return_value=False;s.likeness=Mock(return_value='object')
        s.relock=Mock(return_value=True)
        assert not s.feed({'t':2.})
        assert s.unconfirmed is not None and s.stats['recovery_searches']==1


def test_real_cpu_solve_recovers_a_synthetic_view_after_depth_loss_without_early_merge():
    import tempfile
    from pathlib import Path
    from tribuutscan import calib,frames,synth
    previous=calib.CAMERA.spec
    calib.use(calib.ESTIMATES)
    try:
        with tempfile.TemporaryDirectory() as tmp:
            rec=Path(tmp)/'recovery-rec';synth.generate(rec,n_frames=1)
            good=next(iter(frames.read_recording(rec)))
            s=cl.Scanner(track_with='joint',merge_min_s=0.,log=lambda *_:None)
            try:
                for i in range(5):s.feed(dict(good,t=.1*i))
                s.sync_merges();before=s.stats['merged'];pose=s.pose.copy()
                assert before>0
                assert not s.feed(dict(good,t=.6,depth=np.zeros_like(good['depth'])))
                assert not s.stats['tracking']
                assert not s.feed(dict(good,t=.7)) and s.unconfirmed is not None
                for i in range(cl.REFIND_HOLD):
                    assert not s.feed(dict(good,t=.8+i*.1))
                    assert s.stats['merged']==before
                assert s.stats['recovery_confirmed']==1 and s.unconfirmed is None
                delta=np.linalg.inv(pose)@s.pose
                assert np.linalg.norm(delta[:3,3])*1000<.2
                assert cl.turned(delta)[1]<.1
                for i in range(cl.KEY_EVERY):
                    s.feed(dict(good,t=1.1+i*.03))
                s.sync_merges();assert s.stats['merged']>before
            finally:s.discard()
    finally:calib.use(previous)


def test_slow_viewpoint_changes_build_separate_anchors_instead_of_sliding_one_slot():
    with scanner() as s:
        points=np.c_[np.linspace(-20,20,60),np.zeros(60),np.full(60,300)]
        s.object_features=Mock(return_value=(points,np.zeros((60,32),np.uint8)))
        for i in range(21):
            angle=np.radians(i*5);r=np.array([[np.cos(angle),0,np.sin(angle)],[0,1,0],[-np.sin(angle),0,np.cos(angle)]])
            s.pose=np.eye(4);s.pose[:3,:3]=r;s.pose[:3,3]=np.array([0,0,.3])-r@np.array([0,0,.3])
            s.stats['merged']=i*cl.OBJECT_ANCHOR_EVERY
            s.remember_object_features({},i,None)
        assert 6<=len(s.feature_anchors)<=cl.OBJECT_ANCHORS
        assert s.feature_anchors[0][0]==0
