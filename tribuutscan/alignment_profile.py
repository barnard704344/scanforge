"""Rim registration for opposite faces of a thin part, in viewer metres.

Broad faces are complementary surfaces, not ICP correspondences. Detect them
from opposing relief, register labelled outer/inner outlines, then locate the
shared rim in depth. No scale changes or fabricated connecting geometry.
"""
import numpy as np
from . import alignment


def _nearest(source, target):
    import cv2
    d,i=cv2.batchDistance(np.asarray(source,np.float32),np.asarray(target,np.float32),cv2.CV_32F,normType=cv2.NORM_L2,K=1)
    return d[:,0],i[:,0]


def _sample(contour,count=400):
    contour=np.asarray(contour,float)
    following=np.roll(contour,-1,axis=0)
    lengths=np.linalg.norm(following-contour,axis=1);at=np.r_[0,np.cumsum(lengths)]
    if at[-1]<=0:raise ValueError('Empty outline')
    d=np.linspace(0,at[-1],count,endpoint=False);idx=np.minimum(np.searchsorted(at,d,side='right')-1,len(contour)-1)
    f=(d-at[idx])/np.maximum(lengths[idx],1e-12)
    return contour[idx]+(following[idx]-contour[idx])*f[:,None]


def _profile(points,normals=None):
    import cv2
    p=np.asarray(points,float)
    if len(p)>120000:p=p[np.random.default_rng(7).choice(len(p),120000,False)]
    centre=np.median(p,axis=0);w,v=np.linalg.eigh(np.cov(p.T))
    if w[1]<=0 or np.sqrt(w[0]/w[1])>.15:return None
    n=v[:,0]
    if normals is not None:
        normals=np.asarray(normals,float)
        if normals.shape!=np.asarray(points).shape or not np.isfinite(normals).all():return None
    facing=np.mean(normals,axis=0) if normals is not None else -centre
    if abs(n@facing)<np.linalg.norm(facing)*.2:return None
    if n@facing<0:n=-n
    u=v[:,2];basis=np.column_stack([u,np.cross(n,u),n]);local=(p-centre)@basis
    extent=np.ptp(np.percentile(local[:,:2],[1,99],axis=0),axis=0)
    if min(extent)<.015:return None
    cell=float(np.clip(max(extent)/280,.00035,.001))
    origin=local[:,:2].min(0)-cell*5
    ij=np.floor((local[:,:2]-origin)/cell).astype(int)
    size=ij.max(0)+6
    if max(size)>1000:return None
    image=np.zeros((size[1],size[0]),np.uint8);image[ij[:,1],ij[:,0]]=255
    image=cv2.morphologyEx(image,cv2.MORPH_CLOSE,np.ones((5,5),np.uint8))
    contours,hierarchy=cv2.findContours(image,cv2.RETR_CCOMP,cv2.CHAIN_APPROX_NONE)
    if hierarchy is None:return None
    hierarchy=hierarchy[0]
    outer=max((i for i in range(len(contours)) if hierarchy[i,3]<0),key=lambda i:cv2.contourArea(contours[i]))
    area=cv2.contourArea(contours[outer]);holes=[i for i in range(len(contours)) if hierarchy[i,3]==outer and cv2.contourArea(contours[i])>area*.02]
    # A recognisable inner opening anchors rotation; a round rim alone cannot.
    if not holes:return None
    holes.sort(key=lambda i:cv2.contourArea(contours[i]),reverse=True)
    outlines=[_sample(contours[i][:,0,:]*cell+origin+cell/2) for i in [outer,holes[0]]]
    if np.linalg.det(basis)<.999999:raise ValueError('Invalid profile coordinate frame')
    return dict(points=local,basis=basis,centre=centre,outlines=outlines,cell=cell)


def _fit(a,b):
    """Rigid b -> a in 2D or 3D, with reflection forbidden."""
    u,_,vt=np.linalg.svd((b-b.mean(0)).T@(a-a.mean(0)))
    fix=np.eye(a.shape[1]);fix[-1,-1]=np.linalg.det(vt.T@u.T)
    r=vt.T@fix@u.T
    return r,a.mean(0)-b.mean(0)@r.T


def _outline_score(a,b,m,t):
    metrics=[]
    for reference,moving in zip(a,b):
        placed=moving@m.T+t
        for src,dst in [(reference,placed),(placed,reference)]:
            d,_=_nearest(src,dst);metrics.append(float(np.sqrt(np.mean(np.minimum(d,np.percentile(d,95))**2))))
    return float(np.mean(metrics)),max(metrics)


def _outline_candidates(a,b):
    # A proper 3D flip has a reflection in the projected plane and reverses its normal.
    reflection=np.diag([1.,-1.]);ranked=[]
    for angle in np.radians(np.arange(0,360,5)):
        c,s=np.cos(angle),np.sin(angle);m=np.array([[c,-s],[s,c]])@reflection
        t=a[0].mean(0)-b[0].mean(0)@m.T
        score,_=_outline_score(a,b,m,t);ranked.append((score,angle,m,t))
    ranked.sort(key=lambda row:row[0]);seeds=[]
    for row in ranked:
        if any(abs(np.angle(np.exp(1j*(row[1]-previous[1]))))<np.radians(25) for previous in seeds):continue
        seeds.append(row)
        if len(seeds)==4:break
    candidates=[]
    for _,_,m,t in seeds:
        for _ in range(25):
            targets=[];sources=[]
            for reference,moving in zip(a,b):
                placed=moving@m.T+t;d,idx=_nearest(placed,reference)
                keep=d<=max(.0015,np.percentile(d,85))
                targets.append(reference[idx[keep]]);sources.append(placed[keep])
            r,delta=_fit(np.concatenate(targets),np.concatenate(sources))
            m,t=r@m,t@r.T+delta
            if np.max(np.abs(delta))<1e-6 and abs(r[1,0])<1e-5:break
        score,worst=_outline_score(a,b,m,t)
        candidates.append(dict(matrix=m,translation=t,error=score,worst=worst))
    return sorted(candidates,key=lambda row:row['error'])


def _grid(points,cell):
    ij=np.floor(points[:,:2]/cell).astype(np.int64)
    keys=ij[:,0]*1000003+ij[:,1]
    keys,inv,count=np.unique(keys,return_inverse=True,return_counts=True)
    means=np.column_stack([np.bincount(inv,weights=points[:,axis])/count for axis in range(3)])
    return keys,means


def _pairs(a,b,cell):
    ka,pa=_grid(a,cell);kb,pb=_grid(b,cell)
    _,ia,ib=np.intersect1d(ka,kb,return_indices=True)
    return pa[ia],pb[ib]


def register(reference,moving,reference_normals=None,moving_normals=None,log=print):
    profiles=[_profile(p,n) for p,n in [(reference,reference_normals),(moving,moving_normals)]]
    if any(p is None for p in profiles):return None
    a,b=profiles;cell=max(a['cell'],b['cell'])
    log('Checking opposite faces against the outer rim and inner opening…')
    candidates=_outline_candidates(a['outlines'],b['outlines']);good=[]
    for proposal in candidates:
        m,t=proposal['matrix'],proposal['translation']
        if proposal['error']>max(.0012,cell*2.5) or proposal['worst']>max(.002,cell*4):continue
        # Keep the measured height for relief classification, before flipping it.
        q=b['points'].copy();q[:,:2]=q[:,:2]@m.T+t
        pairs_a,pairs_b=_pairs(a['points'],q,max(cell*3,.0015))
        if len(pairs_a)<150:continue
        # Dense face bins exclude the raised rim's occasional tabs and depth noise.
        lo,hi=np.percentile(pairs_a[:,2],[10,90]);interior=(pairs_a[:,2]>=lo)&(pairs_a[:,2]<=hi)
        ha,hb=pairs_a[interior,2],pairs_b[interior,2]
        if min(np.std(ha),np.std(hb))<.00035:continue
        correlation=float(np.corrcoef(ha,hb)[0,1])
        if correlation>-.55:continue
        # Register only the measured outer rim in depth; the broad faces must stay apart.
        rim=[]
        for p,outline in [(a['points'],a['outlines'][0]),(q,a['outlines'][0])]:
            d,_=_nearest(p[:,:2],outline)
            rim.append(p[d<cell*2.5])
        ra,rb=_pairs(*rim,max(cell*3,.0015))
        if len(ra)<60:continue
        offsets=ra[:,2]+rb[:,2];middle=np.median(offsets)
        keep=np.abs(offsets-middle)<max(cell*3,.0015)
        if keep.sum()<50:continue
        rb=rb.copy();rb[:,2]*=-1
        # A small rigid tilt matches the rim's depth plane; no shear or scaling.
        r,offset=_fit(ra[keep],rb[keep])
        turn=np.degrees(np.arccos(np.clip((np.trace(r)-1)/2,-1,1)))
        if turn>5:continue
        placed=pairs_b.copy();placed[:,2]*=-1;placed=placed@r.T+offset
        gap=pairs_a[:,2]-placed[:,2]
        thickness=float(np.median(gap[interior]));crossing=float(np.mean(gap[interior]<-max(.00075,cell*1.5)))
        if thickness<.0002 or crossing>.15:continue
        flip=np.eye(3);flip[:2,:2]=m;flip[2,2]=-1
        local_rotation=r@flip
        local_offset=r@np.r_[t,0.]+offset
        rotation=a['basis']@local_rotation@b['basis'].T
        translation=a['centre']+a['basis']@local_offset-rotation@b['centre']
        matrix=np.eye(4);matrix[:3,:3]=rotation;matrix[:3,3]=translation
        # Rim residuals, distinct from full-surface overlap or a thickness measurement.
        seam=ra[keep]-(rb[keep]@r.T+offset)
        seam_rms=float(np.sqrt(np.mean(np.sum(seam**2,axis=1))))
        good.append(dict(transform=alignment.rigid(matrix).tolist(),method='Opposite faces · rim and opening',
            profile_error_mm=proposal['error']*1000,rim_rmse_mm=seam_rms*1000,
            relief_correlation=correlation,estimated_separation_mm=thickness*1000,
            matched_rim_bins=int(keep.sum()),crossing_share=crossing,
            normal_angle_degrees=float(np.degrees(np.arccos(np.clip(a['basis'][:,2]@(rotation@b['basis'][:,2]),-1,1)))),
            score=proposal['error']+seam_rms*.2))
    if not good:return None
    good.sort(key=lambda row:row['score']);result=good[0];best_score=result.pop('score')
    result['alternatives']=[{k:v for k,v in item.items() if k!='score'} for item in good[1:] if item['score']<best_score+.0005]
    result['kind']='opposite-faces'
    result['warnings']=['Top and bottom detected from opposing relief. Rim-based preview: inspect the join and separation before saving.']
    if result['alternatives']:result['warnings'].append('The outline permits another orientation; use Other orientation to inspect it.')
    return result
