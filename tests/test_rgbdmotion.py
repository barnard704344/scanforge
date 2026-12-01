"""Dense motion must preserve units, transform direction and tracking/recovery boundaries."""
from unittest.mock import Mock
import numpy as np

from tribuutscan import rgbdmotion


def test_overlap_is_relative_to_valid_depth_and_rejects_missing_or_nonfinite_support():
    a = np.zeros((100, 100), np.float32)
    a[:10] = 250
    assert rgbdmotion.overlap_ok(.06, a, a)  # 60% of measured depth, 6% of the image
    assert not rgbdmotion.overlap_ok(.01, a, a)
    assert not rgbdmotion.overlap_ok(float('nan'), a, a)
    assert not rgbdmotion.overlap_ok(1., a * 0, a * 0)


def test_missing_colour_and_sparse_depth_do_not_create_a_motion_proposal():
    assert rgbdmotion.prepare({'depth4': np.ones((200, 320))}) is None
    assert rgbdmotion.prepare({'yuyv': b'', 'depth4': np.zeros((200, 320))}) is None
    motion = rgbdmotion.HybridMotion()
    assert motion.solve(None, None, np.eye(4)) is None


def test_distorted_depth_calibration_retains_existing_tracking_instead_of_using_wrong_intrinsics():
    from unittest.mock import patch
    with patch.object(rgbdmotion.CAMERA, 'dist', np.array([.1, 0., 0., 0., 0.])):
        assert rgbdmotion.prepare({'yuyv': b''}) is None


def test_hybrid_recovers_textured_plane_translation_in_metres_in_the_correct_direction():
    import cv2
    from tribuutscan.calib import CAMERA
    rng = np.random.default_rng(88)
    grey = cv2.GaussianBlur(rng.integers(0, 256, (200, 320), np.uint8), (5, 5), 0)
    depth = np.full(grey.shape, 250., np.float32)
    source = np.roll(grey, 2, axis=1)
    motion = rgbdmotion.HybridMotion()
    found = motion.solve((source, depth), (grey, depth), np.eye(4))
    assert found is not None
    expected_x = -2 * .25 / (CAMERA.fx / rgbdmotion.STEP)
    assert abs(found[0, 3] - expected_x) < .0003
    assert abs(found[1, 3]) < .0003 and abs(found[2, 3]) < .0003
    assert np.allclose(found[:3, :3], np.eye(3), atol=.002)


def test_dense_reference_only_advances_after_trusted_tracking_and_resets_with_a_piece():
    from test_recovery import scanner
    with scanner() as s:
        s.rgbd_motion = Mock()
        s.scene.mode = 'still'
        s.scene.observe = Mock()
        s.scene.masks = Mock(return_value=(np.ones(1300, bool), np.zeros(1300, bool)))
        s.colours.learn = Mock()
        s.room_settled = Mock(return_value=True)
        current = (np.zeros((20, 20), np.uint8), np.ones((20, 20), np.float32))
        s.feed({'t': 2., 'tracking_rgbd': current})
        assert s.unconfirmed is not None and s.rgbd_ref is None
        s.rgbd_motion.solve.assert_not_called()
        s.take_back()
        assert s.rgbd_ref is None
        s.lost_run, s.last_t = 0, 3.
        s.feed({'t': 3.03, 'tracking_rgbd': current})
        assert s.rgbd_ref[0] is current
        pose = s.rgbd_ref[1].copy()
        s.pose[0, 3] += .001
        assert np.array_equal(s.rgbd_ref[1], pose)
        s.start_piece(99)
        assert s.rgbd_ref is None


def test_an_implausible_dense_proposal_cannot_replace_the_trusted_motion_guess():
    from test_recovery import scanner
    with scanner() as s:
        s.scene.mode = 'still'
        s.scene.observe = Mock()
        s.scene.masks = Mock(return_value=(np.ones(1300, bool), np.zeros(1300, bool)))
        s.colours.learn = Mock()
        s.room_settled = Mock(return_value=True)
        s.lost_run = 0
        current = (np.zeros((20, 20), np.uint8), np.ones((20, 20), np.float32))
        bad = np.eye(4); bad[0, 3] = 1.  # one metre, not a plausible per-frame step
        s.rgbd_motion = Mock()
        s.rgbd_motion.solve.return_value = bad
        s.rgbd_ref = current, s.pose.copy()
        s.feed({'t': 1.03, 'tracking_rgbd': current})
        assert s.stats['rgbd_attempts'] == 1 and not s.stats.get('rgbd_seeds')
        assert np.array_equal(s.gpu_step.call_args.args[2], np.eye(4))


def test_dense_motion_is_not_used_for_loss_gap_confirmation_or_explicit_piece_start():
    from test_recovery import scanner
    for kind in ('loss', 'gap', 'confirming', 'piece', 'duplicate', 'backwards', 'nonfinite'):
        with scanner() as s:
            s.rgbd_motion = Mock()
            s.scene.mode = 'still'
            s.scene.observe = Mock()
            s.scene.masks = Mock(return_value=(np.ones(1300, bool), np.zeros(1300, bool)))
            s.colours.learn = Mock()
            s.room_settled = Mock(return_value=True)
            current = (np.zeros((20, 20), np.uint8), np.ones((20, 20), np.float32))
            s.rgbd_ref = current, s.pose.copy()
            s.lost_run = 0 if kind != 'loss' else 2
            s.gpu_step.return_value = np.eye(4), {'markers_used': 0}
            if kind == 'confirming':
                s.unconfirmed = s.undo_point(5)
                s.hold = 3
            if kind == 'piece':
                # The split's start path has separate tests. Stop before it
                # resets the scene; the motion proposal must already be skipped.
                s.piece_pending = True
                s.start_piece = Mock(side_effect=RuntimeError('split reached'))
            try:
                stamp = dict(gap=2., duplicate=1., backwards=.9, nonfinite=float('nan')).get(kind, 1.03)
                s.feed({'t': stamp, 'tracking_rgbd': current})
            except RuntimeError as e:
                assert str(e) == 'split reached'
            s.rgbd_motion.solve.assert_not_called()
