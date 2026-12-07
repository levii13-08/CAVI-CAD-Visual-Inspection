import json
from pathlib import Path
import numpy as np
import pytest

from cavi.registration import (project_points,project_box,fit_models,normalize,
                               structure_masks,register,RegistrationPolicy,coarse_edge_search)
from cavi.schemas import ImageInput,InputError


def image(a):
    return ImageInput(Path('synthetic'),a,'PNG','BGRA','RGBA',None)


def test_known_transform_inverse_and_outliers():
    rng=np.random.default_rng(17);source=rng.uniform(0,500,(40,2))
    h=np.array([[1.2,-.15,23],[.15,1.2,-8],[0,0,1.]])
    target=project_points(h,source)
    np.testing.assert_allclose(project_points(np.linalg.inv(h),target),source,atol=1e-9)
    target[-8:]=rng.uniform(0,500,(8,2))
    fits=fit_models(source,target)
    assert fits[0][0]=='similarity'
    np.testing.assert_allclose(fits[0][1],h,atol=1e-4)
    assert fits[0][2].sum()==32


@pytest.mark.parametrize('name,h',[
    ('affine',[[1.1,.2,15],[-.1,.8,30],[0,0,1]]),
    ('homography',[[1.1,.1,15],[-.1,.9,30],[.0004,-.0002,1]])])
def test_more_complex_models_recover_known_geometry(name,h):
    source=np.random.default_rng(3).uniform(0,500,(40,2))
    target=project_points(h,source)
    model=next(m for m in fit_models(source,target) if m[0]==name)
    np.testing.assert_allclose(project_points(model[1],source),target,atol=1e-3)


def test_projection_clipping_and_horizon():
    result=project_box(np.eye(3),(-5,-2,20,30),(10,10))
    assert result['clipped_bbox']==[0,0,10,10] and not result['fully_in_bounds']
    assert result['intersects_image'];json.dumps(result)
    assert not project_box(np.eye(3),(20,20,30,30),(10,10))['intersects_image']
    h=np.eye(3);h[2]=[0,0,0]
    with pytest.raises(InputError,match='horizon'):project_points(h,[[1,2]])


def test_normalization_alpha_and_resolution_coordinates():
    a=np.full((100,200,4),255,np.uint8);a[50,100,3]=0
    before=a.copy();b,g,v,s=normalize(image(a),100)
    assert b.shape==(50,100,3) and not v[25,50]
    np.testing.assert_array_equal(a,before)
    np.testing.assert_allclose(project_points(np.linalg.inv(s),[[25,10]]),[[50,20]])


def test_missing_degenerate_correspondences_and_empty_scene():
    assert fit_models([],[])==[]
    assert fit_models([[0,0]]*5,[[1,1]]*5)==[]
    a=np.zeros((100,120,4),np.uint8);a[:,:,3]=255
    report,_=register(image(a),image(a),np.zeros((100,120),np.uint8))
    assert report['status']=='FAILED' and report['matrix_cad_to_real'] is None
    assert not report['presence_inference_allowed'];json.dumps(report)
    assert coarse_edge_search(np.zeros((20,20),np.uint8),np.zeros((20,20),np.uint8)) is None


def test_hardware_changes_do_not_change_structural_anchors():
    labels=np.zeros((200,250),np.uint8);labels[20:180,30:220]=1
    labels[70:80,70:80]=2
    f,a,values=structure_masks(labels,(250,200))
    changed=labels.copy();changed[70:80,70:80]=1
    f2,b,values2=structure_masks(changed,(250,200))
    np.testing.assert_array_equal(a,b)
    assert values==values2==[1] and not f[75,75]


def test_synthetic_alignment_and_hardware_removal():
    import cv2
    rng=np.random.default_rng(2)
    a=np.full((300,400,4),255,np.uint8);a[:,:,:3]=0
    labels=np.zeros((300,400),np.uint8);labels[40:260,50:350]=1
    texture=rng.integers(30,220,(220,300),dtype=np.uint8)
    texture=cv2.GaussianBlur(texture,(3,3),0)
    a[40:260,50:350,:3]=texture[:,:,None]
    labels[110:130,150:170]=2;a[110:130,150:170,:3]=255
    h=np.array([[1.,0,12],[0,1.,8],[0,0,1.]])
    photo=cv2.warpPerspective(a,h,(440,330));photo[:,:,3]=255
    damaged=photo.copy();damaged[118:138,162:182,:3]=100
    matrices=[]
    for p in [photo,damaged]:
        result,_=register(image(a),image(p),labels)
        assert result['status']=='ACCEPTED_STRUCTURAL'
        np.testing.assert_allclose(result['matrix_cad_to_real'],h,atol=.1)
        matrices.append(result['matrix_cad_to_real'])
    np.testing.assert_allclose(matrices[0],matrices[1],atol=.1)
