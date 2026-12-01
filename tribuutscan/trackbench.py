"""Repeatable live-tracking benchmark on one raw recording: per-frame time, stalls, loss and doubling.

    .venv/bin/python -m tribuutscan.trackbench <recording-dir> [--frames N] [--label x] [--against run.json]
                                               [--fusion] [--csv] [--cloud] [--no-hybrid]

Replays a live scan's raw copy in this process through cl.Scanner exactly as the live worker builds its
frames (depth.LazyFrame with the strided depth, GPU tracking, live coverage, merge process), keeping the
recording's own startup choices (aim, automatic marker aim, picks, subject mode). Unlike `bench --live`
(worker frame rate through queues), each frame's own feed() time is measured and attributed to the
expensive calls made inside it, so stalls show up by cause rather than vanishing into an average.

Reported: ms/frame (mean, p50, p90, p99, max) after warm-up, frames over 50 and 100 ms, per-cause time
and calls, tracking statuses (lost, taken back, recoveries), pose jumps of accepted frames and the
doubled-surface ratio of the merged cloud (metrics.double_surface_ratio). With --fusion the merged frames
are also fused into a mesh to count triangles. The aim is fewer lost frames, less time and no doubled
surface -- not just a larger point count. Writes captures/bench/<stamp>-track-<label>.json (and a
per-frame CSV with --csv).
"""
import functools
import json
import os
import sys
import threading
import time
from collections import Counter, defaultdict
from pathlib import Path

from .runtime import realtime_threads
realtime_threads()

import numpy as np

from . import calib
from . import cloud as cl
from . import frames as fr
from . import metrics
from .depth import LazyFrame, decode_strided

BENCH = fr.CAPTURES / "bench"
WARMUP = 10
SLOW_MS = (50.0, 100.0)


def causes():
    """(owner, attribute, label) of the calls a frame's time is attributed to (inclusive; nested calls
    count in both, so the shares do not sum to the frame)."""
    from . import gputrack, scene, markers, rgbdmotion
    return [
        (rgbdmotion.HybridMotion, 'solve', 'motion: hybrid'),
        (cl.Scanner, "frame_markers", "markers: detect"),
        (cl, "isolate_mask", "object region"),
        (cl.Scanner, "gpu_source", "gpu: frame maps"),
        (cl.Scanner, "gpu_step", "gpu: track step"),
        (gputrack.Tracker, "solve", "gpu: solve"),
        (gputrack.Tracker, "fuse", "gpu: fuse"),
        (gputrack.Tracker, "coverage", "coverage"),
        (cl.Scanner, "collect_coverage", "coverage: collect"),
        (cl.Scanner, "orb_guess", "recovery: feature retry"),
        (cl.Scanner, "marker_check", "markers: verify pose"),
        (cl.Scanner, "shape_candidate", "recovery: shape after gap"),
        (cl.Scanner, "relock", "recovery: local relock"),
        (cl.Scanner, "refind_markers", "recovery: marker pattern"),
        (cl.Scanner, "refind_object_features", "recovery: object features"),
        (cl.Scanner, "refind_anywhere", "recovery: scene features"),
        (cl.Scanner, "refind_shape", "recovery: shape"),
        (cl.Scanner, "undo_point", "recovery: undo snapshot"),
        (cl.Scanner, "take_back", "recovery: take back"),
        (cl.Scanner, "remember_object_features", "object feature bank"),
        (cl.Scanner, "check_room", "room check"),
        (scene.Scene, "observe", "scene: observe"),
        (scene.Scene, "masks", "scene: masks"),
        (cl, "view_mask", "labels"),
        (markers, "detect_fast", "markers: detect (fast)"),
    ]


class Attribution:
    """Wraps the cause functions; per-frame seconds per cause on the main thread (others apart)."""

    def __init__(self, steps):
        self.steps, self.saved, self.frame = steps, [], defaultdict(float)
        self.total, self.calls = defaultdict(float), defaultdict(int)

    def __enter__(self):
        seen = set()
        for owner, name, label in self.steps:
            fn = owner.__dict__.get(name)
            if fn is None or (owner, name) in seen:
                continue
            seen.add((owner, name))
            self.saved.append((owner, name, fn))
            setattr(owner, name, self._timed(fn, label))
        return self

    def __exit__(self, *exc):
        for owner, name, fn in reversed(self.saved):
            setattr(owner, name, fn)

    def _timed(self, fn, label):
        @functools.wraps(fn)
        def timed(*args, **kwargs):
            if threading.current_thread() is not threading.main_thread():
                return fn(*args, **kwargs)
            t0 = time.perf_counter()
            try:
                return fn(*args, **kwargs)
            finally:
                dt = time.perf_counter() - t0
                self.frame[label] += dt
                self.total[label] += dt
                self.calls[label] += 1
        return timed

    def take(self):
        out, self.frame = dict(self.frame), defaultdict(float)
        return out


def frames_of(directory, ahead=2, colour_motion=False, hybrid_motion=False):
    """LazyFrames as the live worker makes them: its Reader thread decodes the strided depth and finds the
    markers beside tracking (livescan.Reader, markers_beside), up to `ahead` frames in hand."""
    import queue
    from .livescan import markers_beside, colour_motion_beside
    out = queue.Queue(maxsize=ahead)

    def read():
        try:
            for bufs in fr.read_raw(directory):
                t_c, _, t_d = bufs.get("t", (np.nan, np.nan, np.nan))
                depth4, cleared = decode_strided(bufs["depth"], fr.W, fr.H, bufs["bytesperline"])
                frame = LazyFrame(yuyv=bufs["color"], depth_raw=bufs["depth"], bytesperline=bufs["bytesperline"],
                                  depth4=depth4, cleared=cleared, shape=(fr.H, fr.W), t=t_d,
                                  skew_ms=(t_c - t_d) * 1000)
                found = markers_beside(bufs["color"])
                if found is not None:
                    frame["markers2d"] = found
                if colour_motion:
                    frame['tracking_features'] = colour_motion_beside(bufs['color'], bufs['depth'], bufs['bytesperline'])
                if hybrid_motion:
                    from .rgbdmotion import prepare
                    frame['tracking_rgbd'] = prepare(frame)
                out.put(frame)
        finally:
            out.put(None)

    threading.Thread(target=read, daemon=True).start()
    while (frame := out.get()) is not None:
        yield frame


def make_scanner(directory, merge_process=True):
    scanner = cl.Scanner("small", log=lambda m: None, mode=cl.recording_scene_mode(directory), track_with="gpu",
                         live_view=True, merge_process=merge_process, aim=cl.recording_aim(directory),
                         picks=cl.recording_picks(directory), piece_starts=cl.recording_piece_starts(directory))
    scanner.auto_marker_aim = cl.recording_automatic_aim(directory)
    scanner.add_source(Path(directory).resolve(), 0)
    return scanner


def marker_health(marker_map, stats):
    """The marker map at the end: markers, how many are reliable for seeding, their sightings' scatter, and
    how global seeds fared (stats["marker_seeds"])."""
    reliable = marker_map.reliable()
    scatter = marker_map.scatter()
    return {"map": int(len(marker_map)), "seen_once": int((marker_map.count == 1).sum()),
            "reliable": int(len(reliable)),
            "reliable_scatter_mm_median": round(float(np.median(scatter[reliable])), 3) if len(reliable) else None,
            "seeds": stats.get("marker_seeds", {})}


def doubled(scanner):
    """Doubled-surface ratio of the merged cloud (points seen at least twice), or None."""
    try:
        xyz, _, _, normals = scanner.output_cloud().points(cl.MIN_SEEN, with_normals=True)  # as saved
        if len(xyz) < 1000:
            return None, xyz
        return round(float(metrics.double_surface_ratio(xyz, normals)), 4), xyz
    except Exception as e:  # a metric failure should not lose the timing run
        return f"failed: {e}", np.zeros((0, 3))


def run(directory, frames=None, log=print, fusion=False, hybrid=True, cloud_path=None):
    directory = Path(directory)
    scanner = make_scanner(directory)
    if not hybrid:
        scanner.rgbd_motion = None
    rows = []
    replay_started = time.perf_counter()
    with Attribution(causes()) as att:
        source = frames_of(directory, colour_motion=scanner.scene.mode == 'still' and scanner.orb == 'frame'
                           and scanner.features is not None, hybrid_motion=scanner.rgbd_motion is not None)
        n = 0
        while frames is None or n < frames:
            frame = next(source, None)
            if frame is None:
                break
            att.take()
            before = len(scanner.track_log)
            t0 = time.perf_counter()
            scanner.feed(frame, n)
            ms = 1000 * (time.perf_counter() - t0)
            status = scanner.track_log[-1][1] if len(scanner.track_log) > before else "-"
            rows.append({"i": n, "ms": round(ms, 2), "status": status, "t": frame.get("t"),
                         "causes": {k: round(1000 * v, 2) for k, v in att.take().items() if v > 0.0005}})
            n += 1
            if n % 200 == 0:
                log(f"frame {n}: {np.mean([r['ms'] for r in rows[-200:]]):.1f} ms/frame recently")
        scanner.flush()
    replay_seconds = time.perf_counter() - replay_started
    markers = marker_health(scanner.marker_map, scanner.stats)
    backend = dict(tracker=scanner.track_with,
                   device=getattr(getattr(scanner.gpu, 'engine', None), 'device_name', None))
    scanner.close()
    timed = [r for r in rows if r["i"] >= WARMUP]
    ms = np.array([r["ms"] for r in timed]) if timed else np.zeros(1)
    per_cause = defaultdict(float)
    for r in timed:
        for k, v in r["causes"].items():
            per_cause[k] += v
    slow = [r for r in timed if r["ms"] > SLOW_MS[0]]
    slow_causes = defaultdict(float)
    for r in slow:
        for k, v in r["causes"].items():
            slow_causes[k] += v
    ratio, xyz = doubled(scanner)
    if cloud_path is not None:
        np.savez_compressed(cloud_path, xyz_mm=xyz)
    tracked = [(i, p) for i, _, p in scanner.track_log if p is not None]
    centre = xyz.mean(0) if len(xyz) else np.zeros(3)
    jumps = [j for k in range(len(scanner.pieces))
             for j in metrics.pose_jumps([t for t in tracked if scanner.piece_of(t[0]) == k], centre)]
    stats = scanner.stats
    report = {
        "recording": str(directory.resolve()), "frames": len(rows), "measured": len(timed), "warmup": WARMUP,
        "replay_seconds": round(replay_seconds, 3),
        "rgbd_motion": dict(enabled=scanner.rgbd_motion is not None, attempts=stats.get('rgbd_attempts', 0),
                            seeds=stats.get('rgbd_seeds', 0)),
        "ms": {"mean": round(float(ms.mean()), 2), "p50": round(float(np.percentile(ms, 50)), 2),
               "p90": round(float(np.percentile(ms, 90)), 2), "p99": round(float(np.percentile(ms, 99)), 2),
               "max": round(float(ms.max()), 2)},
        "over_ms": {str(int(s)): int((ms > s).sum()) for s in SLOW_MS},
        "statuses": dict(Counter(r["status"] for r in rows)),
        "lost": stats.get("lost"), "merged": stats.get("merged"),
        "recovery": {k: stats.get(k, 0) for k in ("recovery_searches", "recovery_candidates", "recovery_confirmed",
                                                   "recovery_rejected", "taken_back", "marker_refinds",
                                                   "object_feature_refinds", "relocked", "marker_seeded")},
        "cause_ms_per_frame": {k: round(v / max(len(timed), 1), 2) for k, v in sorted(per_cause.items(),
                                                                                      key=lambda kv: -kv[1])},
        "slow_frame_causes_ms": {k: round(v, 1) for k, v in sorted(slow_causes.items(), key=lambda kv: -kv[1])},
        "calls": dict(att.calls),
        "pose_jumps": jumps,
        "points": int(scanner.points_kept) if getattr(scanner, "points_kept", None) is not None else None,
        "output_points": int(len(xyz)),
        "doubled_surface_ratio": ratio,
        "markers": markers,
        "coverage": {k: stats.get(k, 0) for k in ("coverage_reused", "coverage_deferred")},
        "gpu_ms": stats.get("gpu_ms"),
        "camera": {"source": calib.CAMERA.source},
        "backend": backend,
        "native_threads": {name: os.environ.get(name) for name in
                           ('OPENCV_FOR_THREADS_NUM', 'OMP_NUM_THREADS', 'OPENBLAS_NUM_THREADS')},
    }
    if fusion:
        from . import fusion as fu
        engine, _ = fu.fuse(fu.scan_frames(scanner, "merged"), log=lambda m: None)
        vertices, triangles, _ = fu.extract(engine, scanner.output_mask)
        report["mesh_triangles"] = int(len(triangles))
    return report, rows


def show(report, against=None):
    a = against or {}
    def cmp(key, sub=None):
        now = report[key] if sub is None else report[key][sub]
        was = (a.get(key) if sub is None else (a.get(key) or {}).get(sub)) if a else None
        return f"{now}" + (f"  (was {was})" if was is not None else "")
    print(f"{report['measured']} frames timed of {report['frames']}; merged {cmp('merged')}, lost {cmp('lost')}")
    for k in ("mean", "p50", "p90", "p99", "max"):
        print(f"  ms {k:5s} {cmp('ms', k)}")
    for k in report["over_ms"]:
        print(f"  frames over {k} ms: {cmp('over_ms', k)}")
    print(f"  statuses: {report['statuses']}")
    print(f"  recovery: {report['recovery']}")
    print(f"  pose jumps: {report['pose_jumps']}")
    print(f"  doubled surface ratio: {cmp('doubled_surface_ratio')}; points {cmp('points')}")
    print(f"  markers: {report.get('markers')}; coverage {report.get('coverage')}")
    print("  ms/frame by cause (inclusive):")
    for k, v in list(report["cause_ms_per_frame"].items())[:14]:
        print(f"    {k:32s} {v:7.2f}")
    print("  time inside frames over 50 ms, by cause (ms total):")
    for k, v in list(report["slow_frame_causes_ms"].items())[:10]:
        print(f"    {k:32s} {v:9.1f}")


def main():
    args = sys.argv[1:]
    opt = lambda name, default=None: args[args.index(name) + 1] if name in args else default
    values = {opt(f) for f in ("--frames", "--label", "--against")}
    paths = [a for a in args if not a.startswith("--") and a not in values]
    if not paths:
        print(__doc__)
        sys.exit(2)
    frames = int(opt("--frames")) if opt("--frames") else None
    BENCH.mkdir(parents=True, exist_ok=True)
    stem = BENCH / f"{time.strftime('%Y%m%d-%H%M%S')}-track-{opt('--label', 'run')}"
    report, rows = run(paths[0], frames, fusion="--fusion" in args, hybrid='--no-hybrid' not in args,
                       cloud_path=stem.with_suffix('.npz') if '--cloud' in args else None)
    against = json.loads(Path(opt("--against")).read_text()) if opt("--against") else None
    show(report, against)
    stem.with_suffix(".json").write_text(json.dumps(report, indent=2))
    if "--csv" in args:
        with open(stem.with_suffix(".csv"), "w") as f:
            f.write("index,ms,status,top_cause,top_ms\n")
            for r in rows:
                top = max(r["causes"].items(), key=lambda kv: kv[1], default=("", 0))
                f.write(f"{r['i']},{r['ms']},{r['status']},{top[0]},{top[1]}\n")
    print(f"-> {stem.with_suffix('.json')}")


if __name__ == "__main__":
    main()
