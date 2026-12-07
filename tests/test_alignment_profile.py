"""Opposite faces share their outline/rim, not their broad surfaces."""
import numpy as np
from unittest.mock import patch
from tribuutscan import alignment_auto,alignment_profile


def thin_pair(count=70000):
    rng=np.random.default_rng(26)
    xy=rng.uniform(-.075,.075,(count,2));radius=np.linalg.norm(xy,axis=1)
    # Off-centre rectangular opening with a keyed/chamfered corner.
    hole=(xy[:,0]>-.019)&(xy[:,0]<.025)&(xy[:,1]>-.035)&(xy[:,1]<.039)
    notch=(xy[:,0]>.015)&(xy[:,0]<.029)&(xy[:,1]>.025)&(xy[:,1]<.045)
    keep=(radius<.075)&~hole&~notch;xy=xy[keep];radius=radius[keep]
    height=.003*(radius/.075)**2
    thickness=.0002+.0018*(1-(radius/.075)**4)
    centre=np.array([.03,.02,-.3])
    top=np.column_stack([xy,height])+centre
    bottom=np.column_stack([xy,height-thickness])+centre
    yaw,pitch=np.radians([57,171]);rz=np.array([[np.cos(yaw),-np.sin(yaw),0],[np.sin(yaw),np.cos(yaw),0],[0,0,1]])
    rx=np.array([[1,0,0],[0,np.cos(pitch),-np.sin(pitch)],[0,np.sin(pitch),np.cos(pitch)]])
    capture=rz@rx;capture_centre=np.array([.09,-.03,-.28])
    moving=(bottom-centre)@capture.T+capture_centre
    expected=np.eye(4);expected[:3,:3]=capture.T;expected[:3,3]=centre-capture.T@capture_centre
    na=np.tile([0,0,1.],(len(top),1));nb=np.tile(np.array([0,0,-1.])@capture.T,(len(moving),1))
    return top,moving,na,nb,expected,bottom


def test_opposite_faces_flip_match_rim_and_preserve_shell_separation():
    a,b,na,nb,expected,bottom=thin_pair();originals=a.copy(),b.copy()
    proposal=alignment_profile.register(a,b,na,nb,log=lambda *_:None)
    assert proposal is not None
    assert proposal['kind']=='opposite-faces' and proposal['normal_angle_degrees']>175
    placed=b@np.asarray(proposal['transform'])[:3,:3].T+np.asarray(proposal['transform'])[:3,3]
    # Rim thickness is not directly observable from two open faces: the seam is an estimate.
    # Check the known rigid pose, useful shell clearance and no arbitrary scale/collapse.
    assert np.median(np.linalg.norm(placed-bottom,axis=1))<.0008,proposal
    assert np.median(a[:,2]-placed[:,2])>.0007
    assert proposal['relief_correlation']<-.8 and proposal['matched_rim_bins']>100
    assert proposal['profile_error_mm']<1 and proposal['rim_rmse_mm']<1
    assert np.array_equal(a,originals[0]) and np.array_equal(b,originals[1])
    # Auto must take the opposing-face path before running surface ICP or the native search.
    with patch.object(alignment_auto.alignment_refine,'refine',side_effect=AssertionError('Faces must not be collapsed by ICP')),patch.object(alignment_auto,'super4pcs',side_effect=AssertionError('Need rim matching')):
        result=alignment_auto.register(a,b,reference_normals=na,moving_normals=nb,log=lambda *_:None)
    assert result['kind']=='opposite-faces' and result['after_overlap']>=0


def test_same_face_and_flat_regions_are_not_misclassified_as_top_and_bottom():
    a,b,na,nb,_,_=thin_pair()
    assert alignment_profile.register(a,a.copy(),na,na,log=lambda *_:None) is None
    plane=a.copy();plane[:,2]=-.3
    assert alignment_profile.register(plane,plane+[.03,0,.01],na,na,log=lambda *_:None) is None
    assert alignment_profile.register(a,b*1.5,na,nb,log=lambda *_:None) is None


def test_missing_rim_or_incompatible_opening_does_not_invent_a_join():
    a,b,na,nb,_,_=thin_pair()
    # Retain a local patch only: there is no closed outside + inner opening to match.
    selected=a[:,0]>.045
    assert alignment_profile.register(a[selected],b,na[selected],nb,log=lambda *_:None) is None
