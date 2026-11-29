import numpy as np

from tribuutscan import markers as mk


def sticker(img, x, y, dot, ring, sx=1.0):
    """Paint a white dot in a black ring (ellipse when sx != 1) on a grey image."""
    yy, xx = np.mgrid[:img.shape[0], :img.shape[1]]
    d = np.hypot((xx - x) / sx, yy - y)
    img[d <= ring] = 20
    img[d <= dot] = 230


def test_finds_round_and_tilted_markers():
    img = np.full((200, 300), 120.0)
    sticker(img, 80.3, 90.6, 8, 13)
    sticker(img, 200, 100, 7, 12, sx=1.8)  # seen at an angle
    found = sorted(mk.detect(img))
    assert len(found) == 2
    assert abs(found[0][0] - 80.3) < 0.5 and abs(found[0][1] - 90.6) < 0.5


def test_ignores_edges_and_glints():
    img = np.full((200, 300), 20.0)
    img[:, 150:] = 230  # a bright half: an edge, not a marker
    img[100, 60] = 255  # a one-pixel glint
    assert mk.detect(img) == []


def test_live_detector_rejects_tiny_unreliable_dots_glints_and_edges():
    img = np.full((160, 240), 120.)
    sticker(img, 50, 80, 2, 5)
    sticker(img, 120, 80, 3, 6)
    img[30, 30] = 255
    img[:, 200:] = 230
    found = sorted(mk.detect_fast(img.astype(np.uint8)))
    assert found == []


def test_live_yuyv_marker_validation_matches_rgb_and_accepts_white_balance_cast():
    from tribuutscan.synth import rgb_to_yuyv
    from tribuutscan.image import yuyv_to_rgb
    gray = np.full((240, 400), 25., dtype=float)
    sticker(gray, 100, 120, 9, 16)
    sticker(gray, 280, 120, 9, 16)
    rgb = np.repeat(gray[..., None], 3, axis=2).astype(np.uint8)
    yy, xx = np.mgrid[:240, :400]
    rgb[np.hypot(xx-100, yy-120) < 9] = [167, 182, 233]
    rgb[np.hypot(xx-280, yy-120) < 9] = [240, 100, 80]
    packed = rgb_to_yuyv(rgb)
    decoded = yuyv_to_rgb(packed, 400, 240)
    luma = np.frombuffer(packed, np.uint8)[::2].reshape(240, 400)
    a, b = mk.detect_fast(luma, rgb=decoded), mk.detect_fast(luma, yuyv=packed)
    assert len(a) == len(b) == 1 and abs(a[0][0]-100) < 1
    assert np.allclose(a, b)


def test_marker_can_use_clean_dot_depth_when_surrounding_ring_is_not_planar():
    from tribuutscan import calib
    before = calib.CAMERA.spec
    try:
        calib.use(dict(size=[200, 160], depth=dict(fx=200., fy=200., cx=100., cy=80., dist=[]),
                       law=dict(a_mm=300000., b=900.), window_mm=[150., 500.],
                       colour_from_depth=dict(ax=1., bx=0., ay=1., by=0.)))
        yy, xx = np.mgrid[:160, :200]
        z = np.where(xx < 100, 240., 260.)
        z[np.hypot(xx-100, yy-80) <= 6] = 250.
        depth = calib.CAMERA.raw_from_mm(z)
        located = mk.locate(depth, [(100.,80.,8.,200.)])[0]
        assert located is not None and located[1] is None
        assert np.allclose(located[0], [0.,0.,250.])
        z[np.hypot(xx-100, yy-80) <= 6] = np.where(xx[np.hypot(xx-100, yy-80) <= 6] < 100, 230.,270.)
        assert mk.locate(calib.CAMERA.raw_from_mm(z), [(100.,80.,8.,200.)])[0] is None
    finally:
        calib.use(before)
