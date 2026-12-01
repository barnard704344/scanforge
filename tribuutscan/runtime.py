"""CPU defaults for the concurrent capture, tracking and merge processes."""
import os


def realtime_threads():
    """Set bounded native pools before workers import their numerical libraries.

    Camera-sized operations otherwise fan out across every logical CPU in each
    process and compete with capture and GPU submissions. Explicit user choices
    take precedence and the defaults propagate to spawned merge workers.
    """
    for name, value in (('OPENCV_FOR_THREADS_NUM', '1'), ('OMP_NUM_THREADS', '2'),
                        ('OPENBLAS_NUM_THREADS', '1')):
        os.environ.setdefault(name, value)
