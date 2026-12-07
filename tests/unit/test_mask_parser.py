import json
from pathlib import Path

import numpy as np
import pytest

from cavi.data_loader import load_parts
from cavi.mask_parser import MaskPolicy, decode_mask, extract_parts
from cavi.schemas import ImageInput, InputError, PartDefinition


def image(a, order='BGRX'):
    return ImageInput(Path('synthetic'), a, 'BMP', order, 'RGB', 32)


def encoded(labels):
    a = np.zeros((*labels.shape, 4), np.uint8)
    a[:,:,2], a[:,:,3] = labels, 255
    return image(a)


def test_red_decode_and_rejection():
    labels = np.array([[0,1,32,255]], np.uint8)
    np.testing.assert_array_equal(decode_mask(encoded(labels)), labels)
    for channel in [0,1,3]:
        bad = encoded(labels)
        bad.pixels[0,0,channel] = 17
        with pytest.raises(InputError, match='encoding unverified'):
            decode_mask(bad)
    with pytest.raises(InputError, match='requires verified'):
        decode_mask(image(labels, 'GRAY'))


def test_geometry_holes_noise_and_same_names(tmp_path):
    labels = np.zeros((60,70), np.uint8)
    labels[10:30,15:35] = 1
    labels[16:24,21:29] = 0  # genuine hole must survive; contour hierarchy retained
    labels[0,0] = 1  # noise should not enlarge usable ROI
    labels[35:50,40:55] = 2
    parts = (PartDefinition(0,'bolt',1), PartDefinition(0,'bolt',2), PartDefinition(0,'hidden',3))
    items = list(extract_parts('case', parts, labels, encoded(labels)))
    a,b,c = items
    assert a.bbox == (15,10,35,30) and a.raw_bbox == (0,0,35,30)
    assert a.area == 336 and a.raw_area == 337
    assert a.centroid == (24.5,19.5)
    assert len(a.contours) == 2 and any(h[3] >= 0 for h in a.hierarchy)
    assert not a.binary_mask[9,9] and a.binary_mask.shape == (20,20)
    assert a.cad_crop.shape == (20,20,4)
    assert a.part_id != b.part_id and a.instance_id != b.instance_id
    assert c.status == 'NO_RENDERED_SUPPORT' and c.bbox is None and c.raw_area == 0
    reordered = list(extract_parts('case', tuple(reversed(parts)), labels, encoded(labels)))
    assert {i.mask_value:i.part_id for i in items} == {i.mask_value:i.part_id for i in reordered}
    path = tmp_path/'parts.json'
    path.write_text(json.dumps({'mask':[{'NodeId':0,'Name':'bolt','StencilValue':i} for i in [1,2]]}))
    assert len(load_parts(path,'mask')) == 2


def test_disconnected_regions_are_not_invented_instances():
    labels = np.zeros((50,70),np.uint8)
    labels[5:20,5:20] = labels[30:45,40:55] = 1
    items = list(extract_parts('x',[PartDefinition(0,'shared',1)],labels,encoded(labels)))
    assert len(items) == 1
    assert items[0].status == 'AMBIGUOUS_MULTIREGION'
    assert items[0].supported_component_count == 2
    assert items[0].area == 450


def test_thin_fragment_ambiguity_and_policy_sensitivity():
    labels = np.zeros((20,30),np.uint8); labels[4,2:25]=1; labels[8:13,8:13]=2
    parts = [PartDefinition(0,'thin',1),PartDefinition(0,'tiny',2)]
    strict=list(extract_parts('x',parts,labels,encoded(labels)))
    relaxed=list(extract_parts('x',parts,labels,encoded(labels),MaskPolicy(9,1)))
    assert all(i.status=='AMBIGUOUS_SUPPORT' for i in strict)
    assert relaxed[0].status=='AMBIGUOUS_SUPPORT' and relaxed[1].status=='SUPPORTED_ROI'
    assert strict[1].raw_area == relaxed[1].raw_area == 25


def test_unsafe_geometry_and_values_rejected():
    labels=np.zeros((8,8),np.uint8)
    with pytest.raises(InputError,match='dimensions differ'):
        list(extract_parts('x',[],labels,encoded(labels[:4])))
    with pytest.raises(InputError,match='range'):
        list(extract_parts('x',[PartDefinition(0,'x',256)],labels,encoded(labels)))
    with pytest.raises(InputError,match='positive integers'):
        MaskPolicy(0,1)
