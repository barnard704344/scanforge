"""Reusable geometric selections and conservative, local surface smoothing."""
import json
from pathlib import Path
import re
import uuid

import numpy as np
from . import cleanup, mesh_exports, view3d


def regions(directory):
    path = Path(directory) / 'regions.json'
    if path.is_symlink():
        raise ValueError('Saved regions cannot be linked files')
    values = json.loads(path.read_text()) if path.exists() else []
    if not isinstance(values, list) or len(values) > 16:
        raise ValueError('Invalid saved regions')
    for item in values:
        if (not isinstance(item, dict) or not isinstance(item.get('id'), str)
                or not re.fullmatch('[0-9a-f]{16}', item['id'])
                or not isinstance(item.get('name'), str) or not 1 <= len(item['name']) <= 60):
            raise ValueError('Invalid saved region')
        cleanup.validate(item['region'])
    return values


def settings(operation, rule):
    if not isinstance(rule, dict):
        raise ValueError('Choose a region first')
    if operation == 'remove-region':
        if not isinstance(rule.get('id'), str) or not re.fullmatch('[0-9a-f]{16}', rule['id']):
            raise ValueError('Choose a saved region')
        return dict(id=rule['id'])
    region = cleanup.validate(rule.get('region'))
    if operation == 'save-region':
        name = rule.get('name')
        if not isinstance(name, str) or not 1 <= len(name.strip()) <= 60 or any(ord(c) < 32 for c in name):
            raise ValueError('Choose a region name with 1 to 60 characters')
        return dict(name=name.strip(), region=region)
    if operation != 'smooth-region':
        raise ValueError('Unknown region operation')
    digest = rule.get('mesh_version')
    iterations, strength, maximum = rule.get('iterations', 5), rule.get('strength', .3), rule.get('max_mm', 1)
    if not isinstance(digest, str) or not re.fullmatch('[0-9]{1,24}', digest):
        raise ValueError('Reload the mesh before smoothing')
    if (type(iterations) is not int or not 1 <= iterations <= 20
            or type(strength) not in (int, float) or not np.isfinite(strength) or not .05 <= strength <= .5
            or type(maximum) not in (int, float) or not np.isfinite(maximum) or not .01 <= maximum <= 5):
        raise ValueError('Smoothing needs 1–20 passes, strength 0.05–0.5 and a 0.01–5 mm movement limit')
    return dict(region=region, mesh_version=digest, iterations=iterations, strength=float(strength), max_mm=float(maximum))


def write_surface(path, rec, triangles):
    """Retain all existing scalar vertex attributes; topology stays intact."""
    types = {'<f4':'float', '<f8':'double', '|u1':'uchar', '|i1':'char', '<u2':'ushort', '<i2':'short', '<u4':'uint', '<i4':'int'}
    faces = np.zeros(len(triangles), dtype=[('n', 'u1'), ('i', '<i4', (3,))])
    faces['n'], faces['i'] = 3, triangles
    header = ('ply\nformat binary_little_endian 1.0\n' + f'element vertex {len(rec)}\n' +
              ''.join(f'property {types[rec.dtype.fields[name][0].str]} {name}\n' for name in rec.dtype.names) +
              f'element face {len(faces)}\nproperty list uchar int vertex_indices\nend_header\n')
    Path(path).write_bytes(header.encode() + rec.tobytes() + faces.tobytes())


def smooth(xyz, triangles, mask, iterations=5, strength=.3, max_mm=1):
    """Paired Laplacian passes with fixed boundaries/creases and a displacement cap."""
    xyz = np.asarray(xyz, float)
    t = np.asarray(triangles)
    if (xyz.ndim != 2 or xyz.shape[1] != 3 or not np.isfinite(xyz).all()
            or t.ndim != 2 or t.shape[1] != 3 or not len(t) or (t < 0).any() or (t >= len(xyz)).any()):
        raise ValueError('The surface contains invalid vertices or faces')
    if len(t) > 3000000:
        raise ValueError('Reduce this surface below 3 million triangles before local smoothing')
    normals = np.cross(xyz[t[:, 1]]-xyz[t[:, 0]], xyz[t[:, 2]]-xyz[t[:, 0]])
    length = np.linalg.norm(normals, axis=1)
    normals /= np.maximum(length[:, None], 1e-20)
    edges = np.sort(np.concatenate([t[:, [0,1]], t[:, [1,2]], t[:, [2,0]]]), axis=1)
    faces = np.tile(np.arange(len(t)), 3)
    order = np.lexsort((edges[:, 1], edges[:, 0]))
    ordered = edges[order]
    starts = np.r_[0, np.flatnonzero(np.any(np.diff(ordered, axis=0), axis=1))+1]
    counts = np.diff(np.r_[starts, len(edges)])
    unique = ordered[starts]
    locked = np.zeros(len(xyz), bool)
    locked[unique[counts != 2].ravel()] = True
    paired = starts[counts == 2]
    angle = np.einsum('ij,ij->i', normals[faces[order[paired]]], normals[faces[order[paired+1]]])
    locked[ordered[paired[angle < np.cos(np.deg2rad(35))]].ravel()] = True
    locked[t[length < 1e-16].ravel()] = True
    a, b = unique.T
    degree = np.bincount(a, minlength=len(xyz)) + np.bincount(b, minlength=len(xyz))
    selected_degree = (np.bincount(a, weights=mask[b], minlength=len(xyz))
                       + np.bincount(b, weights=mask[a], minlength=len(xyz)))
    # Anchor the rim of the selection, not just the physical mesh boundary.
    movable = mask & ~locked & (degree > 0) & (selected_degree == degree)
    if not movable.any():
        raise ValueError('No smoothable interior vertices: enlarge the selection or avoid boundaries and sharp edges')
    out = xyz.copy()
    for _ in range(iterations):
        for factor in (strength, -strength*1.03):
            mean = np.column_stack([np.bincount(a, weights=out[b,j], minlength=len(xyz))
                                    + np.bincount(b, weights=out[a,j], minlength=len(xyz)) for j in range(3)])
            mean /= np.maximum(degree[:, None], 1)
            out[movable] += factor * (mean[movable]-out[movable])
            delta = out - xyz
            distance = np.linalg.norm(delta, axis=1)
            out = xyz + delta * np.minimum(1, max_mm/1000/np.maximum(distance[:, None], 1e-20))
    return out, movable


def apply(directory, operation, rule):
    directory = Path(directory)
    rule = settings(operation, rule)
    session_path = directory / 'session.json'
    session = json.loads(session_path.read_text())
    if operation in ('save-region', 'remove-region'):
        saved = regions(directory)
        if operation == 'save-region':
            existing = next((v for v in saved if v['name'] == rule['name']), None)
            if existing:
                existing['region'] = rule['region']
            else:
                if len(saved) >= 16:
                    raise ValueError('This scan already has 16 named regions; remove one first')
                saved.append(dict(id=uuid.uuid4().hex[:16], name=rule['name'], region=rule['region']))
            message = 'Saved region: ' + rule['name']
        else:
            kept = [v for v in saved if v['id'] != rule['id']]
            if len(kept) == len(saved):
                raise ValueError('The saved region changed; reload it')
            saved = kept
            message = 'Removed saved region; geometry unchanged'
        (directory / 'regions.json').write_text(json.dumps(saved))
        session['saved_regions'] = [dict(id=v['id'], name=v['name']) for v in saved]
    else:
        path = directory / 'mesh.ply'
        if not path.exists() or view3d.mesh_version(path) != rule['mesh_version']:
            raise ValueError('The mesh changed; select the region again before smoothing')
        rec, triangles = view3d.read_ply(path, faces=True)
        if triangles is None:
            raise ValueError('Generate a surface mesh before smoothing')
        xyz = np.column_stack([rec[k] for k in ('x','y','z')])
        mask = cleanup.selected(xyz, rule['region'])
        if not mask.any():
            raise ValueError('No surface vertices are inside the selected region')
        result, movable = smooth(xyz, triangles, mask, rule['iterations'], rule['strength'], rule['max_mm'])
        displacement = np.linalg.norm(result-xyz, axis=1)
        if displacement.max() < 1e-10:
            raise ValueError('The selected surface is already smooth at this setting; nothing changed')
        rec = rec.copy()
        for i, name in enumerate(('x','y','z')):
            rec[name] = result[:, i]
        if all(k in rec.dtype.names for k in ('nx','ny','nz')):
            normals = np.zeros_like(result)
            face = np.cross(result[triangles[:,1]]-result[triangles[:,0]], result[triangles[:,2]]-result[triangles[:,0]])
            for i in range(3):
                np.add.at(normals, triangles[:,i], face)
            normals /= np.maximum(np.linalg.norm(normals, axis=1)[:,None], 1e-20)
            for i, name in enumerate(('nx','ny','nz')):
                rec[name] = normals[:,i]
        report = dict(method='local-smoothing', vertices=int(movable.sum()), max_displacement_mm=float(displacement.max()*1000),
                      iterations=rule['iterations'], strength=rule['strength'], movement_limit_mm=rule['max_mm'])
        mesh_exports.retire(directory)
        write_surface(path, rec, triangles)
        (directory / 'mesh.json').write_text(json.dumps(report, indent=2))
        session['surface_edit'] = report
        message = f"Smoothed {movable.sum():,} surface vertices; maximum movement {displacement.max()*1000:.3f} mm. Source points unchanged."
    session_path.write_text(json.dumps(session, indent=2))
    return message
