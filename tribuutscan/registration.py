"""Measure colour-to-depth registration on a scanner recording: how far colour lands from the depth it is
painted on (and from which marker centres are placed in 3D).

    .venv/bin/python -m tribuutscan.registration <recording-dir> [--frames 40] [--json out.json]

Markers are found in the colour image and located in the depth image through calib.CAMERA's colour model,
so a registration offset moves every marker's 3D centre sideways, by the offset times the distance over
the focal length. This checks the model on real frames without a target: the near side of each occluding
depth edge (a step of EDGE_STEP_MM or more between valid depth pixels) is mapped into the colour image at
its own distance, and the 2D shift that best lines those points up with colour edges (gradient magnitude,
bilinear) is searched over +-SEARCH_PX. A correct registration peaks at (0, 0). Reported per frame and as
a median over frames: the shift in colour pixels, its size in mm at the edges' median distance, and the
peak's sharpness (best score over the mean of the search window; below ~1.15 the frame says little:
weak object/background contrast or few edges).

What it cannot see: an error along the edges (it only measures across them, so a frame of mostly vertical
edges pins x, not y: the median over varied views is what to read), and a pure depth-scale error (the
depth law), which moves edges in depth, not across the image.
"""
import json
import sys
from pathlib import Path

import numpy as np

from . import calib
from . import frames as fr

EDGE_STEP_MM = 15.0  # a depth step at least this large between neighbours is an occluding edge
SEARCH_PX = 8.0  # shifts searched each way (colour pixels)
STEP_PX = 0.5
MIN_EDGES = 300  # edge pixels a frame needs to be measured
MIN_SHARPNESS = 1.15


def depth_edges(z):
    """(v, u) of depth pixels on the near side of an occluding edge, their distance (mm) and the unit image
    direction (du, dv) across the edge, towards the far side."""
    near = np.zeros(z.shape, bool)
    across = np.zeros(z.shape + (2,))
    valid = z > 0
    for dv, du in ((0, 1), (1, 0), (0, -1), (-1, 0)):  # (np.roll by +1 brings the pixel at -1 here)
        other = np.roll(np.roll(z, dv, 0), du, 1)
        ok = valid & (np.roll(np.roll(valid, dv, 0), du, 1)) & (other - z >= EDGE_STEP_MM)
        near |= ok
        across[ok] += (-du, -dv)
    near[:2], near[-2:], near[:, :2], near[:, -2:] = False, False, False, False
    v, u = np.nonzero(near)
    d = across[v, u]
    n = np.linalg.norm(d, axis=1)
    keep = n > 0
    return v[keep], u[keep], z[v, u][keep], d[keep] / n[keep, None]


def gradient(luma):
    """Colour gradients (gx, gy), lightly blurred (OpenCV when there, else numpy)."""
    g = luma.astype(np.float32)
    try:
        import cv2
        g = cv2.GaussianBlur(g, (5, 5), 1.0)
        return cv2.Sobel(g, cv2.CV_32F, 1, 0, ksize=3), cv2.Sobel(g, cv2.CV_32F, 0, 1, ksize=3)
    except ImportError:
        gx, gy = np.zeros_like(g), np.zeros_like(g)
        gx[:, 1:-1], gy[1:-1] = g[:, 2:] - g[:, :-2], g[2:] - g[:-2]
        return gx, gy


def bilinear(img, x, y):
    h, w = img.shape
    x0, y0 = np.floor(x).astype(int), np.floor(y).astype(int)
    ok = (x0 >= 0) & (y0 >= 0) & (x0 < w - 1) & (y0 < h - 1)
    x0, y0, fx, fy = x0[ok], y0[ok], x[ok] - x0[ok], y[ok] - y0[ok]
    top = img[y0, x0] * (1 - fx) + img[y0, x0 + 1] * fx
    bottom = img[y0 + 1, x0] * (1 - fx) + img[y0 + 1, x0 + 1] * fx
    return top * (1 - fy) + bottom * fy, ok


SHIFTS = np.arange(-SEARCH_PX, SEARCH_PX + 1e-9, STEP_PX)


def score_frame(luma, depth_raw, camera=None):
    """(score surface over SHIFTS x SHIFTS (dy rows, dx columns), edge count, median edge distance) or None.
    Each edge point scores the colour gradient across its depth edge (projected on the edge's direction),
    so texture running along the edge, or across it elsewhere, does not pull the peak."""
    cam = camera or calib.CAMERA
    z = cam.depth_mm(depth_raw) * (depth_raw > 0)
    v, u, zs, d = depth_edges(z)
    if len(u) < MIN_EDGES:
        return None
    if len(u) > 20000:
        keep = np.random.default_rng(0).choice(len(u), 20000, replace=False)
        u, v, zs, d = u[keep], v[keep], zs[keep], d[keep]
    x, y = cam.colour_px(u, v, zs)
    x, y = np.asarray(x, float), np.asarray(y, float)
    gx, gy = gradient(luma)
    score = np.zeros((len(SHIFTS), len(SHIFTS)))
    for i, dy in enumerate(SHIFTS):
        for j, dx in enumerate(SHIFTS):
            sx, ok = bilinear(gx, x + dx, y + dy)
            sy, _ = bilinear(gy, x + dx, y + dy)
            score[i, j] = np.abs(sx * d[ok, 0] + sy * d[ok, 1]).mean() if ok.sum() > MIN_EDGES // 2 else 0.0
    return score, int(len(u)), float(np.median(zs))


def peak_of(score):
    """(dx, dy) of a score surface's best shift (sub-step) and its sharpness (best over the mean)."""
    i, j = np.unravel_index(np.argmax(score), score.shape)
    mean = score[score > 0].mean() if (score > 0).any() else 0.0

    def peak(arr, k):  # sub-step parabola through the best and its neighbours
        if 0 < k < len(arr) - 1:
            a, b, c = arr[k - 1], arr[k], arr[k + 1]
            den = a - 2 * b + c
            return k + (0.5 * (a - c) / den if den < 0 else 0.0)
        return float(k)
    dx = -SEARCH_PX + STEP_PX * peak(score[i], j)
    dy = -SEARCH_PX + STEP_PX * peak(score[:, j], i)
    return (float(dx), float(dy)), (float(score[i, j] / mean) if mean else 0.0)


def measure_frame(luma, depth_raw, camera=None):
    """{"shift_px": (dx, dy), "sharpness", "edges", "z_mm", "score"} for one frame, or None (too few edges)."""
    out = score_frame(luma, depth_raw, camera)
    if out is None:
        return None
    score, edges, z = out
    (dx, dy), sharp = peak_of(score)
    return {"shift_px": (round(dx, 2), round(dy, 2)), "sharpness": round(sharp, 3), "edges": edges,
            "z_mm": round(z, 1), "score": score}


def measure(directory, n_frames=40):
    """Registration over `n_frames` frames spread through a recording: per frame and summary."""
    from .features import luma_of
    directory = Path(directory)
    total = sum(1 for _ in fr.read_raw(directory)) if n_frames else 0
    pick = set(np.linspace(0, max(total - 1, 0), min(n_frames, total)).round().astype(int).tolist())
    rows = []
    for i, bufs in enumerate(fr.read_raw(directory)):
        if i not in pick:
            continue
        depth = fr.decode_depth(bufs["depth"], fr.W, fr.H, bufs["bytesperline"])
        luma = luma_of({"yuyv": bufs["color"], "shape": (fr.H, fr.W)})
        out = measure_frame(luma, depth)
        if out is not None:
            rows.append({"index": i, **out})
    good = [r for r in rows if r["sharpness"] >= MIN_SHARPNESS]
    total_score = sum((r["score"] / r["score"].mean() for r in good), np.zeros((len(SHIFTS), len(SHIFTS))))
    for r in rows:
        r.pop("score")
    cam = calib.CAMERA
    fx = cam.colour["K"][0, 0] if cam.colour is not None else cam.fx
    summary = {"recording": str(directory.resolve()), "camera": cam.source, "mode": cam.mode,
               "frames_measured": len(rows), "frames_sharp": len(good)}
    if good:
        s = np.array([r["shift_px"] for r in good])
        z = float(np.median([r["z_mm"] for r in good]))
        med = np.median(s, axis=0)
        mad = np.median(np.abs(s - med), axis=0) * 1.4826
        (jx, jy), sharp = peak_of(total_score)  # every frame's surface summed: the joint estimate
        joint = np.array([jx, jy])
        summary.update(shift_px=[round(float(v), 2) for v in joint], joint_sharpness=round(sharp, 3),
                       per_frame_median_px=[round(float(v), 2) for v in med],
                       per_frame_spread_px=[round(float(v), 2) for v in mad],
                       shift_mm_at_edges=round(float(np.hypot(*joint) * z / fx), 2), edge_z_mm=round(z, 1),
                       verdict=("within half a pixel" if np.hypot(*joint) <= 0.5 else
                                "within a pixel" if np.hypot(*joint) <= 1.0 else "offset: recalibrate colour"))
    return summary, rows


def main():
    args = sys.argv[1:]
    opt = lambda name, default=None: args[args.index(name) + 1] if name in args else default
    paths = [a for a in args if not a.startswith("--") and a not in {opt("--frames"), opt("--json")}]
    if not paths:
        print(__doc__)
        sys.exit(2)
    summary, rows = measure(paths[0], int(opt("--frames", 40)))
    for r in rows:
        print(f"frame {r['index']:5d}: shift {r['shift_px']} px, sharpness {r['sharpness']:.2f}, "
              f"{r['edges']} edge px at {r['z_mm']} mm")
    print(json.dumps(summary, indent=1))
    if opt("--json"):
        Path(opt("--json")).write_text(json.dumps({"summary": summary, "frames": rows}, indent=1))


if __name__ == "__main__":
    main()
