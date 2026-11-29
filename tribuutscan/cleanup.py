"""Persistent world-space cleanup regions, shared by point-cloud and mesh output."""
import numpy as np


def validate_lasso(rule):
    if not isinstance(rule, dict):
        raise ValueError('Invalid cleanup region')
    matrix = np.asarray(rule.get('matrix'), float)
    polygon = np.asarray(rule.get('polygon'), float)
    if (matrix.shape != (4, 4) or not np.isfinite(matrix).all() or np.max(np.abs(matrix)) > 1e8
            or abs(np.linalg.det(matrix)) < 1e-14 or polygon.ndim != 2 or polygon.shape[1] != 2
            or not 3 <= len(polygon) <= 48 or not np.isfinite(polygon).all() or np.max(np.abs(polygon)) > 1.01):
        raise ValueError('Choose a finite lasso with 3 to 48 screen points')
    area = abs(np.sum(polygon[:, 0] * np.roll(polygon[:, 1], 1) - polygon[:, 1] * np.roll(polygon[:, 0], 1))) / 2
    if area < 1e-6:
        raise ValueError('Selection is too small')
    return dict(matrix=matrix.tolist(), polygon=polygon.tolist())



def validate(rule):
    """World-space regions use viewer metres (X right, Y up, Z towards viewer)."""
    if not isinstance(rule, dict):
        raise ValueError('Invalid cleanup region')
    kind = rule.get('kind', 'lasso')
    if kind == 'lasso':
        return validate_lasso(rule)
    def vector(key):
        v = np.asarray(rule.get(key), float)
        if v.shape != (3,) or not np.isfinite(v).all() or np.max(np.abs(v)) > 10:
            raise ValueError('Region coordinates must be finite and within 10 metres')
        return v
    def number(key, low, high):
        v = rule.get(key)
        if type(v) not in (int, float) or not np.isfinite(v) or not low <= v <= high:
            raise ValueError('Invalid region ' + key)
        return float(v)
    if kind == 'brush':
        stamps = np.asarray(rule.get('stamps'), float)
        if (stamps.ndim != 2 or stamps.shape[1] != 4 or not 1 <= len(stamps) <= 96
                or not np.isfinite(stamps).all() or np.max(np.abs(stamps[:, :3])) > 10
                or (np.abs(stamps[:, 3]) < .0001).any() or (np.abs(stamps[:, 3]) > 1).any()):
            raise ValueError('Brush needs 1 to 96 bounded spherical strokes')
        return dict(kind=kind, stamps=stamps.tolist())
    if kind not in ('box', 'cylinder', 'plane'):
        raise ValueError('Unknown region type')
    if type(rule.get('invert', False)) is not bool:
        raise ValueError('Invalid region side')
    result = dict(kind=kind, invert=rule.get('invert', False))
    if kind == 'plane':
        normal = vector('normal')
        if np.linalg.norm(normal) < 1e-8:
            raise ValueError('Choose a plane normal')
        result.update(normal=(normal / np.linalg.norm(normal)).tolist(), offset=number('offset', -10, 10))
    else:
        result['center'] = vector('center').tolist()
        if kind == 'box':
            half = vector('half')
            if (half < .0001).any() or (half > 5).any():
                raise ValueError('Box dimensions must be positive and at most 10 metres')
            result['half'] = half.tolist()
        else:
            axis = vector('axis')
            if np.linalg.norm(axis) < 1e-8:
                raise ValueError('Choose a cylinder axis')
            result.update(axis=(axis / np.linalg.norm(axis)).tolist(), radius=number('radius', .0001, 5),
                          half_length=number('half_length', .0001, 5))
    return result


def selected(xyz, rule):
    """Region mask on viewer-space metres. Brush erase stamps are ordered."""
    xyz = np.asarray(xyz)
    kind = rule.get('kind', 'lasso')
    if kind == 'brush':
        inside = np.zeros(len(xyz), bool)
        for x, y, z, radius in rule['stamps']:
            hit = np.einsum('ij,ij->i', xyz - [x,y,z], xyz - [x,y,z]) <= radius**2
            if radius > 0:
                inside |= hit
            else:
                inside &= ~hit
        return inside
    if kind == 'box':
        inside = (np.abs(xyz - rule['center']) <= rule['half']).all(axis=1)
    elif kind == 'cylinder':
        delta = xyz - rule['center']
        along = delta @ rule['axis']
        radial = delta - along[:, None] * np.asarray(rule['axis'])
        inside = (np.abs(along) <= rule['half_length']) & (np.einsum('ij,ij->i', radial, radial) <= rule['radius']**2)
    elif kind == 'plane':
        inside = xyz @ rule['normal'] <= rule['offset']
    else:
        m, polygon = np.asarray(rule['matrix']), np.asarray(rule['polygon'])
        clip = xyz @ m[:, :3].T + m[:, 3]
        w = clip[:, 3]
        ndc = clip[:, :3] / np.where(abs(w[:, None]) > 1e-12, w[:, None], 1)
        x, y = ndc[:, 0], ndc[:, 1]
        inside = np.zeros(len(xyz), bool)
        for a, b in zip(polygon, np.roll(polygon, 1, axis=0)):
            crosses = (a[1] > y) != (b[1] > y)
            if a[1] != b[1]:
                inside ^= crosses & (x < (b[0]-a[0]) * (y-a[1]) / (b[1]-a[1]) + a[0])
        return inside & (w > 0) & (ndc[:, 2] >= -1) & (ndc[:, 2] <= 1)
    return ~inside if rule.get('invert') else inside


def keep(xyz_mm, rules):
    """Keep camera-world mm outside deleted regions; selectors use viewer metres."""
    keep = np.ones(len(xyz_mm), bool)
    xyz = np.asarray(xyz_mm) * np.array([.001, -.001, -.001])
    for rule in rules:
        keep &= ~selected(xyz, rule)
    return keep
