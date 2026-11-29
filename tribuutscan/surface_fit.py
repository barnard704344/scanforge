"""Independent scattered-point plane/B-spline fitting, with optional smooth CAD offsets."""
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time

import numpy as np
from . import cleanup,pointcloud,thickness,view3d

NAMES=('fitted.ply','fitted.step','fitted-body.ply','fitted-body.step','fitted-body.stl','fitted-error.ply','fitted.json')


def settings(rule):
    if not isinstance(rule,dict):raise ValueError('Select a scan region to fit')
    region=cleanup.validate(rule.get('region'))
    kind=rule.get('kind','bspline');controls=rule.get('controls',6);smoothness=rule.get('smoothness',.01)
    tolerance=rule.get('tolerance_mm',.1);mm=rule.get('mm',0);direction=rule.get('direction','backward')
    version=rule.get('cloud_version')
    if kind not in ('plane','bspline') or type(controls) is not int or not 4<=controls<=10:
        raise ValueError('Choose a plane or a cubic B-spline with 4 to 10 controls per side')
    for value,lo,hi in ((smoothness,0,1),(tolerance,.001,5),(mm,0,20)):
        if type(value) not in (int,float) or not np.isfinite(value) or not lo<=value<=hi:
            raise ValueError('Invalid fit smoothing, error range or thickness')
    if mm and mm<.1:raise ValueError('Fitted-body thickness must be at least 0.1 mm')
    if direction not in ('forward','backward'):raise ValueError('Choose inward or outward thickening')
    if not isinstance(version,str) or not re.fullmatch('[0-9]{1,24}',version):raise ValueError('Reload the point cloud before fitting')
    return dict(region=region,kind=kind,controls=controls,smoothness=float(smoothness),tolerance_mm=float(tolerance),
                mm=float(mm),direction=direction,cloud_version=version)


def knot_vector(n,degree=3):
    return np.r_[np.zeros(degree+1),np.arange(1,n-degree)/(n-degree),np.ones(degree+1)]


def basis(values,n,degree=3):
    """Clamped uniform Cox-de Boor basis; endpoints explicitly retain partition of unity."""
    values=np.clip(np.asarray(values,float),0,1);knots=knot_vector(n,degree)
    out=((values[:,None]>=knots[:-1])&(values[:,None]<knots[1:])).astype(float)
    for p in range(1,degree+1):
        nxt=np.zeros((len(values),len(knots)-p-1))
        for i in range(nxt.shape[1]):
            a,b=knots[i+p]-knots[i],knots[i+p+1]-knots[i+1]
            if a:nxt[:,i]+=(values-knots[i])/a*out[:,i]
            if b:nxt[:,i]+=(knots[i+p+1]-values)/b*out[:,i+1]
        out=nxt
    out[values==1]=0;out[values==1,-1]=1
    return out


def convex_outline(uv):
    """Monotone-chain convex selection envelope; no claims of recovering concave rims/holes."""
    values=np.unique(np.asarray(uv),axis=0)
    values=values[np.lexsort((values[:,1],values[:,0]))]
    def half(seq):
        result=[]
        for p in seq:
            while len(result)>=2:
                a,b=result[-2],result[-1]
                if (b[0]-a[0])*(p[1]-a[1])-(b[1]-a[1])*(p[0]-a[0])>1e-10:break
                result.pop()
            result.append(p)
        return result
    hull=np.asarray(half(values)[:-1]+half(values[::-1])[:-1])
    if len(hull)<3:raise ValueError('Select a two-dimensional surface patch')
    # Bound CAD trimming complexity. Chords stay inside the measured convex envelope.
    if len(hull)>96:hull=hull[np.linspace(0,len(hull)-1,96,dtype=int)]
    return hull


def _design(uv,n):
    return (basis(uv[:,0],n)[:,:,None]*basis(uv[:,1],n)[:,None,:]).reshape(len(uv),n*n)


def _statistics(errors,tolerance):
    absolute=np.abs(errors)
    return dict(samples=len(errors),rms_mm=float(np.sqrt(np.mean(errors**2))),p95_mm=float(np.quantile(absolute,.95)),
                max_mm=float(absolute.max()),within_percent=float(np.mean(absolute<=tolerance)*100))


def fit_points(xyz,rule,normals=None):
    """Metres in, millimetre CAD control net out. One height-field patch over a PCA plane."""
    xyz=np.asarray(xyz,float)
    if xyz.ndim!=2 or xyz.shape[1]!=3 or not np.isfinite(xyz).all() or len(xyz)<40:
        raise ValueError('Select at least 40 finite scan points across a surface')
    # Bound fitting/validation work; samples are reproducible and independent of browser rendering.
    source_count=len(xyz)
    indices=np.random.default_rng(734).permutation(len(xyz))[:50000]
    xyz=xyz[indices]*1000
    holdout=np.arange(len(xyz))%5==0
    center=xyz[~holdout].mean(axis=0)
    _,singular,axes=np.linalg.svd(xyz[~holdout]-center,full_matrices=False)
    if singular[1]/max(singular[0],1e-12)<.02:raise ValueError('Selection is too narrow; paint a wider surface patch')
    u,v,normal=axes
    if u[np.argmax(np.abs(u))]<0:u=-u
    normal=np.cross(u,v)
    if normals is not None:
        normals=np.asarray(normals,float)[indices]
        valid=np.linalg.norm(normals,axis=1)>.5
        if valid.any() and np.mean(normals[valid]@normal)<0:normal=-normal
        if valid.sum()>20 and np.mean(normals[valid]@normal<.05)>.15:
            raise ValueError('Selection wraps around or contains opposing surfaces; fit a smaller patch')
    elif normal[np.argmax(np.abs(normal))]<0:normal=-normal
    v=np.cross(normal,u)
    local=(xyz-center)@np.stack([u,v,normal]).T
    low,high=local[:,:2].min(axis=0),local[:,:2].max(axis=0);extent=high-low
    if (extent<1).any():raise ValueError('Fit region must span at least 1 mm in both directions')
    uv=(local[:,:2]-low)/extent
    n=rule['controls'] if rule['kind']=='bspline' else 4
    if len(xyz)<max(40,n*n*2+10):raise ValueError('Not enough points for this control net; select more points or fewer controls')
    train=np.flatnonzero(~holdout)[:20000];validation=np.flatnonzero(holdout)
    if rule['kind']=='plane':
        # PCA is the orthogonal least-squares plane; plane fitting has no freeform height net.
        height=np.zeros((4,4));predicted=np.zeros(len(xyz))
    else:
        design=_design(uv[train],n);z=local[train,2]
        penalty=[]
        for i in range(n):
            for j in range(n-2):
                for transpose in (False,True):
                    row=np.zeros((n,n))
                    if transpose:row[j:j+3,i]=[1,-2,1]
                    else:row[i,j:j+3]=[1,-2,1]
                    penalty.append(row.ravel())
        d=np.asarray(penalty);regularizer=rule['smoothness']*len(train)/(n*n)*(d.T@d)
        weights=np.ones(len(train));coefficients=None
        for _ in range(4):
            matrix=design.T@(design*weights[:,None])+regularizer+np.eye(n*n)*1e-9
            coefficients=np.linalg.solve(matrix,design.T@(z*weights))
            residual=design@coefficients-z;median=np.median(residual)
            scale=max(.005,2*1.4826*np.median(np.abs(residual-median)))
            weights=np.minimum(1,scale/np.maximum(np.abs(residual-median),1e-12))
        height=coefficients.reshape(n,n)
        predicted=np.concatenate([_design(part,n)@coefficients for part in np.array_split(uv,max(1,int(np.ceil(len(uv)/5000))))])
        if not np.isfinite(height).all() or np.max(np.abs(height))>max(10,extent.max()*3):
            raise ValueError('Fit is unstable outside its samples; use a smaller patch or stronger smoothing')
    knots=knot_vector(n);greville=np.array([knots[i+1:i+4].mean() for i in range(n)])
    poles=np.empty((n,n,3))
    for i in range(n):
        for j in range(n):poles[i,j]=center+u*(low[0]+greville[i]*extent[0])+v*(low[1]+greville[j]*extent[1])+normal*height[i,j]
    unique,mults=np.unique(knots,return_counts=True)
    model=dict(kind=rule['kind'],degree=3,poles_mm=poles.tolist(),knots=unique.tolist(),multiplicities=mults.tolist(),
               outline_uv=convex_outline(uv).tolist(),normal=normal.tolist(),origin_mm=center.tolist(),
               axes=np.stack([u,v,normal]).tolist(),low_mm=low.tolist(),extent_mm=extent.tolist())
    errors=local[:,2]-predicted
    report=dict(kind=rule['kind'],controls=n,selected_points=len(indices),source_selected_points=source_count,
                training=_statistics(errors[train],rule['tolerance_mm']),validation=_statistics(errors[validation],rule['tolerance_mm']),
                metric='signed height residual along patch normal',tolerance_mm=rule['tolerance_mm'],
                outline='convex selection envelope',thickness_mm=rule['mm'],direction=rule['direction'])
    rgb=np.empty((len(xyz),3),np.uint8)
    ramp=np.clip(errors/rule['tolerance_mm'],-1,1)
    for i,a in enumerate(ramp):rgb[i]=np.array([83,185,255])*(-a)+np.array([115,219,176])*(1+a) if a<0 else np.array([255,95,110])*a+np.array([115,219,176])*(1-a)
    return model,report,xyz/1000,rgb


def generate(directory,rule,output):
    rule=settings(rule);directory,output=Path(directory),Path(output);source=directory/'cloud.ply'
    backend=thickness.freecad_backend()
    if not backend:raise ValueError('Fitted CAD surfaces need FreeCAD Python libraries on the host')
    if view3d.mesh_version(source)!=rule['cloud_version']:raise ValueError('The point cloud changed; select the region again')
    source_hash=hashlib.sha256(source.read_bytes()).hexdigest()
    rec=view3d.read_ply(source);xyz=np.column_stack([rec[k] for k in ('x','y','z')])
    mask=cleanup.selected(xyz,rule['region'])
    normals=np.column_stack([rec[k] for k in ('nx','ny','nz')])[mask] if all(k in rec.dtype.names for k in ('nx','ny','nz')) else None
    print('Fitting selected scan samples and checking held-out error…',flush=True)
    model,report,samples,colours=fit_points(xyz[mask],rule,normals)
    report['source_selected_points']=int(mask.sum())
    output.mkdir(parents=True,exist_ok=True)
    spec=dict(model=model,output=str(output),library=backend['library'],mm=rule['mm'],direction=rule['direction'])
    print('Building smooth CAD geometry and validating STEP…',flush=True)
    result=subprocess.run([backend['executable'],str(Path(__file__).with_name('surface_fit_cad.py'))],input=json.dumps(spec),
                          text=True,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=180)
    lines=result.stdout.splitlines()
    if result.returncode or not any(line.startswith('FIT_CAD_RESULT ') for line in lines):
        raise ValueError('Smooth CAD construction failed: '+(lines[-1][:300] if lines else 'FreeCAD unavailable'))
    report.update(json.loads(next(line[len('FIT_CAD_RESULT '):] for line in lines if line.startswith('FIT_CAD_RESULT '))))
    for label,name in [('surface','fitted.ply'),('body','fitted-body.ply')]:
        path=output/(label+'-tessellation.json')
        if not path.exists():continue
        tessellation=json.loads(path.read_text());vertices=np.asarray(tessellation['vertices_mm'])/1000;tri=np.asarray(tessellation['triangles'],np.int32)
        if not len(vertices) or not np.isfinite(vertices).all() or not len(tri):raise ValueError('CAD preview tessellation failed')
        pointcloud.write_mesh_ply(output/name,vertices,np.tile([115,219,176],(len(vertices),1)),tri,normals=pointcloud.vertex_normals(vertices,tri))
        if label=='body':
            if not thickness._mesh(vertices,tri).is_watertight():raise ValueError('The CAD body preview has invalid topology; reduce thickness or reverse direction')
            (output/'fitted-body.stl').write_bytes(view3d.handoff_stl(output/name))
        path.unlink()
    pointcloud.write_ply(output/'fitted-error.ply',samples,colours)
    if source_hash!=hashlib.sha256(source.read_bytes()).hexdigest() or view3d.mesh_version(source)!=rule['cloud_version']:
        raise ValueError('The point cloud changed during fitting; preview again')
    report.update(source_hash=source_hash,cloud_version=rule['cloud_version'],preview_deflection_mm=.02)
    (output/'fitted.json').write_text(json.dumps(dict(report=report,rule=rule,model=model),indent=2))
    return report


def apply(directory,rule):
    directory=Path(directory);validated=settings(rule)
    if (not isinstance(rule.get('source_hash'),str) or not re.fullmatch('[0-9a-f]{64}',rule['source_hash'])
            or hashlib.sha256((directory/'cloud.ply').read_bytes()).hexdigest()!=rule['source_hash']):
        raise ValueError('The fit source changed; preview again')
    with tempfile.TemporaryDirectory(prefix='.surface-fit-',dir=directory.parent) as tmp:
        report=generate(directory,validated,tmp)
        for name in NAMES:
            (directory/name).unlink(missing_ok=True)
            if (Path(tmp)/name).is_file():shutil.copy2(Path(tmp)/name,directory/name)
    session_path=directory/'session.json';session=json.loads(session_path.read_text());session['surface_fit']=report
    session_path.write_text(json.dumps(session,indent=2))
    return f"Saved fitted {report['kind']} STEP surface"+(' and smooth cutting body.' if report['body_available'] else '.')


def available(directory):
    directory=Path(directory)
    try:
        report=json.loads((directory/'fitted.json').read_text())['report']
        if report.get('cloud_version')!=view3d.mesh_version(directory/'cloud.ply') or not (directory/'fitted.step').is_file():return None
        return dict(report,version=view3d.mesh_version(directory/'fitted.json'))
    except (OSError,ValueError,KeyError,TypeError):return None


def main():
    try:
        spec=json.load(sys.stdin);start=time.monotonic();report=generate(spec['directory'],spec['rule'],spec['output'])
        (Path(spec['output'])/'preview.json').write_text(json.dumps(dict(job=spec['job'],report=report)))
        print(f"Fit preview ready · held-out RMS {report['validation']['rms_mm']:.3f} mm · {time.monotonic()-start:.1f} s. No scan files changed.",flush=True)
    except Exception as error:
        print(str(error),flush=True);raise SystemExit(1)


if __name__=='__main__':main()
