import json
import os
from pathlib import Path
import subprocess
import sys


def test_realtime_native_pools_are_bounded_before_import_and_overrides_survive():
    root = Path(__file__).resolve().parents[1]
    names = ('OPENCV_FOR_THREADS_NUM', 'OMP_NUM_THREADS', 'OPENBLAS_NUM_THREADS')
    env = {key: value for key, value in os.environ.items() if key not in names}
    code = ('from tribuutscan.runtime import realtime_threads; realtime_threads(); '
            'import os,json,cv2; print(json.dumps([cv2.getNumThreads(), '
            'os.environ["OMP_NUM_THREADS"],os.environ["OPENBLAS_NUM_THREADS"]]))')
    result = subprocess.check_output([sys.executable, '-c', code], cwd=root, env=env, text=True)
    assert json.loads(result) == [1, '2', '1']
    env.update(dict(zip(names, ('3', '4', '5'))))
    result = subprocess.check_output([sys.executable, '-c', code], cwd=root, env=env, text=True)
    assert json.loads(result) == [3, '4', '5']
    clean = {key: value for key, value in env.items() if key not in names}
    for entry in ('tribuutscan.webapp', 'tribuutscan.trackbench'):
        launched = code.replace('from tribuutscan.runtime import realtime_threads; realtime_threads();',
                                f'import {entry};')
        result = subprocess.check_output([sys.executable, '-c', launched], cwd=root, env=clean, text=True)
        assert json.loads(result) == [1, '2', '1'], entry


def test_cancelled_take_summary_contains_timing_and_loss_reasons_without_raw_data():
    from types import SimpleNamespace
    from tribuutscan.livescan import scan_summary
    scanner = SimpleNamespace(stats=dict(frames=100, lost=40, merged=20, recovery_confirmed=1,
        recovery_rejected=2), track_log=[(0, 'tracked', None), (1, 'too few points', None)])
    text = scan_summary(scanner, dict(feed=4., frames=100))
    assert '100 frames, 40 lost, 20 merged' in text and '40.0 ms' in text
    assert 'too few points' in text and 'recovery confirmed 1, rejected 2' in text
