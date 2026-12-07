"""Conservative, persistent preparation of saved scans. No smoothing or hole filling."""
import json
import hashlib
from pathlib import Path
import re
import shutil
import uuid

import numpy as np

from . import view3d, mesh_exports

POLICY = 'automatic-cleanup.json'
CELLS = 'automatic-cleanup.npz'
BEFORE = 'prepared-before.ply'


def load(directory):
    directory = Path(directory)
    if not (directory / POLICY).exists():
        return None
    policy = json.loads((directory / POLICY).read_text())
    if policy.get('active'):
        with np.load(directory / CELLS, allow_pickle=False) as data:
            policy['keys'] = data['keys']
            for name in ('base_keys', 'review_keys', 'review_removed_keys', 'review_kept_keys', 'model_keys'):
                if name in data:
                    policy[name] = data[name]
    return policy


def keep(points, policy):
    mask = np.ones(len(points), bool)
    if not policy or not policy.get('active'):
        return mask
    from .cloud import pack
    if len(policy.get('keys', ())):
        keys = pack(np.floor(np.asarray(points) / policy['cell_mm'] + 1e-5).astype(np.int64))
        mask &= ~np.isin(keys, policy['keys'])
    if len(policy.get('review_removed_keys', ())):
        keys = pack(np.floor(np.asarray(points) / policy['base_cell_mm'] + 1e-5).astype(np.int64))
        mask &= ~np.isin(keys, policy['review_removed_keys'])
    return mask


def needs_upgrade(directory):
    path = Path(directory)/POLICY
    if not path.exists():
        return False
    policy = json.loads(path.read_text())
    return bool(policy.get('active') and policy.get('base_detected') and policy.get('base_method') != 'surface-evidence')


def fixed(policy):
    return bool(policy and policy.get('active') and (policy.get('platform_detected') or len(policy.get('base_keys', ())) or len(policy.get('review_removed_keys', ())) or len(policy.get('review_kept_keys', ())) or len(policy.get('model_keys', ())) or len(policy.get('keys', ()))))


def xyz(rec):
    return np.column_stack([rec[k] for k in ('x', 'y', 'z')]) * [1000, -1000, -1000]


def plane(directory):
    """Use the support plane established during capture; never guess from a flat part."""
    path = Path(directory) / 'scene.json'
    scene = json.loads(path.read_text()) if path.exists() else {}
    value = scene.get('plane')
    if scene.get('mode') != 'still' or value is None:
        return None
    normal, offset = np.asarray(value[0], float), float(value[1])
    if normal.shape != (3,) or not np.isfinite(normal).all() or not np.isfinite(offset) or not np.isclose(np.linalg.norm(normal), 1, atol=.01):
        return None
    return normal, offset


def platform_plane(points, support, session):
    """A broad support platform may sit above the saved desk plane.

    Require a broad, nearly circular lower surface, a well fitted outside annulus,
    and a smaller raised subject contained well inside it. Flat parts and outer
    rims alone cannot satisfy the raised-subject test.
    """
    if support is None or session.get('mode', 'still') != 'still' or len(points) < 1000:
        return support, False
    normal, offset = support
    axis = np.eye(3)[np.argmin(abs(normal))]
    u = np.cross(normal, axis); u /= np.linalg.norm(u); v = np.cross(normal, u)
    q = np.column_stack([points @ u, points @ v]); height = points @ normal + offset
    center = np.median(q, axis=0); radius = np.linalg.norm(q-center, axis=1)
    outer = np.percentile(radius, 95)
    span = np.percentile(q, 98, axis=0) - np.percentile(q, 2, axis=0)
    if outer < 30 or span.min() / span.max() < .8:
        return support, False
    annulus = (radius > outer*.78) & (radius < outer) & (height <= np.percentile(height, 60))
    if annulus.sum() < 200:
        return support, False
    sample = np.flatnonzero(annulus)[::max(1, int(annulus.sum()/10000))]
    design = np.column_stack([q[sample], np.ones(len(sample))]); target = height[sample]
    good = np.ones(len(sample), bool)
    for _ in range(3):
        fit = np.linalg.lstsq(design[good], target[good], rcond=None)[0]
        error = target - design @ fit
        good = abs(error) <= 1.5
        if good.sum() < max(100, len(sample)*.65):
            return support, False
    if np.linalg.norm(fit[:2]) > np.tan(np.radians(3)) or fit[2] < 5:
        return support, False
    raised = height - (q @ fit[:2] + fit[2]) > 4
    if raised.sum() < max(100, len(points)*.01):
        return support, False
    raised_span = np.percentile(q[raised], 98, axis=0) - np.percentile(q[raised], 2, axis=0)
    if (raised_span > span*.8).any() or np.linalg.norm(np.median(q[raised],axis=0)-center) > outer*.25:
        return support, False
    refined = normal - fit[0]*u - fit[1]*v
    length = np.linalg.norm(refined)
    return (refined/length, (offset-fit[2])/length), True


def surface_base(points, rec, support, spacing):
    """Remove measured support surface, preserving connected low model surfaces.

    Height supplies high-confidence object seeds. When chromaticity separates the
    object from the surrounding support, grow its measured surface through that
    evidence, including low lips. Conflicting evidence is retained for review.
    Persistent voxel exclusions replace a global plane cut for all later meshes.
    """
    from .cloud import connected_piece, pack, STEPS_26
    normal, offset = support
    height = points @ normal + offset
    axis = np.eye(3)[np.argmin(abs(normal))]
    u = np.cross(normal, axis); u /= np.linalg.norm(u); v = np.cross(normal, u)
    q = np.column_stack([points @ u, points @ v])
    radius = np.linalg.norm(q - np.median(q, axis=0), axis=1)
    outer = np.percentile(radius, 95)
    background = (radius > outer*.78) & (radius <= outer) & (abs(height) < 3)
    if background.sum() < 20:
        background = abs(height) < .5
    band = max(.5, min(3., float(np.percentile(abs(height[background]), 99) + .25))) if background.any() else .5
    high = height > max(3., band + 1.)
    seeds = high & (radius < outer*.7)
    separated = False
    candidate = height > max(.1, min(.5, band*.25))
    try:
        import cv2
        rgb = np.column_stack([rec[k] for k in ('red', 'green', 'blue')]).astype(np.float32)/255
        ab = cv2.cvtColor(rgb[:, None, :], cv2.COLOR_RGB2LAB)[:, 0, 1:]
        if background.sum() >= 20 and seeds.sum() >= 20:
            base_colour, object_colour = np.median(ab[background], axis=0), np.median(ab[seeds], axis=0)
            direction = object_colour - base_colour; separation = np.linalg.norm(direction)
            if separation >= 4:
                projection = ab @ (direction/separation)
                background_high = np.percentile(projection[background], 95)
                object_low = np.percentile(projection[seeds], 5)
                if object_low > background_high:
                    threshold = (background_high + object_low)/2
                    strong = projection > np.median(projection[seeds])
                    candidate = ((projection > threshold) & (height > -.5)) | strong | high
                    seeds &= projection > threshold
                    separated = True
    except ImportError:
        pass  # geometry alone keeps ambiguous low material instead of assuming it is support
    if not separated and seeds.any() and ((height > .1) & ~high).sum() >= 20:
        # When a thin feature shares the base's colour, its contact area cannot
        # be identified reliably. Keep the region enclosed by the raised model
        # for explicit review instead of shaving it off by height.
        try:
            import cv2
            cells = np.floor(q).astype(np.int64); origin = cells.min(axis=0)-2
            ij = cells-origin; shape = ij.max(axis=0)+3
            if np.prod(shape) <= 4000000:
                image = np.zeros(tuple(shape), np.uint8)
                hull = cv2.convexHull(ij[seeds][:, ::-1].astype(np.int32))
                cv2.fillConvexPoly(image, hull, 1)
                candidate |= image[ij[:, 0], ij[:, 1]].astype(bool) & (height > -.5)
        except ImportError:
            pass
    foreground = np.zeros(len(points), bool)
    ids = np.flatnonzero(candidate)
    if seeds.any():
        foreground[ids] = connected_piece(points[ids], seeds[ids], max(1., 2*spacing))
    else:
        foreground = height > .5
    side = np.zeros(len(points), bool)
    near = foreground.copy()
    if foreground.any():
        # Only a small neighbourhood of the measured subject can be a low side wall.
        # Do not preserve the platform's unrelated outer vertical rim.
        cells = np.floor(q).astype(np.int64)
        origin = cells.min(axis=0)-4; ij = cells-origin; shape = ij.max(axis=0)+5
        if np.prod(shape) <= 4000000:
            try:
                import cv2
                image = np.ones(tuple(shape), np.uint8)
                image[ij[foreground, 0], ij[foreground, 1]] = 0
                distance = cv2.distanceTransform(image, cv2.DIST_L2, 5)[ij[:, 0], ij[:, 1]]
                near = distance <= 2
            except ImportError:
                pass
        if all(k in rec.dtype.names for k in ('nx', 'ny', 'nz')):
            normals = np.column_stack([rec[k] for k in ('nx', 'ny', 'nz')]) * [1, -1, -1]
            length = np.linalg.norm(normals, axis=1)
            side = near & (length > .5) & (abs(normals @ normal) < .8*length) & (height > -.75)
    uncertain = near & ~foreground & ~side & (height > .5) & ~high
    if not separated:
        uncertain |= foreground & ~high
    removed = ~high & ~foreground & ~side & ~uncertain
    cell_mm = max(.5, min(1.5, 2*spacing))
    cells = pack(np.floor(points/cell_mm + 1e-5).astype(np.int64))
    rejected, protected = np.unique(cells[removed]), np.unique(cells[~removed])
    halo = np.unique(np.concatenate([rejected, (rejected[:, None]+STEPS_26).ravel()]))
    base_keys = halo[~np.isin(halo, protected)]
    # Sharing a voxel with retained model material is uncertainty, never a reason to erase it.
    actual_removed = np.isin(cells, base_keys)
    uncertain |= removed & ~actual_removed
    review_keys = np.unique(cells[uncertain])
    return ~actual_removed, base_keys, review_keys, dict(base_method='surface-evidence', base_cell_mm=cell_mm,
        colour_separated=separated, model_points_protected=int((foreground|side).sum()),
        uncertain_base_points=int(uncertain.sum()), base_noise_band_mm=round(band, 3))


def base_keep(points, policy, remove_base=True):
    if not policy or not policy.get('active') or not remove_base or not policy.get('support_plane'):
        return np.ones(len(points), bool)
    if policy.get('base_method') == 'surface-evidence':
        from .cloud import pack
        cells = pack(np.floor(np.asarray(points)/policy['base_cell_mm'] + 1e-5).astype(np.int64))
        return ~np.isin(cells, policy.get('base_keys', ()))
    # Older working copies retain their original rule until explicitly re-prepared.
    normal, offset = policy['support_plane']
    from .cloud import OBJECT_ABOVE_MM
    return np.asarray(points) @ normal + offset > OBJECT_ABOVE_MM


def protected_model_mask(points, policy):
    """Known model cells override the capture-time height cut, including low kept lips."""
    if not policy or not policy.get('active'):
        return np.zeros(len(points), bool)
    from .cloud import STEPS_26
    accepted = policy.get('review_kept_keys', np.empty(0, np.int64))
    if len(accepted):
        accepted = np.unique(np.concatenate([accepted, (accepted[:, None]+STEPS_26).ravel()]))
    keys = np.union1d(policy.get('model_keys', np.empty(0, np.int64)), accepted)
    if not len(keys):
        return np.zeros(len(points), bool)
    from .cloud import pack
    cells = pack(np.floor(np.asarray(points)/policy['base_cell_mm'] + 1e-5).astype(np.int64))
    return np.isin(cells, keys)


def review_mask(points, policy):
    if not policy or not policy.get('active') or not len(policy.get('review_keys', ())):
        return np.zeros(len(points), bool)
    from .cloud import pack
    cells = pack(np.floor(np.asarray(points)/policy['base_cell_mm'] + 1e-5).astype(np.int64))
    return np.isin(cells, policy['review_keys'])


def review_areas(directory):
    """Pending, connected review areas in the CURRENT retained cloud, with stable IDs."""
    from .cloud import pack, STEPS_26
    directory = Path(directory); policy = load(directory)
    rec = view3d.read_ply(directory/'cloud.ply')
    if not policy or not policy.get('active') or not len(policy.get('review_keys', ())):
        return [], rec, np.full(len(rec), -1, int)
    xyz_mm = xyz(rec)
    cells = pack(np.floor(xyz_mm/policy['base_cell_mm'] + 1e-5).astype(np.int64))
    selected = review_mask(xyz_mm, policy)
    present = np.unique(cells[selected]); remaining = set(map(int, present))
    groups, assignment = [], {}
    for start in present:
        start = int(start)
        if start not in remaining:
            continue
        remaining.remove(start); frontier = [start]; group = []
        while frontier:
            key = frontier.pop(); group.append(key)
            for step in STEPS_26:
                neighbour = key + int(step)
                if neighbour in remaining:
                    remaining.remove(neighbour); frontier.append(neighbour)
        keys = np.array(sorted(group), dtype=np.int64)
        for key in group:
            assignment[key] = len(groups)
        groups.append(keys)
    labels = np.full(len(rec), -1, int)
    labels[selected] = [assignment[int(key)] for key in cells[selected]]
    points = xyz_mm * [.001, -.001, -.001]
    counts = np.bincount(labels[selected], minlength=len(groups))
    low = np.full((len(groups), 3), np.inf); high = -low.copy(); sums = np.zeros_like(low)
    np.minimum.at(low, labels[selected], points[selected]); np.maximum.at(high, labels[selected], points[selected])
    np.add.at(sums, labels[selected], points[selected])
    areas = [dict(id=hashlib.sha256(keys.astype('<i8').tobytes()).hexdigest()[:24],
                  points=int(counts[i]), center=(sums[i]/counts[i]).tolist(),
                  bounds=[low[i].tolist(), high[i].tolist()], _keys=keys, _label=i)
             for i, keys in enumerate(groups)]
    areas.sort(key=lambda a: (-a['points'], a['id']))
    return areas, rec, labels


def review_rule(rule, allow_all=False):
    if (not isinstance(rule, dict) or set(rule) != {'region'} or not isinstance(rule['region'], str)
            or (not (allow_all and rule['region'] == 'all') and (len(rule['region']) != 24 or any(c not in '0123456789abcdef' for c in rule['region'])))):
        raise ValueError('Choose an uncertain area from Review first')
    return dict(region=rule['region'])


def decide_review(directory, decision, rule):
    """Resolve exactly one previewed area. Keep preserves all geometry and exports."""
    region = review_rule(rule, allow_all=decision == 'keep')['region']
    if decision not in ('keep', 'remove'):
        raise ValueError('Choose Keep as model or Remove as base')
    directory = Path(directory); policy = load(directory)
    session_path = directory/'session.json'; session = json.loads(session_path.read_text())
    areas, rec, labels = review_areas(directory)
    area = (dict(id='all', points=sum(a['points'] for a in areas), _keys=np.concatenate([a['_keys'] for a in areas]))
            if region == 'all' and areas else next((a for a in areas if a['id'] == region), None))
    if area is None:
        raise ValueError('This review area changed or was already resolved; review the current scan again')
    selected = labels >= 0 if region == 'all' else labels == area['_label']; removed = int(selected.sum()) if decision == 'remove' else 0
    if decision == 'remove' and selected.all():
        raise ValueError('This would remove the entire scan; keep the area and use a smaller manual selection')
    policy['review_keys'] = policy['review_keys'][~np.isin(policy['review_keys'], area['_keys'])]
    if decision == 'keep':
        policy['review_kept_keys'] = np.union1d(policy.get('review_kept_keys', np.empty(0, np.int64)), area['_keys'])
    if decision == 'remove':
        policy['review_removed_keys'] = np.union1d(policy.get('review_removed_keys', np.empty(0, np.int64)), area['_keys'])
        write_points(directory/'cloud.ply', rec[~selected])
        filter_mesh(directory, policy, None, session.get('remove_base', True))
    policy['review_' + decision + '_areas'] = int(policy.get('review_' + decision + '_areas', 0)) + (len(areas) if region == 'all' else 1)
    policy['review_' + decision + '_points'] = int(policy.get('review_' + decision + '_points', 0)) + area['points']
    policy['uncertain_base_points'] = 0 if region == 'all' else sum(a['points'] for a in areas if a['id'] != region)
    policy['base_points_removed'] = int(policy.get('base_points_removed', 0)) + removed
    policy['points_kept'] = len(rec) - removed
    np.savez_compressed(directory/CELLS, keys=policy.get('keys', np.empty(0, np.int64)),
                        base_keys=policy.get('base_keys', np.empty(0, np.int64)), review_keys=policy['review_keys'],
                        review_removed_keys=policy.get('review_removed_keys', np.empty(0, np.int64)),
                        review_kept_keys=policy.get('review_kept_keys', np.empty(0, np.int64)),
                        model_keys=policy.get('model_keys', np.empty(0, np.int64)))
    report = {key: value for key, value in policy.items() if not isinstance(value, np.ndarray)}
    (directory/POLICY).write_text(json.dumps(report, indent=2))
    path = directory/'session.json'; session = json.loads(path.read_text())
    session.update(points_kept=policy['points_kept'], preparation=report)
    path.write_text(json.dumps(session, indent=2))
    if decision == 'keep':
        return f"Kept {area['points']:,} points as model. {policy['uncertain_base_points']:,} points remain for review."
    return f"Removed {removed:,} reviewed base points. {policy['uncertain_base_points']:,} points remain for review. Undo is available."


def write_points(path, rec):
    payload = Path(path).read_bytes()
    header = payload[:payload.index(b'end_header\n') + len(b'end_header\n')]
    if b'element face ' in header:
        raise ValueError('Automatic preparation requires a saved point cloud')
    header = re.sub(rb'(?m)^element vertex \d+$', f'element vertex {len(rec)}'.encode(), header, count=1)
    Path(path).write_bytes(header + rec.tobytes())


def fragments(points, cell_mm):
    """26-neighbour cell components. Keep substantial and long thin detached pieces."""
    from .cloud import pack, STEPS_26
    if not len(points):
        raise ValueError('The scan has no points to prepare')
    cells, inverse, counts = np.unique(np.floor(points / cell_mm + 1e-5).astype(np.int64), axis=0,
                                       return_inverse=True, return_counts=True)
    import open3d as o3d
    cloud = o3d.geometry.PointCloud(o3d.utility.Vector3dVector(cells.astype(float)))
    labels = np.asarray(cloud.cluster_dbscan(eps=1.75, min_points=1, print_progress=False))
    sizes = np.bincount(labels, weights=counts)
    main = int(np.argmax(sizes))
    low = np.full((len(sizes), 3), np.inf); high = -low.copy()
    np.minimum.at(low, labels, cells); np.maximum.at(high, labels, cells)
    limit = min(500, max(16, int(sizes[main] * .005)))
    small = (sizes <= limit) & (np.linalg.norm((high - low + 1) * cell_mm, axis=1) <= 10)
    small[main] = False
    removed = small[labels]
    rejected, protected = pack(cells[removed]), pack(cells[~removed])
    halo = np.unique(np.concatenate([rejected, (rejected[:, None] + STEPS_26).ravel()]))
    halo = halo[~np.isin(halo, protected)]
    return ~removed[inverse], halo, dict(removed_fragments=int(small.sum()),
        review_fragments=int((~small).sum()) - 1, cell_mm=cell_mm)


def filter_mesh(directory, policy, support, remove_base):
    from . import pointcloud
    path = Path(directory) / 'mesh.ply'
    if not path.exists():
        mesh_exports.retire(directory)
        return
    rec, faces = view3d.read_ply(path, faces=True)
    if faces is None:
        mesh_exports.retire(directory)
        return
    points = xyz(rec)
    mask = keep(points, policy)
    mask &= base_keep(points, policy, remove_base)
    faces = faces[mask[faces].all(axis=1)]
    used, inverse = np.unique(faces, return_inverse=True)
    mesh_exports.retire(directory)
    if len(faces):
        colours = np.column_stack([rec[k] for k in ('red', 'green', 'blue')])[used]
        normals = np.column_stack([rec[k] for k in ('nx', 'ny', 'nz')])[used] if 'nx' in rec.dtype.names else None
        pointcloud.write_mesh_ply(path, points[used] * [.001, -.001, -.001], colours,
                                 inverse.reshape(-1, 3), normals=normals)
        (Path(directory) / 'mesh.json').write_text(json.dumps(dict(method='automatic-cleanup', triangles=len(faces))))


def apply(directory):
    directory = Path(directory); path = directory / 'cloud.ply'
    session_path = directory / 'session.json'; session = json.loads(session_path.read_text())
    previous = load(directory)
    if previous and previous.get('active'):
        raise ValueError('Automatic cleanup is already applied; undo it before running again')
    rec = view3d.read_ply(path); points = xyz(rec)
    if not len(points) or not np.isfinite(points).all():
        raise ValueError('The saved scan is empty or contains invalid points')
    support, platform = platform_plane(points, plane(directory), session)
    base_mask = np.ones(len(points), bool)
    base_keys = review_keys = np.empty(0, np.int64); base_report = {}
    if support is not None:
        proposed, base_keys, review_keys, base_report = surface_base(points, rec, support,
            float(session.get('point_distance_mm', .5)))
        if proposed.sum() >= min(50, len(points)):
            base_mask = proposed
        else:
            support = None
            base_keys = review_keys = np.empty(0, np.int64); base_report = {}
    component_mask, keys, report = fragments(points[base_mask], max(3.0, 3 * float(session.get('point_distance_mm', .5))))
    mask = base_mask.copy(); mask[base_mask] = component_mask
    shutil.copy2(path, directory / BEFORE)
    policy = dict(active=True, prior_remove_base=session.get('remove_base', True),
                  base_detected=support is not None, platform_detected=platform,
                  support_plane=[support[0].tolist(), support[1]] if support is not None else None, base_points_removed=int((~base_mask).sum()),
                  fragment_points_removed=int((~component_mask).sum()), before_points=len(rec),
                  points_kept=int(mask.sum()), **base_report, **report)
    from .cloud import pack, STEPS_26
    model_keys = np.unique(pack(np.floor(points[mask]/base_report['base_cell_mm'] + 1e-5).astype(np.int64))) if base_report else np.empty(0, np.int64)
    if len(model_keys):
        model_keys = np.unique(np.concatenate([model_keys, (model_keys[:, None]+STEPS_26).ravel()]))
    np.savez_compressed(directory / CELLS, keys=keys, base_keys=base_keys, review_keys=review_keys, model_keys=model_keys)
    (directory / POLICY).write_text(json.dumps(policy, indent=2))
    if not mask.all():
        write_points(path, rec[mask])
        filter_mesh(directory, dict(policy, keys=keys, base_keys=base_keys), support, support is not None)
    session.update(points_kept=int(mask.sum()), preparation=policy)
    if support is not None:
        session['remove_base'] = True
    session_path.write_text(json.dumps(session, indent=2))
    return summary(policy)


def summary(policy):
    base = 'Base removed' if policy['base_points_removed'] else 'No base points removed' if policy['base_detected'] else 'No confirmed base; left unchanged'
    return (f"{base} · {policy['removed_fragments']:,} floating fragments removed · {policy['review_fragments']:,} larger detached pieces kept for review"
            + (f" · {policy['uncertain_base_points']:,} uncertain base points retained" if policy.get('uncertain_base_points') else ''))


def refilter_legacy(directory):
    """Point-only sessions can restore preparation without raw frame archives."""
    from . import cleanup
    from .cloud import OBJECT_ABOVE_MM, FLIP
    directory = Path(directory)
    session_path = directory / 'session.json'; session = json.loads(session_path.read_text())
    rec = view3d.read_ply(directory / BEFORE); points = xyz(rec)
    policy = load(directory)
    mask = keep(points, policy) & base_keep(points, policy, session.get('remove_base', True)); support = plane(directory)
    if session.get('remove_base', True) and support is not None:
        mask &= (points @ support[0] + support[1] > OBJECT_ABOVE_MM) | protected_model_mask(points, policy)
    regions = directory / 'cleanup.json'
    if regions.exists():
        mask &= cleanup.keep(points, [cleanup.validate(r) for r in json.loads(regions.read_text())])
    crop = session.get('crop')
    if crop:
        q = points @ (np.asarray(crop['axes']) @ FLIP).T
        mask &= ((q >= crop['lo']) & (q <= crop['hi'])).all(axis=1)
    write_points(directory / 'cloud.ply', rec[mask])
    session['points_kept'] = int(mask.sum()); session_path.write_text(json.dumps(session, indent=2))
    mesh_exports.retire(directory)


def restore(directory):
    directory = Path(directory); policy = load(directory)
    if not policy or not policy.get('active'):
        raise ValueError('Automatic cleanup is already undone')
    for key in ('keys', 'base_keys', 'review_keys', 'review_removed_keys', 'review_kept_keys', 'model_keys'):
        policy.pop(key, None)
    policy['active'] = False
    (directory / POLICY).write_text(json.dumps(policy, indent=2))
    path = directory / 'session.json'; session = json.loads(path.read_text())
    session.update(remove_base=policy['prior_remove_base'], preparation=policy)
    path.write_text(json.dumps(session, indent=2))
    if (directory / 'cloud_state.npz').exists():
        from .edit_session import crop_saved
        crop_saved(directory, 'refilter')
    else:
        refilter_legacy(directory)
    return 'Automatic cleanup undone. Manual selections and crop retained; rebuild the mesh when ready.'


def prepare(source, output=None, expected=None):
    """Publish a new copy only after preparation and its undo snapshot both succeed."""
    from . import edit_session, alignment
    source = Path(source)
    if output is None:
        edit_session.edit(source, 'reprepare' if needs_upgrade(source) else 'prepare')
        note = edit_session.metadata(source); note.update(preparation_done=True, base_cleanup_version=2)
        edit_session.write_meta(source, note)
        return
    output = Path(output); stage = source.parent / ('.prepare-' + uuid.uuid4().hex)
    try:
        edit_session.clone(source, stage, expected)
        edit_session.edit(stage, 'prepare')
        if alignment.version(source) != expected:
            raise ValueError('The original changed while preparing; reopen it')
        note = edit_session.metadata(stage)
        note.update(preparation_done=True, auto_source_version=expected, base_cleanup_version=2)
        edit_session.write_meta(stage, note)
        if output.exists():
            raise ValueError('The working copy already exists')
        stage.rename(output)
    finally:
        if stage.exists():
            shutil.rmtree(stage)


def working_copy(source, excluded=()):
    from . import edit_session, alignment
    source = Path(source); version = alignment.version(source); candidates = []
    for path in source.parent.glob('*-scan'):
        if path.name in excluded or path.name.startswith('.') or path.is_symlink() or not (path / 'cloud.ply').is_file():
            continue
        try:
            note = edit_session.metadata(path)
        except (ValueError, OSError):
            continue
        if not note or note.get('source') != source.name:
            continue
        origin = note.get('source_version') or note.get('auto_source_version')
        if origin is None:
            # Older editing copies predate source fingerprints. Only reuse one if
            # its preserved initial state (or unchanged current geometry) proves the origin.
            revisions = note.get('revisions') or []
            initial = revisions[0] if revisions else None
            if initial and isinstance(initial, str) and len(initial) == 32 and all(c in '0123456789abcdef' for c in initial):
                baseline = path / edit_session.HISTORY / initial
                if (baseline / 'cloud.ply').is_file():
                    origin = alignment.version(baseline)
            elif not revisions:
                origin = alignment.version(path)
        if origin == version:
            candidates.append(path)
    return max(candidates, key=lambda p: (p / edit_session.MARKER).stat().st_mtime_ns) if candidates else None
