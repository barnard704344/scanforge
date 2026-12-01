"""Dense colour-and-depth motion for a stationary scene, using Open3D's MIT implementation.

This supplies a motion proposal before subject selection. The volume tracker,
marker checks and recovery confirmation still decide whether a pose is accepted.
Arrays prepared beside tracking stay in camera coordinates, with depth in mm.
"""
import numpy as np

from .calib import CAMERA
from . import features, pointcloud

STEP = 4
MIN_PIXELS = 256
MIN_OVERLAP = .3  # relative to valid depth, rather than the mostly empty image


def prepare(frame):
    """(registered brightness, millimetre depth), or None for unavailable RGB-D."""
    if not any(key in frame for key in ('yuyv', 'color')):
        return None
    if len(CAMERA.dist) and np.any(CAMERA.dist):
        return None  # the dense solver expects a rectified pinhole depth image
    raw = frame['depth4'] if 'depth4' in frame else frame['depth'][::STEP, ::STEP]
    valid = raw > 0
    if np.count_nonzero(valid) < MIN_PIXELS:
        return None
    depth = np.where(valid, CAMERA.depth_mm(np.maximum(raw, 1)), 0).astype(np.float32)
    h, w = frame['shape'] if 'shape' in frame else frame['depth'].shape
    v, u = np.mgrid[0:h:STEP, 0:w:STEP]
    x, y = pointcloud.color_source(u, v, w, h, np.where(valid, depth, 250.))
    grey = np.ascontiguousarray(features.luma_of(frame)[y, x])
    return grey, depth


def overlap_ok(fitness, current, reference):
    """Open3D counts inliers against the whole image, even outside valid depth."""
    share = max(np.count_nonzero(current) / current.size,
                np.count_nonzero(reference) / reference.size)
    return bool(share > 0 and np.isfinite(fitness) and fitness >= MIN_OVERLAP * share)


class HybridMotion:
    """Small CPU image pyramids; no second GPU volume or sensor ownership."""

    def __init__(self):
        import open3d as o3d
        self.o3d = o3d
        odo = o3d.t.pipelines.odometry
        self.criteria = [odo.OdometryConvergenceCriteria(n) for n in (6, 4, 3)]
        # Metres: generic room-scale defaults are too permissive for a mug.
        self.loss = odo.OdometryLossParams(.008, .002, .05)
        self.intrinsics, self.camera_key = None, None

    def image(self, prepared):
        grey, depth = prepared
        rgb = np.ascontiguousarray(np.repeat(grey[:, :, None], 3, axis=2))
        image = self.o3d.t.geometry.Image
        tensor = self.o3d.core.Tensor
        return self.o3d.t.geometry.RGBDImage(image(tensor(rgb)), image(tensor(depth)))

    def solve(self, current, reference, init):
        """Current camera -> reference camera, metres; None leaves existing tracking in charge."""
        if current is None or reference is None or not np.isfinite(init).all():
            return None
        key = CAMERA.fx, CAMERA.fy, CAMERA.cx, CAMERA.cy
        if key != self.camera_key:
            fx, fy, cx, cy = key
            self.intrinsics = self.o3d.core.Tensor([[fx / STEP, 0, cx / STEP],
                                                   [0, fy / STEP, cy / STEP], [0, 0, 1]],
                                                  self.o3d.core.Dtype.Float64)
            self.camera_key = key
        try:
            result = self.o3d.t.pipelines.odometry.rgbd_odometry_multi_scale(
                self.image(current), self.image(reference), self.intrinsics,
                self.o3d.core.Tensor(init, self.o3d.core.Dtype.Float64), 1000.,
                (CAMERA.window_mm[1] + 20) / 1000., self.criteria,
                self.o3d.t.pipelines.odometry.Method.Hybrid, self.loss)
            pose = result.transformation.cpu().numpy()
        except RuntimeError:
            return None  # singular/unsupported image solve: preserve the established tracker
        if not overlap_ok(result.fitness, current[1], reference[1]) or not np.isfinite(result.inlier_rmse):
            return None
        if (not np.isfinite(pose).all() or not np.allclose(pose[3], [0, 0, 0, 1])
                or not np.allclose(pose[:3, :3].T @ pose[:3, :3], np.eye(3), atol=1e-5)
                or not np.isclose(np.linalg.det(pose[:3, :3]), 1., atol=1e-5)):
            return None
        return pose
