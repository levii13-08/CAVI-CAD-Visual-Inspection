from pathlib import Path
import numpy as np
import pytest
from cavi.features import PatchFeatures,match_patches,patch_selection,DinoFeatures
from cavi.registration_improved import assess
from cavi.registration_evaluation import landmark_error
from cavi.structural_refinement import refine_edges
from cavi.schemas import InputError


def test_distinctive_mutual_matching_and_ambiguous_rejection():
    p=np.array([[7,7],[21,7],[7,21],[21,21]],float)
    a=PatchFeatures(np.eye(4,dtype=np.float32),p,(2,2),(28,28),(28,28))
    b=PatchFeatures(np.eye(4,dtype=np.float32)[[2,0,3,1]],p,(2,2),(28,28),(28,28))
    source,target,quality=match_patches(a,b,np.ones(4,bool),np.ones(4,bool))
    np.testing.assert_array_equal(source,p)
    np.testing.assert_array_equal(target,p[[1,3,0,2]])
    assert all(q['cosine']==1 for q in quality)
    b.descriptors[:]=.5
    assert len(match_patches(a,b,np.ones(4,bool),np.ones(4,bool))[0])==0
    assert len(match_patches(a,b,np.zeros(4,bool),np.ones(4,bool))[0])==0


def test_patch_coordinate_mask_mapping():
    f=PatchFeatures(np.eye(4),np.zeros((4,2)),(2,2),(28,28),(56,56))
    mask=np.zeros((56,56),np.uint8);mask[:28,:28]=255
    np.testing.assert_array_equal(patch_selection(f,mask),[True,False,False,False])
    with pytest.raises(InputError):patch_selection(f,mask[:20])


def test_model_missing_is_actionable(tmp_path):
    with pytest.raises(InputError,match='unavailable'):DinoFeatures(tmp_path)


def test_wrong_geometry_and_empty_evidence():
    import cv2
    a=np.zeros((150,150),np.uint8);cv2.rectangle(a,(20,20),(120,120),255,1)
    points=np.array([[20,20],[120,20],[120,120],[20,120],[70,70]],np.float32)
    wrong=np.array([[-1,0,140],[0,1,0],[0,0,1.]])
    report=assess(wrong,points,points,a,np.ones_like(a),a)
    assert not report['geometry_sane']
    assert assess(np.eye(3),points[:2],points[:2],a,a,a)['inliers']==0
    shifted=np.array([[1,0,30],[0,1,0],[0,0,1.]])
    assert landmark_error(shifted,points,points)['mean_px']==30


def test_structural_refinement_known_translation():
    import cv2
    a=np.zeros((200,220),np.uint8);cv2.rectangle(a,(40,40),(160,150),255,1)
    h=np.array([[1.,0,8],[0,1.,6],[0,0,1.]])
    edges=cv2.warpPerspective(a,h,(220,200))
    result,metrics=refine_edges(np.eye(3),a,edges)
    assert metrics['refined_median_edge_px']<metrics['initial_median_edge_px']
    assert landmark_error(result,[[40,40],[160,40],[160,150],[40,150]],[[48,46],[168,46],[168,156],[48,156]])['mean_px']<2
    assert refine_edges(np.eye(3),a,np.zeros_like(a)) is None
