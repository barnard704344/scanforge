"""A map of the scanning markers in world coordinates, and matching a frame's markers to it. numpy only.

Markers are uncoded (all look alike), so they are matched by geometry: with a predicted pose, by
nearest neighbour and then by checking that the distances between markers agree (they do not change
as the scanner moves); without one (re-finding, continuing a scan), by comparing the side lengths of
marker triangles. Symmetric or collinear layouts are refused: place markers irregularly.
Positions are mm; poses are camera -> world 4x4 in metres (like cloud.Scanner).
"""
import itertools

import numpy as np

TRUSTED = 2  # sightings before a marker is used to re-find without a prediction
MATCH_MM = 10.0  # predicted position to map marker: nearest neighbour within this
PAIR_MM = 2.0  # distances between matched markers must agree to this
SIDE_MM, SIDE_SHARE = 2.0, 0.01  # triangle sides agree to 2 mm + 1%
INLIER_MM = 3.0  # a marker fits a pose if it lands this close to its map marker
MIN_TRIANGLE_HEIGHT_MM = 15.0  # a 3-marker match needs a triangle at least this "fat"
MAX_SEARCH = 10  # triangle search uses at most this many frame markers (the work grows with the cube)
# Seeding a pose without a prediction (match_global) uses only reliable map markers: seen TRUSTED times, their
# sightings agreeing to RELIABLE_RMS_MM, the RELIABLE_MAX most seen. A live map collects false detections and
# drifted duplicates (a 1358-frame take: 142 map markers for ~25 stickers, 63 of them seen once), and the
# triangle search over all of them took a median 49 ms and up to 0.77 s a call while succeeding 11% of the time.
RELIABLE_RMS_MM = 1.5
RELIABLE_MAX = 24
# A seed must also agree with the stored pattern (RMS of its matched markers) and spread across the view:
# three markers in a near line, or a tight cluster, pin the rotation poorly however well they match.
AGREE_RMS_MM = 1.5
MIN_SPREAD_MM = 15.0  # the matched markers' widest triangle must be at least this high (MIN_TRIANGLE_HEIGHT_MM)


def kabsch(src, dst):
    """Rigid transform (4x4, same units as the points) that best maps src (N, 3) onto dst (N, 3)."""
    cs, cd = src.mean(0), dst.mean(0)
    u, _, vt = np.linalg.svd((src - cs).T @ (dst - cd))
    d = np.sign(np.linalg.det(vt.T @ u.T))
    r = vt.T @ np.diag([1, 1, d]) @ u.T
    t = np.eye(4)
    t[:3, :3], t[:3, 3] = r, cd - r @ cs
    return t


def to_pose(t_mm):
    """A 4x4 with mm translation as a pose with metres."""
    out = t_mm.copy()
    out[:3, 3] = t_mm[:3, 3] / 1000
    return out


def apply(pose, pts_mm):
    return pts_mm @ pose[:3, :3].T + pose[:3, 3] * 1000


def consistent(frame_pts, map_pts, tol=PAIR_MM):
    """Largest subset of matched pairs whose pairwise distances agree (greedy: drop the worst)."""
    keep = list(range(len(frame_pts)))
    while len(keep) >= 2:
        f, m = frame_pts[keep], map_pts[keep]
        err = np.abs(np.linalg.norm(f[:, None] - f[None], axis=2) - np.linalg.norm(m[:, None] - m[None], axis=2))
        worst = err.max(1)
        if worst.max() <= tol:
            break
        keep.pop(int(np.argmax(worst)))
    return keep


def triangles(pts):
    """All marker triangles that are not near-collinear: (index triples (K, 3), sorted sides (K, 3), heights)."""
    idx = np.array(list(itertools.combinations(range(len(pts)), 3)), int).reshape(-1, 3)
    a, b, c = pts[idx[:, 0]], pts[idx[:, 1]], pts[idx[:, 2]]
    sides = np.sort(np.stack([np.linalg.norm(a - b, axis=1), np.linalg.norm(b - c, axis=1),
                              np.linalg.norm(c - a, axis=1)], 1), axis=1)
    heights = np.linalg.norm(np.cross(b - a, c - a), axis=1) / np.maximum(sides[:, 2], 1e-9)
    keep = heights > 5.0
    return idx[keep], sides[keep], heights[keep]


PERMS = np.array(list(itertools.permutations(range(3))))


def _ordered(pts, idx, sides_tol=None):
    """Each triangle's vertices ordered by the length of the side opposite them (shortest first), and
    whether two of its sides are too alike for that order to be sure."""
    a, b, c = pts[idx[:, 0]], pts[idx[:, 1]], pts[idx[:, 2]]
    opp = np.stack([np.linalg.norm(b - c, axis=1), np.linalg.norm(c - a, axis=1), np.linalg.norm(a - b, axis=1)], 1)
    order = np.argsort(opp, axis=1)
    s = np.take_along_axis(opp, order, 1)
    tie = np.zeros(len(idx), bool) if sides_tol is None else \
        (np.diff(s, axis=1) <= SIDE_MM + SIDE_SHARE * s[:, 1:]).any(1)
    return np.take_along_axis(idx, order, 1), tie


def batch_kabsch(src, dst):
    """kabsch for (K, n, 3) point sets at once: (K, 4, 4)."""
    cs, cd = src.mean(1, keepdims=True), dst.mean(1, keepdims=True)
    h = np.einsum("kni,knj->kij", src - cs, dst - cd)
    u, _, vt = np.linalg.svd(h)
    d = np.sign(np.linalg.det(np.einsum("kji,klj->kil", vt, u)))  # det(V U^T)
    fix = np.ones((len(src), 3))
    fix[:, 2] = d
    r = np.einsum("kji,kj,klj->kil", vt, fix, u)  # V diag U^T
    t = np.tile(np.eye(4), (len(src), 1, 1))
    t[:, :3, :3] = r
    t[:, :3, 3] = cd[:, 0] - np.einsum("kij,kj->ki", r, cs[:, 0])
    return t


def search(frame_pts, map_pts):
    """Best transform (4x4, mm) placing frame_pts on map_pts by triangle matching, or None if there
    are too few inliers or an equally good, different answer (a symmetric layout). Every pair of frame
    and map triangles with matching sides is solved at once (numpy): vertices correspond by the side
    opposite them, all six ways where two sides are alike; the frame side is capped at MAX_SEARCH markers
    (best first)."""
    if len(frame_pts) < 3 or len(map_pts) < 3:
        return None
    frame_pts = frame_pts[:MAX_SEARCH]
    map_idx, map_sides, _ = triangles(map_pts)
    f_idx, f_sides, f_heights = triangles(frame_pts)
    if not len(map_idx) or not len(f_idx):
        return None
    close = np.all(np.abs(map_sides[None] - f_sides[:, None]) <= SIDE_MM + SIDE_SHARE * map_sides[None], axis=2)
    fi, mi = np.nonzero(close)
    if not len(fi):
        return None
    f_ord, f_tie = _ordered(frame_pts, f_idx, True)
    m_ord, m_tie = _ordered(map_pts, map_idx, True)
    tie = f_tie[fi] | m_tie[mi]
    src_idx = [f_ord[fi[~tie]]]
    dst_idx = [m_ord[mi[~tie]]]
    who = [fi[~tie]]
    if tie.any():  # alike sides: every correspondence (the symmetric answers must be seen to be refused)
        ft, mt = fi[tie], mi[tie]
        src_idx.append(np.repeat(f_ord[ft], len(PERMS), axis=0))
        dst_idx.append(m_ord[mt][:, PERMS].reshape(-1, 3))
        who.append(np.repeat(ft, len(PERMS)))
    src_idx, dst_idx, who = np.concatenate(src_idx), np.concatenate(dst_idx), np.concatenate(who)
    f3, m3 = frame_pts[src_idx], map_pts[dst_idx]
    ts = batch_kabsch(f3, m3)
    moved = np.einsum("kij,knj->kni", ts[:, :3, :3], f3) + ts[:, None, :3, 3]
    ok = np.linalg.norm(moved - m3, axis=2).max(1) <= INLIER_MM
    if not ok.any():
        return None
    ts, who = ts[ok], who[ok]
    best = []
    for chunk in range(0, len(ts), 4096):
        t = ts[chunk:chunk + 4096]
        all_moved = np.einsum("kij,nj->kni", t[:, :3, :3], frame_pts) + t[:, None, :3, 3]
        d = np.linalg.norm(all_moved[:, :, None] - map_pts[None, None], axis=3).min(2)
        best.extend(zip((d < INLIER_MM).sum(1).tolist(), f_heights[who[chunk:chunk + 4096]].tolist(), t))
    best.sort(key=lambda b: (-b[0], -b[1]))
    inliers, height, t = best[0]
    moved = frame_pts @ t[:3, :3].T + t[:3, 3]
    differs = lambda t2: np.linalg.norm(frame_pts @ t2[:3, :3].T + t2[:3, 3] - moved, axis=1).max() > INLIER_MM
    rivals = [b for b in best[1:] if b[0] == inliers and differs(b[2])]  # an equally good, different answer
    if rivals or inliers < 3 or (inliers == 3 and height < MIN_TRIANGLE_HEIGHT_MM):
        return None  # too few, or ambiguous (a symmetric layout)
    return t


def spread_mm(pts):
    """Height (mm) of the widest triangle the points make: how well they pin a rotation (0 below 3)."""
    if len(pts) < 3:
        return 0.0
    _, sides, heights = triangles(np.asarray(pts, float))
    return float(heights.max()) if len(heights) else 0.0


class MarkerMap:
    def __init__(self, add_mm=INLIER_MM):
        self.add_mm = add_mm  # a sighting this close to a map marker is that marker (else a new one)
        self.pos = np.empty((0, 3))  # world mm, running means
        self.count = np.empty(0, int)  # sightings; a false detection rarely gets a second one
        self.m2 = np.empty(0)  # summed squared distance of sightings from their running mean (scatter, Welford)
        self.last_check = None  # match_global's last verdict, for diagnostics: {"result", ...}

    def __len__(self):
        return len(self.pos)

    def match_predicted(self, frame_pts, pose):
        """[(frame index, map index)] for markers near where `pose` puts them, distance-checked."""
        if not len(self) or not len(frame_pts):
            return []
        world = apply(pose, frame_pts)
        d = np.linalg.norm(world[:, None] - self.pos[None], axis=2)
        pairs = [(i, int(np.argmin(d[i]))) for i in range(len(world))
                 if d[i].min() < MATCH_MM and int(np.argmin(d[:, np.argmin(d[i])])) == i]  # mutual nearest
        if len(pairs) < 2:
            return pairs
        f, m = np.array([p[0] for p in pairs]), np.array([p[1] for p in pairs])
        return [pairs[k] for k in consistent(frame_pts[f], self.pos[m])]

    def scatter(self):
        """RMS distance (mm) of each marker's sightings from its mean (0 for a single sighting)."""
        m2 = self.m2 if len(self.m2) == len(self.count) else np.resize(np.append(self.m2, 0.0), len(self.count))
        return np.sqrt(m2 / np.maximum(self.count, 1))

    def reliable(self):
        """Indices of the map markers a pose may be seeded from, most seen first: TRUSTED sightings that agree
        to RELIABLE_RMS_MM, at most RELIABLE_MAX."""
        ok = np.nonzero((self.count >= TRUSTED) & (self.scatter() <= RELIABLE_RMS_MM))[0]
        return ok[np.argsort(-self.count[ok], kind="stable")][:RELIABLE_MAX]

    def match_global(self, frame_pts):
        """Pose (4x4, metres) placing the frame's markers on the map without a prediction, or None.

        Triangles are matched against the reliable map markers (reliable()); the pose is then refined on
        every reliable marker that fits (the camera position is sensitive to marker noise: a few mm of
        lever arm when the markers are nearly coplanar and 25 cm away). The seed is refused unless its
        matched markers agree with the stored pattern (AGREE_RMS_MM) and spread across the view
        (MIN_SPREAD_MM). The verdict is kept in last_check.
        """
        frame_pts = np.asarray(frame_pts, float).reshape(-1, 3)
        use = self.reliable()
        self.last_check = {"result": "few", "frame": len(frame_pts), "reliable": int(len(use))}
        if len(frame_pts) < 3 or len(use) < 3:
            return None
        t = search(frame_pts, self.pos[use])
        if t is None:
            self.last_check["result"] = "no unique match"
            return None
        moved = frame_pts @ t[:3, :3].T + t[:3, 3]
        d = np.linalg.norm(moved[:, None] - self.pos[use][None], axis=2)
        pairs = [(i, int(use[np.argmin(d[i])])) for i in range(len(frame_pts)) if d[i].min() < INLIER_MM]
        if len({m for _, m in pairs}) != len(pairs) or len(pairs) < 3:
            self.last_check["result"] = "few"
            return None
        pose = self.pose_from(frame_pts, pairs)
        f = frame_pts[[p[0] for p in pairs]]
        rms = float(np.sqrt(np.mean(np.sum((apply(pose, f) - self.pos[[p[1] for p in pairs]]) ** 2, axis=1))))
        spread = spread_mm(f)
        self.last_check.update(matched=len(pairs), rms_mm=round(rms, 2), spread_mm=round(spread, 1))
        if rms > AGREE_RMS_MM:
            self.last_check["result"] = "disagrees with pattern"
            return None
        if spread < MIN_SPREAD_MM:
            self.last_check["result"] = "too little spread"
            return None
        self.last_check["result"] = "ok"
        return pose

    def pose_from(self, frame_pts, pairs):
        """Pose (metres) from matched pairs (at least 3), by Kabsch."""
        f = frame_pts[[p[0] for p in pairs]]
        m = self.pos[[p[1] for p in pairs]]
        return to_pose(kabsch(f, m))

    def add(self, frame_pts, pose):
        """Fold this frame's markers (camera mm) into the map at a known pose."""
        if not len(frame_pts):
            return
        for w in apply(pose, frame_pts):
            if len(self):
                d = np.linalg.norm(self.pos - w, axis=1)
                k = int(np.argmin(d))
                if d[k] < self.add_mm:  # the pose is final here: a marker lands within a few mm
                    if len(self.m2) != len(self.count):
                        self.m2 = np.resize(np.append(self.m2, 0.0), len(self.count))
                    self.count[k] += 1
                    delta = w - self.pos[k]
                    self.pos[k] += delta / self.count[k]
                    self.m2[k] += float(delta @ (w - self.pos[k]))
                    continue
            self.pos = np.vstack([self.pos, w])
            self.count = np.append(self.count, 1)
            self.m2 = np.append(self.m2[:len(self.count) - 1], 0.0)

    def snapshot(self):
        return self.pos.copy(), self.count.copy(), self.m2.copy()

    def restore(self, state):
        self.pos, self.count = state[0], state[1]
        self.m2 = state[2] if len(state) > 2 else np.zeros(len(self.count))
