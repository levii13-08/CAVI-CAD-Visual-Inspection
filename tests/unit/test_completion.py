from pathlib import Path

import cv2
import numpy as np

from cavi.classical import candidates, edge_distance
from cavi.mask_parser import extract_parts
from cavi.schemas import ImageInput, PartDefinition
from cavi.structure import StructuralVerifier, observed_edge_segments


def part(labels):
    cad=ImageInput(Path("synthetic.png"),np.zeros((*labels.shape,3),np.uint8),
                   "PNG","BGR","RGB",None)
    return next(extract_parts("fixture",[PartDefinition(0,"part",1)],labels,cad))


def test_structural_verifier_requires_distributed_boundary_support():
    labels=np.zeros((360,420),np.uint8)
    labels[60:300,100:330]=1
    expected=part(labels)
    photo=np.full((360,420,3),25,np.uint8)
    photo[65:305,106:336]=190
    fit=StructuralVerifier(photo).measure(expected)
    assert fit["verified"] and min(fit["side_agreement"])>.8
    assert np.linalg.norm(np.subtract(fit["offset_px"],[6,5]))<=3
    photo[:]=25
    photo[:,106:]=190
    assert not StructuralVerifier(photo).measure(expected)["verified"]


def test_extended_search_finds_inverted_asymmetric_template():
    labels=np.zeros((300,320),np.uint8)
    labels[110:146,75:86]=1
    labels[134:146,75:106]=1
    item=part(labels)
    photo=np.zeros((*labels.shape,3),np.uint8)
    flipped=cv2.rotate(item.binary_mask,cv2.ROTATE_180)
    photo[118:154,148:179][flipped>0]=230
    edges,dist=edge_distance(photo)
    rules={"angles":[0,180],"scales":[1.],"search_radii_diameters":[3.2],"max_candidates":3}
    found=candidates(item,dist,rules,allowed_centers=np.ones(labels.shape,bool))
    assert found[0]["angle"]==180
    assert np.linalg.norm(np.subtract(found[0]["center"],[163.5,136]))<=3
    segments,coverage=observed_edge_segments([[[148,118],[178,118],[178,153],[148,153]]],
                                             [0,0],edges,28)
    assert segments and 0<coverage<1
