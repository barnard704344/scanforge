import numpy as np

from tribuutscan import markermap as mm


def rigid(rng, max_mm=40.0, max_deg=25.0):
    axis = rng.normal(size=3)
    axis /= np.linalg.norm(axis)
    a = np.radians(rng.uniform(-max_deg, max_deg))
    k = np.array([[0, -axis[2], axis[1]], [axis[2], 0, -axis[0]], [-axis[1], axis[0], 0]])
    t = np.eye(4)
    t[:3, :3] = np.eye(3) + np.sin(a) * k + (1 - np.cos(a)) * k @ k
    t[:3, 3] = rng.uniform(-max_mm, max_mm, 3) / 1000
    return t


def spaced(rng, n, low, high, scale=(1, 1, 1), offset=(0, 0, 250), min_mm=15.0):
    """n random marker positions at least min_mm apart (real stickers cannot overlap)."""
    pts = []
    while len(pts) < n:
        p = rng.uniform(low, high, 3) * scale + offset
        if all(np.linalg.norm(p - q) >= min_mm for q in pts):
            pts.append(p)
    return np.array(pts)


def built_map(world):
    m = mm.MarkerMap()
    m.add(world, np.eye(4))
    m.add(world, np.eye(4))  # two sightings: they join the map
    return m


def test_global_match_recovers_pose_with_noise_outliers_and_missing():
    rng = np.random.default_rng(3)
    world = spaced(rng, 15, -60, 60, scale=(1, 1, 0.3))
    m = built_map(world)
    assert len(m) == 15
    pose = rigid(rng)  # camera -> world
    seen = world[[1, 4, 7, 11]]  # 4 of 15 markers in view
    cam = (seen - pose[:3, 3] * 1000) @ pose[:3, :3] + rng.normal(0, 0.3, (4, 3))
    cam = np.vstack([cam, [5.0, 5.0, 260.0]])  # one false detection
    found = m.match_global(cam)
    assert found is not None
    # markers land where they belong (what matters on the object); the camera position itself is
    # swung by a few mm of lever arm when the seen markers are nearly coplanar and 25 cm away
    assert np.linalg.norm(mm.apply(found, cam[:4]) - seen, axis=1).max() < 1.0
    assert np.linalg.norm(found[:3, 3] - pose[:3, 3]) * 1000 < 6.0


def test_symmetric_layout_is_refused():
    world = np.array([[0, 0, 250.0], [40, 0, 250], [20, 34.641, 250]])  # equilateral: 3 equally good answers
    assert built_map(world).match_global(world) is None


def test_collinear_markers_are_rejected():
    world = np.array([[0, 0, 250.0], [20, 0, 250], [45, 0, 250], [70, 0, 250]])
    assert built_map(world).match_global(world) is None


def test_predicted_match_and_kabsch():
    rng = np.random.default_rng(4)
    world = spaced(rng, 8, -60, 60)
    m = built_map(world)
    pose = rigid(rng, 20, 10)
    cam = (world - pose[:3, 3] * 1000) @ pose[:3, :3]
    near = pose.copy()
    near[:3, 3] += 0.004  # prediction 4 mm off
    pairs = m.match_predicted(cam, near)
    assert len(pairs) == 8
    est = m.pose_from(cam, pairs)
    assert np.abs(est[:3, 3] - pose[:3, 3]).max() * 1000 < 1e-6


def test_global_seeding_uses_reliable_markers_only():
    """Stray and scattered map markers are left out of global seeding, and the most seen are capped."""
    rng = np.random.default_rng(5)
    world = spaced(rng, 6, -60, 60, scale=(1, 1, 0.3))
    m = built_map(world)
    m.add(world, np.eye(4))  # three clean sightings each
    m.add(np.array([[200.0, 0, 250]]), np.eye(4))  # a glint seen once
    wobbly = np.array([[-200.0, 0, 250]])
    m.add(wobbly, np.eye(4))
    m.add(wobbly + [2.9, 0, 0], np.eye(4))
    m.add(wobbly + [-1.4, 0, 0], np.eye(4))  # three sightings spread over 4.3 mm: ~1.8 mm RMS
    rel = set(m.reliable().tolist())
    assert rel == set(range(6))
    assert m.scatter()[-1] > mm.RELIABLE_RMS_MM
    many = mm.MarkerMap()
    pts = spaced(rng, mm.RELIABLE_MAX + 6, -150, 150, scale=(1, 1, 0.2))
    for k in range(3):
        many.add(pts, np.eye(4))
    many.add(pts[:5], np.eye(4))  # these five are the most seen
    assert len(many.reliable()) == mm.RELIABLE_MAX and set(range(5)) <= set(many.reliable().tolist())


def test_global_seed_needs_spread_and_agreement():
    rng = np.random.default_rng(6)
    world = np.array([[0, 0, 250.0], [30, 2, 250], [62, -1, 251], [15, 9, 250.5]])  # a thin strip (~10 mm high)
    m = built_map(world)
    assert m.match_global(world) is None
    assert m.last_check["result"] in ("too little spread", "no unique match")
    spread = spaced(rng, 6, -60, 60, scale=(1, 1, 0.3))
    m = built_map(spread)
    found = m.match_global(spread)
    assert found is not None and m.last_check["result"] == "ok" and m.last_check["spread_mm"] >= mm.MIN_SPREAD_MM
    bent = spread.copy()
    bent[[0, 1, 2], 2] += np.array([2.6, -2.6, 2.6])  # within the 3 mm inlier gate, but not the stored pattern
    assert m.match_global(bent) is None and m.last_check["result"] in ("disagrees with pattern", "no unique match")


def test_vectorised_search_matches_the_exhaustive_one():
    import itertools

    def exhaustive(frame_pts, map_pts):
        frame_pts = frame_pts[:mm.MAX_SEARCH]
        map_idx, map_sides, _ = mm.triangles(map_pts)
        f_idx, f_sides, f_h = mm.triangles(frame_pts)
        best = []
        for fi, fs, fh in zip(f_idx, f_sides, f_h):
            close = np.all(np.abs(map_sides - fs) <= mm.SIDE_MM + mm.SIDE_SHARE * map_sides, axis=1)
            for midx in map_idx[close]:
                for perm in itertools.permutations(midx):
                    t = mm.kabsch(frame_pts[fi], map_pts[list(perm)])
                    if np.linalg.norm(frame_pts[fi] @ t[:3, :3].T + t[:3, 3] - map_pts[list(perm)], axis=1).max() > mm.INLIER_MM:
                        continue
                    d = np.linalg.norm((frame_pts @ t[:3, :3].T + t[:3, 3])[:, None] - map_pts[None], axis=2).min(1)
                    best.append(((d < mm.INLIER_MM).sum(), fh, t))
        if not best:
            return None
        best.sort(key=lambda b: (-b[0], -b[1]))
        n, h, t = best[0]
        moved = frame_pts @ t[:3, :3].T + t[:3, 3]
        rivals = [b for b in best[1:] if b[0] == n
                  and np.linalg.norm(frame_pts @ b[2][:3, :3].T + b[2][:3, 3] - moved, axis=1).max() > mm.INLIER_MM]
        return None if rivals or n < 3 or (n == 3 and h < mm.MIN_TRIANGLE_HEIGHT_MM) else t

    rng = np.random.default_rng(7)
    for trial in range(30):
        n_map = int(rng.integers(6, 20))
        world = rng.uniform(-60, 60, (n_map, 3)) * [1, 1, 0.3] + [0, 0, 250]
        if trial % 4 == 1:
            world = np.vstack([world, world * [-1, 1, 1]])  # a mirrored layout: ambiguous answers must be refused
        k = int(rng.integers(3, min(9, n_map)))
        cam = world[rng.choice(n_map, k, replace=False)] + rng.normal(0, 0.3, (k, 3))
        if trial % 3 == 0:
            cam = np.vstack([cam, rng.uniform(-60, 60, (2, 3)) + [0, 0, 250]])
        a, b = exhaustive(cam, world), mm.search(cam, world)
        assert (a is None) == (b is None), trial
        if a is not None:
            assert np.allclose(a, b, atol=1e-6), trial
