import json
from pathlib import Path
import cv2
import numpy as np
from cavi.classical import candidates, edge_distance, evidence, assign, verdict
from cavi.mask_parser import extract_parts
from cavi.schemas import ImageInput, PartDefinition


def fixture():
    labels=np.zeros((160,160),np.uint8);labels[55:95,55:95]=1
    cad=np.zeros((160,160,4),np.uint8);cad[:,:,3]=255
    item=next(extract_parts("test",[PartDefinition(0,"bolt",1)],labels,
                          ImageInput(Path("x"),cad,"PNG","BGRA","RGBA",None)))
    config=json.loads(Path("config/classical.json").read_text())
    return item,config


def test_translation_rotation_and_empty_reference():
    item,config=fixture()
    photo=np.zeros((160,160,3),np.uint8)
    points=cv2.boxPoints(((82,84),(40,40),15)).astype(int)
    cv2.fillPoly(photo,[points],200)
    edges,distance=edge_distance(photo)
    found=candidates(item,distance,config)
    assert found and found[0]["score"]<.04
    assert np.linalg.norm(np.array(found[0]["center"])-[82,84])<8
    assert all(np.linalg.norm(np.array(a["center"])-b["center"])>.3*np.sqrt(4*item.area/np.pi)
               for i,a in enumerate(found) for b in found[i+1:])


def test_luminance_texture_and_overlap_assignment():
    item,config=fixture()
    candidate={"score":.01,"center":[75,75],"bbox":[55,55,95,95],"scale":1.,"angle":0}
    occupied=np.zeros((160,160),bool)
    cues=[]
    for level in [30,200]:
        photo=np.full((160,160,3),100,np.uint8);photo[55:95,55:95]=level
        edges,_=edge_distance(photo)
        cues.append(evidence(photo,item,candidate,edges,occupied))
    assert cues[0]["luminance_delta"]<0<cues[1]["luminance_delta"]
    assert cues[1]["texture_range"]==0
    rows=[{"category":kind,"diameter":40,"candidates":[dict(candidate)]}
          for kind in ["bolt","bolt","washer"]]
    matched=assign(rows)
    assert sum(matched[i] is not None for i in [0,1])==1
    assert matched[2] is not None
    assert verdict(None,"bolt",config)[0]=="UNCERTAIN"
    assert verdict(cues[0],"bolt",config)[0]=="UNCERTAIN"


def test_tiny_invalid_ring_and_no_edges():
    item,config=fixture()
    photo=np.zeros((160,160,4),np.uint8)
    edges,distance=edge_distance(photo[:,:,:3])
    assert not edges.any()
    proposal={"score":1.,"center":[75,75],"bbox":[55,55,95,95],"scale":.1,"angle":0}
    cues=evidence(photo,item,proposal,edges,np.ones((160,160),bool))
    assert not cues["E2_valid"] and cues["luminance_delta"] is None
