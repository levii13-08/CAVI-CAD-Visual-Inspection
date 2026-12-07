import json
from pathlib import Path

import cv2
import numpy as np

from cavi.appearance import optional_extractor
from cavi.classical import assign, candidates, edge_distance, evidence, verdict
from cavi.decision import absence_pattern, site_evidence
from cavi.mask_parser import extract_parts
from cavi.schemas import ImageInput, PartDefinition


def test_dark_hole_flat_plate_and_alpha_occlusion():
    policy = json.loads(Path("config/classical.json").read_text())["absence"]
    plate = np.full((220,220,4),255,np.uint8)
    plate[:,:,:3]=130
    box=(70,70,150,150)
    occupied=np.zeros((220,220),bool)
    structural=~occupied

    def measure():
        edges,_=edge_distance(plate[:,:,:3])
        return site_evidence(plate,edges,box,occupied,structural)

    assert absence_pattern(measure(),"washer",policy).startswith("Low-texture")
    cv2.circle(plate,(110,110),32,(70,70,70,255),-1)
    assert absence_pattern(measure(),"bolt",policy).startswith("Dark")
    cv2.circle(plate,(110,110),32,(185,185,185,255),-1)
    assert absence_pattern(measure(),"bolt",policy) is None
    plate[100:120,100:120,3]=0
    assert not measure()["valid"]


def test_assignment_uses_eligible_candidates_and_merges_head_categories():
    def row(kind, score, eligible=True):
        return {"category":kind,"diameter":40,
                "candidates":[{"score":score,"center":[80,80],"eligible":eligible}]}
    assignments=assign([row("bolt",.02),row("nut",.03),row("washer",.02),
                        row("bolt",.001,False)],gated=True)
    assert assignments[0] is not None and assignments[1] is None
    assert assignments[2] is not None and assignments[3] is None


def test_optional_model_fallback(tmp_path):
    extractor,error=optional_extractor(tmp_path,"hybrid","cpu")
    assert extractor is None and error
    assert optional_extractor(tmp_path,"classical","cpu")== (None,None)


def test_expanded_search_keeps_displaced_hardware_present():
    config=json.loads(Path("config/classical.json").read_text())
    labels=np.zeros((220,220),np.uint8)
    labels[75:115,75:115]=1
    cad=ImageInput(Path("synthetic"),np.zeros((220,220,3),np.uint8),"PNG","BGR","RGB",None)
    item=next(extract_parts("synthetic",[PartDefinition(0,"bolt",1)],labels,cad))
    scene=np.full((220,220,3),75,np.uint8)
    light=np.random.default_rng(40).integers(150,230,size=(40,40),dtype=np.uint8)
    scene[81:121,112:152]=light[:,:,None]
    scene=cv2.GaussianBlur(scene,(3,3),.6)
    ok,encoded=cv2.imencode(".jpg",scene,[cv2.IMWRITE_JPEG_QUALITY,83])
    assert ok
    scene=cv2.imdecode(encoded,cv2.IMREAD_COLOR)
    edges,distance=edge_distance(scene)
    proposal=candidates(item,distance,config)[0]
    assert np.linalg.norm(np.array(proposal["center"])-[132,101])<6
    assert proposal["radius_diameters"]==1.5
    result=evidence(scene,item,proposal,edges,np.zeros(labels.shape,bool))
    assert verdict(result,"bolt",config)[0]=="PRESENT"
