"""Depth cleanup for tracking (clean) and offline surface fusion (clean_mesh). NumPy only.

In order: outside the depth window; flying pixels where depth jumps between neighbours; surfaces
seen nearly edge-on (their depth is poor); a 1-pixel erosion of every edge; isolated speckle.
Thresholds are estimates for this scanner (depth noise ~1 mm at 25 cm).
Offline meshing instead uses local same-depth support without blanket erosion.
"""
import numpy as np

from .calib import CAMERA

JUMP_MM, JUMP_SHARE = 3.0, 0.015  # a neighbour farther than max(3 mm, 1.5% of z) is a depth jump
MAX_VIEW_DEG = 80.0  # surfaces seen at more than this from head-on are dropped
SPECKLE_WIN, SPECKLE_MIN = 7, 0.5  # a pixel needs half of its 7x7 window valid
MESH_SUPPORT_MM, MESH_SUPPORT_SHARE, MESH_SUPPORT_MIN = 1.0, 0.005, 5


def box_sum(a, k):
    """Sum over a k x k window around each pixel (zero padded)."""
    r = k // 2
    p = np.pad(a, r + 1).cumsum(0).cumsum(1)
    h, w = a.shape
    return p[k:k + h, k:k + w] - p[:h, k:k + w] - p[k:k + h, :w] + p[:h, :w]


def clean(raw, stride=1, origin=(0, 0)):
    """Return a copy of a raw depth frame with doubtful pixels set to 0 (invalid).

    With `stride`, `raw` is the every-`stride`-th-pixel grid of a frame (neighbours are `stride`
    pixels apart); cleaning only what tracking uses is ~stride^2 times cheaper. `origin` is the
    (column, row) of raw[0, 0] in the full frame, when `raw` is a cut-out.
    """
    z = np.where(raw > 0, CAMERA.depth_mm(raw), np.nan).astype(np.float32)
    near, far = CAMERA.window_mm
    with np.errstate(invalid="ignore"):
        ok = (z >= near) & (z <= far)
    z = np.where(ok, z, np.nan)
    # neighbour jumps (4-neighbourhood); a missing neighbour is not a jump
    limit = np.maximum(JUMP_MM, JUMP_SHARE * np.nan_to_num(z))
    jump = np.zeros_like(ok)
    for dz in (np.abs(z[:, 1:] - z[:, :-1]), np.abs(z[1:] - z[:-1])):
        big = np.nan_to_num(dz, nan=0.0)
        if dz.shape[1] < z.shape[1]:
            jump[:, 1:] |= big > limit[:, 1:]
            jump[:, :-1] |= big > limit[:, :-1]
        else:
            jump[1:] |= big > limit[1:]
            jump[:-1] |= big > limit[:-1]
    ok &= ~jump
    # grazing surfaces: normal from neighbours vs the viewing ray
    h, w = raw.shape
    vv, uu = np.mgrid[0:h, 0:w].astype(np.float32) * stride
    uu += origin[0]
    vv += origin[1]
    grid = CAMERA.backproject(uu, vv, z).astype(np.float32)
    dx, dy = np.full_like(grid, np.nan), np.full_like(grid, np.nan)
    dx[:, 1:-1] = grid[:, 2:] - grid[:, :-2]
    dy[1:-1] = grid[2:] - grid[:-2]
    n = np.cross(dx, dy)
    with np.errstate(invalid="ignore", divide="ignore"):
        cos = np.abs((n * grid).sum(-1)) / (np.linalg.norm(n, axis=-1) * np.linalg.norm(grid, axis=-1))
        ok &= ~(cos < np.cos(np.radians(MAX_VIEW_DEG)))
    # erode edges by one pixel, then drop speckle
    valid = ok.astype(np.int32)
    inner = np.zeros_like(ok)
    inner[1:-1, 1:-1] = (valid[1:-1, 1:-1] & valid[:-2, 1:-1] & valid[2:, 1:-1]
                         & valid[1:-1, :-2] & valid[1:-1, 2:]).astype(bool)
    ok = inner
    ok &= box_sum(ok.astype(np.int32), SPECKLE_WIN) >= SPECKLE_MIN * SPECKLE_WIN ** 2
    return np.where(ok, raw, 0).astype(raw.dtype)


def clean_mesh(raw, stride=1, origin=(0, 0)):
    """Preserve narrow observed surfaces for offline fusion; tracking still uses clean().

    Require five depth-consistent samples in a 3x3 neighbourhood. Reject intermediate
    flying pixels between opposing near/far surfaces, rather than stripping both
    sides of every discontinuity. Estimate grazing angle only within one surface.
    No depths are averaged or invented; fusion still requires repeated observations.
    """
    z = np.where(raw > 0, CAMERA.depth_mm(raw), np.nan).astype(np.float32)
    near, far = CAMERA.window_mm
    valid = np.isfinite(z) & (z >= near) & (z <= far)
    z = np.where(valid, z, np.nan)
    h, w = z.shape
    pad = np.pad(z, 1, constant_values=np.nan)
    at = lambda dx, dy: pad[1+dy:1+dy+h, 1+dx:1+dx+w]
    tolerance = np.maximum(MESH_SUPPORT_MM, MESH_SUPPORT_SHARE * z)
    limit = np.maximum(JUMP_MM, JUMP_SHARE * z)
    support = np.zeros(z.shape, np.uint8)
    bridge = np.zeros(z.shape, bool)
    with np.errstate(invalid='ignore'):
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                support += abs(at(dx, dy)-z) <= tolerance
        for dx, dy in ((1, 0), (0, 1), (1, 1), (1, -1)):
            a, b = at(dx, dy)-z, at(-dx, -dy)-z
            bridge |= ((a > limit) & (b < -limit)) | ((b > limit) & (a < -limit))
        same = np.ones(z.shape, bool)
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            same &= abs(at(dx, dy)-z) <= tolerance
    vv, uu = np.mgrid[0:h, 0:w].astype(np.float32) * stride
    grid = CAMERA.backproject(uu+origin[0], vv+origin[1], z).astype(np.float32)
    normal = np.zeros_like(grid)
    normal[1:-1, 1:-1] = np.cross(grid[1:-1, 2:]-grid[1:-1, :-2], grid[2:, 1:-1]-grid[:-2, 1:-1])
    with np.errstate(invalid='ignore', divide='ignore'):
        cosine = abs((normal*grid).sum(-1)) / (np.linalg.norm(normal, axis=-1)*np.linalg.norm(grid, axis=-1))
    grazing = same & (cosine < np.cos(np.radians(MAX_VIEW_DEG)))
    return np.where(valid & ~bridge & ~grazing & (support >= MESH_SUPPORT_MIN), raw, 0).astype(raw.dtype)
