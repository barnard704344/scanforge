"""Global rigid registration of saved visible surfaces; preview only, never writes sources.

Open3D's MIT-licensed FPFH/RANSAC pipeline and OpenGR's Apache-2.0 Super4PCS
supply coarse poses. Robust point-to-plane ICP supplies the final proposal.
"""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

import numpy as np
from . import alignment, alignment_refine


def settings(engine='auto', overlap=.4):
    if engine not in ('auto', 'open3d', 'opengr'):
        raise ValueError('Choose Automatic, Open3D or OpenGR matching')
    if isinstance(overlap, bool) or not np.isfinite(float(overlap)) or not .2 <= float(overlap) <= .95:
        raise ValueError('Expected overlap must be between 20% and 95%')
    return engine, float(overlap)


def opengr_binary():
    configured = os.environ.get('TRIBUUTSCAN_SUPER4PCS')
    local = Path(__file__).resolve().parents[1]/'build/opengr/compile/apps/Super4PCS/Super4PCS'
    return shutil.which(configured) if configured else (str(local) if os.access(local, os.X_OK) else shutil.which('Super4PCS'))


def matrix_file(path):
    # OpenGR's PolyWorks file contains two header lines followed by four rows.
    lines = Path(path).read_text().splitlines()
    if len(lines) != 6 or not lines[0].startswith('VERSION') or lines[1].strip() != 'MATRIX\t=':
        raise ValueError('OpenGR returned an invalid matrix file')
    matrix = np.array([[float(v) for v in row.split()] for row in lines[2:]])
    if matrix.shape != (4,4) or not np.isfinite(matrix).all():
        raise ValueError('OpenGR returned an invalid matrix')
    # Its writer rounds to six decimals. Repair only that rounding, never scaling/reflection.
    r = matrix[:3,:3]
    if not np.allclose(r.T@r,np.eye(3),atol=5e-6) or np.linalg.det(r) < .99999:
        raise ValueError('OpenGR returned a non-rigid matrix')
    u,_,vt=np.linalg.svd(r);matrix[:3,:3]=u@vt
    return alignment.rigid(matrix)


def super4pcs(reference, moving, voxel, overlap, seconds=10):
    import open3d as o3d
    binary=opengr_binary()
    if not binary:
        raise ValueError('OpenGR is unavailable. Run tools/build-opengr.sh or choose Open3D')
    with tempfile.TemporaryDirectory(prefix='tribuutscan-opengr-') as directory:
        root=Path(directory)
        for name,cloud in (('reference',reference),('moving',moving)):
            points=np.asarray(cloud.points)
            # OpenGR's typed PLY reader requires float properties, whereas Open3D writes double.
            header=f'ply\nformat ascii 1.0\nelement vertex {len(points)}\nproperty float x\nproperty float y\nproperty float z\nend_header'
            np.savetxt(root/(name+'.ply'),points,fmt='%.9g',header=header,comments='')
        try:
            subprocess.run([binary,'-i',str(root/'reference.ply'),str(root/'moving.ply'),
                '-o',str(overlap),'-d',str(voxel*1.5),'-n','200','-t',str(seconds),'-m',str(root/'matrix.txt')],
                check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=seconds+8,
                env={**os.environ,'OMP_NUM_THREADS':'2'})
        except subprocess.TimeoutExpired as error:
            raise ValueError('OpenGR search timed out; try Open3D or manual alignment') from error
        except subprocess.CalledProcessError as error:
            raise ValueError('OpenGR could not match these surfaces; try manual alignment') from error
        if not (root/'matrix.txt').is_file():raise ValueError('OpenGR returned no transformation')
        # Super4PCS explicitly returns input2 -> input1, already viewer metres here.
        return matrix_file(root/'matrix.txt')


def register(reference, moving, engine='auto', overlap=.4, log=print, *, reference_normals=None, moving_normals=None):
    import open3d as o3d
    engine,overlap=settings(engine,overlap)
    arrays=[]
    for value in (reference,moving):
        p=np.asarray(value,float)
        if p.ndim!=2 or p.shape[1]!=3 or len(p)<100 or not np.isfinite(p).all() or np.max(np.abs(p))>10:
            raise ValueError('Each scan needs at least 100 finite XYZ points in metres')
        arrays.append(p)
    from . import alignment_profile
    proposal=alignment_profile.register(*arrays,reference_normals,moving_normals,log=log)
    if proposal is not None:
        # Also provide actual full-surface diagnostics for clients opened before this update.
        full=[o3d.geometry.PointCloud(o3d.utility.Vector3dVector(p)).voxel_down_sample(.0008) for p in arrays]
        placed=o3d.geometry.PointCloud(full[1]);placed.transform(np.asarray(proposal['transform']))
        distances=[np.asarray(placed.compute_point_cloud_distance(full[0])),np.asarray(full[0].compute_point_cloud_distance(placed))]
        cutoff=max(.0015,proposal['profile_error_mm']/1000*2)
        inside=np.concatenate([d[d<cutoff] for d in distances])
        proposal.update(after_overlap=float(np.mean(distances[0]<cutoff)),reference_overlap=float(np.mean(distances[1]<cutoff)),
            symmetric_rmse_mm=float(np.sqrt(np.mean(inside**2))*1000) if len(inside) else 0, max_distance_mm=cutoff*1000)
        return proposal
    arrays=[p if len(p)<=30000 else p[np.random.default_rng(0).choice(len(p),30000,replace=False)] for p in arrays]
    reference,moving=arrays
    extent=min(np.linalg.norm(np.percentile(p,98,axis=0)-np.percentile(p,2,axis=0)) for p in arrays)
    if extent<.003:raise ValueError('Scans are too small for automatic alignment')
    voxel=float(np.clip(extent/45,.0005,.01))
    reg=o3d.pipelines.registration
    clouds=[];features=[]
    log('Preparing visible surfaces for global matching…')
    for p in arrays:
        cloud=o3d.geometry.PointCloud(o3d.utility.Vector3dVector(p)).voxel_down_sample(voxel)
        while len(cloud.points)>6000:
            voxel*=1.2
            cloud=o3d.geometry.PointCloud(o3d.utility.Vector3dVector(p)).voxel_down_sample(voxel)
        clouds.append(cloud)
    # Use the same feature radius and sampling scale for both clouds.
    clouds=[c.voxel_down_sample(voxel) for c in clouds]
    if min(len(c.points) for c in clouds)<100:raise ValueError('Too little surface detail; use manual alignment')
    for c in clouds:
        c.estimate_normals(o3d.geometry.KDTreeSearchParamHybrid(radius=voxel*2,max_nn=30))
        features.append(reg.compute_fpfh_feature(c,o3d.geometry.KDTreeSearchParamHybrid(radius=voxel*5,max_nn=100)))
    candidates=[('Existing saved coordinates + ICP',np.eye(4))];warnings=[]
    if engine in ('auto','open3d'):
        log('Searching globally with Open3D features…')
        for seed in (17,43):
            o3d.utility.random.seed(seed)
            result=reg.registration_ransac_based_on_feature_matching(clouds[1],clouds[0],features[1],features[0],True,
                voxel*1.5,reg.TransformationEstimationPointToPoint(False),3,
                [reg.CorrespondenceCheckerBasedOnEdgeLength(.9),reg.CorrespondenceCheckerBasedOnDistance(voxel*1.5)],
                reg.RANSACConvergenceCriteria(40000,.999))
            candidates.append(('Open3D FPFH + RANSAC',alignment.rigid(result.transformation)))
    if engine in ('auto','opengr'):
        if opengr_binary():
            log('Searching globally with OpenGR Super4PCS…')
            try:candidates.append(('OpenGR Super4PCS',super4pcs(clouds[0],clouds[1],voxel,overlap)))
            except ValueError as error:
                if engine=='opengr':raise
                warnings.append(str(error))
        elif engine=='opengr':raise ValueError('OpenGR is unavailable. Run tools/build-opengr.sh or choose Open3D')
        else:warnings.append('OpenGR unavailable; used Open3D')
    full=[o3d.geometry.PointCloud(o3d.utility.Vector3dVector(p)) for p in arrays]
    distance=float(np.clip(voxel*2, .001,.05))
    def score(matrix):
        placed=moving@matrix[:3,:3].T+matrix[:3,3]
        a=np.asarray(o3d.geometry.PointCloud(o3d.utility.Vector3dVector(placed)).compute_point_cloud_distance(full[0]))
        inverse=(reference-matrix[:3,3])@matrix[:3,:3]
        b=np.asarray(o3d.geometry.PointCloud(o3d.utility.Vector3dVector(inverse)).compute_point_cloud_distance(full[1]))
        shares=[float(np.mean(d<distance)) for d in (a,b)]
        inliers=np.concatenate([d[d<distance] for d in (a,b)])
        rms=float(np.sqrt(np.mean(inliers**2))) if len(inliers) else distance
        return min(shares),rms,shares
    ranked=sorted(((score(m),name,m) for name,m in candidates),key=lambda c:(-(c[0][0]),c[0][1]))
    good=[];failures=[]
    log('Refining candidate poses and checking shared surface…')
    # Refine distinct coarse poses. Failed or ambiguous proposals never replace the preview.
    for quality,name,matrix in ranked:
        if quality[0]<max(.2,overlap*.65):continue
        if any(np.max(np.abs(matrix-m))<1e-4 for _,_,m,_ in good):continue
        try:
            result=alignment_refine.refine(reference,moving,matrix,distance*1000)
            m=alignment.rigid(result['transform']);good.append((score(m),name,m,result))
        except ValueError as error:failures.append(str(error))
        if len(good)>=3:break
    if not good:
        raise ValueError((failures[0] if failures else 'No reliable shared surface found')+'. Use Manual to place the scans or pick corresponding points')
    good.sort(key=lambda c:(-c[0][0],c[0][1]));quality,name,matrix,result=good[0]
    for other,_,alternative,_ in good[1:]:
        angle=np.degrees(np.arccos(np.clip((np.trace(matrix[:3,:3]@alternative[:3,:3].T)-1)/2,-1,1)))
        centres=[moving.mean(0)@m[:3,:3].T+m[:3,3] for m in (matrix,alternative)]
        if abs(other[0]-quality[0])<.03 and abs(other[1]-quality[1])<voxel*.15 and (angle>15 or np.linalg.norm(centres[0]-centres[1])>voxel*3):
            raise ValueError('Several placements match similarly. Use Manual and pick distinctive corresponding features')
    result.update(method=name,reference_overlap=quality[2][1],after_overlap=quality[2][0],
                  symmetric_rmse_mm=quality[1]*1000,voxel_mm=voxel*1000,warnings=warnings)
    return result


def run(spec):
    from . import view3d
    a,b=Path(spec['reference']),Path(spec['moving'])
    if [alignment.version(a),alignment.version(b)]!=spec['versions']:raise ValueError('A source scan changed; reload both scans')
    alignment.readable_pair(a,b)
    points=[];normals=[]
    for path in (a,b):
        rec=view3d.read_ply(path/'cloud.ply');points.append(np.column_stack([rec[k] for k in ('x','y','z')]))
        normals.append(np.column_stack([rec[k] for k in ('nx','ny','nz')]) if all(k in rec.dtype.names for k in ('nx','ny','nz')) else None)
    result=register(*points,spec.get('engine','auto'),spec.get('overlap',.4),log=lambda message:print(message,flush=True),
        reference_normals=normals[0],moving_normals=normals[1])
    if [alignment.version(a),alignment.version(b)]!=spec['versions']:raise ValueError('A source scan changed during matching; reload both scans')
    result.update(reference=a.name,moving=b.name,versions=spec['versions'])
    return result


def main():
    try:
        result=run(json.load(sys.stdin))
        print(alignment_refine.RESULT_PREFIX+json.dumps(result),flush=True)
        print('Automatic alignment ready for inspection; source scans unchanged.',flush=True)
    except Exception as error:
        print(str(error),flush=True);raise SystemExit(1)

if __name__=='__main__':main()
