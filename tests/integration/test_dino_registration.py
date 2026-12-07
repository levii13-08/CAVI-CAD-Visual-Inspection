import json
import numpy as np
from cavi.config import ProjectConfig
from cavi.data_loader import discover_cases,load_image
from cavi.features import DinoFeatures
from cavi.mask_parser import decode_mask
from cavi.registration_improved import register_improved


def test_real_dino_registration_all_images(project_root):
    extractor=DinoFeatures(project_root)
    count=0
    for case in discover_cases(ProjectConfig.from_root(project_root)):
        cad=load_image(case.cad);labels=decode_mask(load_image(case.mask))
        f=extractor.extract(cad)
        assert f.descriptors.shape[1]==384
        np.testing.assert_allclose(np.linalg.norm(f.descriptors,axis=1),1,atol=1e-5)
        for path in case.inspections:
            result,_=register_improved(cad,load_image(path),labels,extractor)
            json.dumps(result);count+=1
            assert result['dino']['correspondences']>0
            assert not result['presence_inference_allowed']
            assert not result['mapping_reliable']
            assert result['registration_seconds']>0
            assert len(result['dino']['source_points'])==len(result['dino']['quality'])
    assert count==5
