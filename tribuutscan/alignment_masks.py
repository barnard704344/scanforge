"""Owned snapshots of source cleanup, applied before fusion of aligned raw frames."""
import json
from pathlib import Path
import numpy as np

FILE = 'alignment-policies.npz'


def snapshot(scanner, directory, transform, offset):
    from . import cloud, view3d
    rec = view3d.read_ply(Path(directory)/'cloud.ply')
    points = np.column_stack([rec[k] for k in ('x','y','z')]) * [1000,-1000,-1000]
    cell = max(1.5, scanner.cloud.point_mm*3)
    keys = np.unique(cloud.pack(np.floor(points/cell+1e-5).astype(np.int64)))
    support = np.unique(np.concatenate([keys,(keys[:,None]+cloud.STEPS_26).ravel()]))
    indices = [i for i,_ in scanner.frame_poses()] + [i for i,_ in scanner.poses]
    if not indices:
        raise ValueError('The source has no accepted frames')
    return dict(first=min(indices)+offset, end=max(indices)+offset+1, offset=offset,
        to_source=np.linalg.inv(transform).tolist(), preset=scanner.preset, mode=scanner.scene.mode,
        remove_base=scanner.remove_base, scene=scanner.scene.state(), crop=scanner.crop,
        cleanup=scanner.cleanup, automatic=scanner.automatic, cell_mm=cell, support=support,
        children=scanner.alignment_policies)


def save(directory, roots):
    arrays = {}
    def encode(value):
        if isinstance(value,np.ndarray):
            key='data_'+str(len(arrays));arrays[key]=value;return {'array':key}
        if isinstance(value,dict):return {k:encode(v) for k,v in value.items()}
        if isinstance(value,(list,tuple)):return [encode(v) for v in value]
        if isinstance(value,np.generic):return value.item()
        return value
    manifest=json.dumps(encode(roots),allow_nan=False).encode()
    np.savez_compressed(Path(directory)/FILE,manifest=np.frombuffer(manifest,np.uint8),**arrays)


def load(directory):
    path=Path(directory)/FILE
    if not path.exists():return []
    with np.load(path,allow_pickle=False) as data:
        def decode(value):
            if isinstance(value,dict):
                if set(value)=={'array'}:return data[value['array']].copy()
                return {k:decode(v) for k,v in value.items()}
            if isinstance(value,list):return [decode(v) for v in value]
            return value
        return decode(json.loads(data['manifest'].tobytes()))


class Masker:
    def __init__(self,roots):
        self.roots=roots;self.probes={}

    def _one(self,node,index,points,depth):
        from . import cloud,cleanup
        if depth>32:raise ValueError('This aligned scan has too many nested alignment steps')
        transform=np.asarray(node['to_source'],float)
        local=points@transform[:3,:3].T+transform[:3,3]*1000
        key=id(node)
        if key not in self.probes:
            probe=cloud.Scanner(node['preset'],mode=node['mode'],remove_base=node['remove_base'],log=lambda *_:None)
            probe.scene.load(node['scene']);probe.crop=node['crop'];probe.cleanup=[cleanup.validate(v) for v in node['cleanup']]
            probe.automatic=node['automatic'];self.probes[key]=probe
        mask=self.probes[key].output_mask(local,connect=False)
        keys=cloud.pack(np.floor(local/node['cell_mm']+1e-5).astype(np.int64))
        mask &= np.isin(keys,node['support'])
        if node['children']:
            original=index-node['offset'];child=np.zeros(len(points),bool);found=False
            for item in node['children']:
                if item['first']<=original<item['end']:
                    child |= self._one(item,original,local,depth+1);found=True
            if not found:raise ValueError('An aligned frame has no saved cleanup policy')
            mask &= child
        return mask

    def keep(self,index,points):
        mask=np.zeros(len(points),bool);found=False
        for node in self.roots:
            if node['first']<=index<node['end']:
                mask |= self._one(node,index,points,0);found=True
        if not found:raise ValueError('An aligned frame has no saved cleanup policy')
        return mask

    def close(self):
        for probe in self.probes.values():probe.discard()
        self.probes.clear()
