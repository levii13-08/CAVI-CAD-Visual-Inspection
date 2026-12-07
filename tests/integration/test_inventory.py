import json

import cv2
import numpy as np
import pytest

from cavi.config import ProjectConfig
from cavi.data_loader import discover_cases, load_image, load_parts
from cavi.inventory import export_inventory
from cavi.mask_parser import decode_mask
from cavi.schemas import InputError


def test_both_case_inventories(project_root,tmp_path):
    for case in discover_cases(ProjectConfig.from_root(project_root)):
        mask=load_image(case.mask); labels=decode_mask(mask)
        np.testing.assert_array_equal(labels,mask.pixels[:,:,2])
        result=export_inventory(case,tmp_path)
        directory=tmp_path/case.name/result['directory'].split('\\')[-1]
        from pathlib import Path
        directory=Path(result['directory'])
        report=json.loads((directory/'inventory.json').read_text())
        parts=load_parts(case.mapping,case.mapping_key)
        assert len(report['items'])==len(parts)==32
        assert {r['mask_value'] for r in report['items']}=={p.stencil_value for p in parts}
        assert len({r['part_id'] for r in report['items']})==32
        assert report['unmapped_values']==[]
        for row in report['items']:
            raw=cv2.imread(str(directory/row['raw_mask_path']),0)
            np.testing.assert_array_equal(raw,(labels==row['mask_value']).astype(np.uint8)*255)
            assert np.count_nonzero(raw)==row['raw_area']
            if row['bbox']:
                x0,y0,x1,y1=row['bbox']
                assert 0<=x0<x1<=labels.shape[1] and 0<=y0<y1<=labels.shape[0]
                support=cv2.imread(str(directory/row['support_mask_path']),0)
                assert support.shape==(y1-y0,x1-x0)
                assert np.count_nonzero(support)==row['area']>0
                assert np.all(labels[y0:y1,x0:x1][support>0]==row['mask_value'])
            else:
                assert row['area']==0 and not row['roi_usable_as_search_hint']
        assert all(not r['instance_count_verified'] for r in report['items'])
        if case.name == "TestCase1":
            # Visually checked front washer rings, including the smallest visible ring.
            washers = [r for r in report["items"] if r["part_name"].startswith("large_washer")]
            assert len(washers) == 5
            assert all(r["status"] == "SUPPORTED_ROI" and r["area"] > 0 for r in washers)
            smallest = min(washers, key=lambda row: row["area"])
            outline = cv2.imread(str(directory / smallest["support_mask_path"]), 0)
            ys, xs = np.where(outline > 0)
            assert len(xs) == smallest["area"]
            assert len(xs) < .6 * outline.size  # Retains the thin visible ring, not its filled box.


def test_unmapped_empty_export_and_dataset_guard(synthetic_project,tmp_path):
    root,directory,manifest_path,manifest=synthetic_project
    # fixture has BGRA zeros: supply verified opaque red-only mask/CAD.
    a=np.zeros((8,10,4),np.uint8);a[:,:,3]=255;a[2:6,2:6,2]=9
    for name in ['mask source.bin','CAD strange.data']:
        (directory/name).write_bytes(cv2.imencode('.png',a)[1].tobytes())
    (directory/'parts.data').write_text(json.dumps({'mask source.bin':[{'NodeId':0,'Name':'hidden','StencilValue':1}]}))
    case,=discover_cases(ProjectConfig.from_root(root))
    with pytest.raises(InputError,match='outside the dataset'):
        export_inventory(case,directory/'generated')
    result=export_inventory(case,root/'outputs')
    from pathlib import Path
    report=json.loads((Path(result['directory'])/'inventory.json').read_text())
    assert report['unmapped_values']==[9] and report['zero_support_values']==[1]
    assert report['items'][0]['bbox'] is None
