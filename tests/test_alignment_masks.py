"""A combined cleaned session must not resurrect excluded source geometry on rebuild/fusion."""
from pathlib import Path
import tempfile
from types import SimpleNamespace
from unittest.mock import patch
import numpy as np
from tribuutscan import alignment, alignment_masks, cloud, fusion, view3d
from tribuutscan.scene import Scene
from test_alignment import make_session, hashes, rejected


def test_cleaned_still_sessions_merge_restore_and_nested_merge_preserve_cleanup():
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp);a=make_session(root,'a-scan');b=make_session(root,'b-scan',50)
        for path in (a,b):
            sc=cloud.Scanner.restore(path,log=lambda *_:None)
            try:
                sc.scene=Scene('still',sc.rng)
                sc.crop=dict(axes=np.eye(3).tolist(),lo=[-1,-100,-300],hi=[7,1,-240])
                sc.save(path)
            finally:sc.discard()
        before=hashes(a),hashes(b)
        t=np.eye(4);t[1,3]=.05;out=root/'joined-scan'
        alignment.merge(a,b,out,t,[alignment.version(a),alignment.version(b)],log=lambda *_:None)
        assert (hashes(a),hashes(b))==before
        assert (out/alignment_masks.FILE).is_file()
        for first,second,matrix,result in [(out,a,np.eye(4),root/'nested-scan')]:
            alignment.merge(first,second,result,matrix,[alignment.version(first),alignment.version(second)],log=lambda *_:None)
            sc=cloud.Scanner.restore(result,log=lambda *_:None)
            try:
                assert len(sc.alignment_policies)==2
                assert sc.crop is None and sc.scene.mode=='free'
                # Rebuilding at another resolution cannot restore the crop's deleted half.
                sc.remerge({},point_mm=.4)
                xyz=sc.output_cloud().xyz/sc.output_cloud().n[:,None]
                assert len(xyz)>0 and xyz[:,0].max()<=7
                masker=alignment_masks.Masker(sc.alignment_policies)
                try:
                    for i,pose in sc.frame_poses():
                        # Coordinates in the joined world, not the source camera coordinates.
                        points=np.array([[3,3,253],[12,3,253],[3,3,500]],float)
                        assert masker.keep(i,points).tolist()==[True,False,False],(i,pose)
                finally:masker.close()
            finally:sc.discard()
        assert (hashes(a),hashes(b))==before


def test_source_cleanup_masks_depth_before_cpu_or_gpu_fusion():
    class Pinhole:
        K=np.eye(3)
        def __call__(self,data):return data
    class Engine:
        frames=0;empty=0
        def set_camera(self,*args):raise AssertionError('Raw GPU path bypasses source cleanup')
        def integrate(self,depth,rgb,pose):self.depth=depth.copy();self.frames+=1
    engine=Engine();seen=[]
    camera=SimpleNamespace(window_mm=(0,500),colour={},backproject=lambda u,v,z:np.column_stack([u,v,z]))
    pose=np.eye(4);pose[:3,3]=[.01,.02,.03]
    frame={'depth':np.ones((2,2)), 'yuyv':b'', 'color':np.zeros((2,2,3)), '_scan_index':1002}
    def mask(index,world):
        seen.append((index,world));return np.array([True,False,False,True])
    with patch.object(fusion,'Pinhole',Pinhole),patch.object(fusion,'CAMERA',camera),patch.object(fusion,'open_engine',return_value=engine),patch.object(fusion,'frame_images',return_value=(np.full((2,2),250.),np.zeros((2,2,3)))):
        fusion.fuse([(frame,pose,None)],source_mask=mask,log=lambda *_:None)
    assert seen[0][0]==1002
    assert np.allclose(seen[0][1],[[10,20,280],[11,20,280],[10,21,280],[11,21,280]])
    assert engine.depth.tolist()==[[250,0],[0,250]]
