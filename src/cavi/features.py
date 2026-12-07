"""Reusable, offline-by-default DINOv2 ViT-S/14 spatial features (no training)."""
from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import cv2
import numpy as np
from .schemas import InputError

COMMIT = '7764ea0f912e53c92e82eb78a2a1631e92725fc8'
MODEL = 'dinov2_vits14'


@dataclass
class PatchFeatures:
    descriptors: np.ndarray
    centers: np.ndarray
    grid: tuple
    resized_shape: tuple
    original_shape: tuple


class DinoFeatures:
    def __init__(self, root, device='cpu', max_side=518):
        import torch
        self.root=Path(root); self.device=device; self.max_side=max_side
        if max_side<28:raise InputError('DINO resolution must be at least 28')
        if device not in {'cpu','cuda'} or (device=='cuda' and not torch.cuda.is_available()):
            raise InputError('Requested DINO device unavailable')
        hub=self.root/'.cache/torch'
        repo=hub/f'facebookresearch_dinov2_{COMMIT}'
        weights=hub/'checkpoints/dinov2_vits14_pretrain.pth'
        if not repo.is_dir() or not weights.is_file():
            raise InputError('DINOv2 code/weights unavailable; explicitly run python -m cavi.features --download --root <root>')
        torch.set_num_threads(min(4,torch.get_num_threads()))
        self.model=torch.hub.load(str(repo),MODEL,source='local',pretrained=False)
        self.model.load_state_dict(torch.load(weights,map_location='cpu',weights_only=True))
        self.model.eval().to(device)
        self._cache={}
        self.provenance={'model':MODEL,'commit':COMMIT,'weights_sha256':hashlib.sha256(weights.read_bytes()).hexdigest(),
                         'torch':torch.__version__,'device':device,'max_side':max_side}

    def extract(self, image):
        import torch
        a=image.pixels
        if a.dtype!=np.uint8 or image.channel_order not in {'BGR','BGRA','BGRX'}:
            raise InputError('DINO requires uint8 color input')
        h,w=a.shape[:2];ratio=self.max_side/max(h,w)
        key=hashlib.sha256(str((a.shape,str(a.dtype),image.channel_order)).encode()+a.tobytes()).hexdigest()
        if key in self._cache:
            self._cache[key]=self._cache.pop(key)
            return self._cache[key]
        nh,nw=max(14,round(h*ratio/14)*14),max(14,round(w*ratio/14)*14)
        rgb=cv2.resize(a[:,:,:3][:,:,::-1],(nw,nh),interpolation=cv2.INTER_AREA).copy()
        tensor=torch.from_numpy(rgb).permute(2,0,1).float()/255.
        tensor=(tensor-torch.tensor([.485,.456,.406])[:,None,None])/torch.tensor([.229,.224,.225])[:,None,None]
        with torch.inference_mode():
            tokens=self.model.forward_features(tensor[None].to(self.device))['x_norm_patchtokens'][0]
            tokens=torch.nn.functional.normalize(tokens,dim=1).cpu().numpy()
        yy,xx=np.mgrid[:nh//14,:nw//14]
        centers=np.column_stack([(xx.ravel()+.5)*14*w/nw,(yy.ravel()+.5)*14*h/nh])
        result=PatchFeatures(tokens,centers,(nh//14,nw//14),(nh,nw),(h,w))
        self._cache[key]=result
        if len(self._cache)>256:
            self._cache.pop(next(iter(self._cache)))
        return result


def patch_selection(features, mask, fraction=.8):
    nh,nw=features.resized_shape;gh,gw=features.grid
    if mask.shape!=features.original_shape:raise InputError('Feature mask dimensions differ')
    sampled=cv2.resize((mask>0).astype(np.float32),(nw,nh),interpolation=cv2.INTER_AREA)
    return sampled.reshape(gh,14,gw,14).mean(axis=(1,3)).ravel()>=fraction


def match_patches(source,target,source_valid,target_valid,min_similarity=.5,min_margin=.015):
    si=np.flatnonzero(source_valid);ti=np.flatnonzero(target_valid)
    if len(si)<2 or len(ti)<2:return np.empty((0,2)),np.empty((0,2)),[]
    a=source.descriptors[si];b=target.descriptors[ti]
    if not np.isfinite(a).all() or not np.isfinite(b).all():raise InputError('Nonfinite feature descriptors')
    scores=a@b.T
    order=np.argsort(scores,axis=1)[:,-2:];reverse=scores.argmax(axis=0)
    pairs=[];qualities=[]
    for i,(second,best) in enumerate(order):
        similarity=float(scores[i,best]);margin=float(scores[i,best]-scores[i,second])
        if reverse[best]==i and similarity>=min_similarity and margin>=min_margin:
            pairs.append((si[i],ti[best]));qualities.append({'cosine':similarity,'margin':margin})
    if not pairs:return np.empty((0,2)),np.empty((0,2)),[]
    pairs=np.asarray(pairs)
    return source.centers[pairs[:,0]],target.centers[pairs[:,1]],qualities


if __name__=='__main__':
    import argparse,torch
    parser=argparse.ArgumentParser();parser.add_argument('--root',type=Path,required=True);parser.add_argument('--download',action='store_true')
    args=parser.parse_args()
    if args.download:
        torch.hub.set_dir(str(args.root.resolve()/'.cache/torch'))
        torch.hub.load('facebookresearch/dinov2:'+COMMIT,MODEL,trust_repo=True,skip_validation=True)
    print(json.dumps(DinoFeatures(args.root).provenance,indent=2))
