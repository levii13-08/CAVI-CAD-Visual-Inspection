import json
from pathlib import Path
import hashlib

from cavi.config import ProjectConfig
from cavi.data_loader import discover_cases
from cavi.registration_diagnostics import export_registration


def test_every_real_image_has_registration_or_fallback(project_root,tmp_path):
    cases=discover_cases(ProjectConfig.from_root(project_root))
    count=0
    for case in cases:
        result=export_registration(case,tmp_path)
        for item in result['images']:
            count+=1
            directory=Path(item['directory'])
            report=json.loads((directory/'registration.json').read_text())
            assert report['status'] in {'ACCEPTED_STRUCTURAL','FALLBACK_SEARCH','FAILED'}
            assert len(report['parts'])==32
            assert not report['presence_inference_allowed']
            assert all(p['presence_status']=='NOT_EVALUATED' for p in report['parts'])
            assert all(not p['projection_reliable_for_absence'] for p in report['parts'])
            if not report['mapping_reliable']:
                assert report['status']!='ACCEPTED_STRUCTURAL'
            for name in ['before_unregistered.png','after_hypothesis.png','structural_anchors.png','real_edges.png']:
                assert (directory/name).is_file()
    assert count==5
    baseline=json.loads((project_root/'docs/phase1_dataset_integrity.json').read_text())
    for name,record in baseline['files'].items():
        p=project_root/name
        assert hashlib.sha256(p.read_bytes()).hexdigest()==record['sha256']
        assert p.stat().st_size==record['size'] and str(p.stat().st_mtime_ns)==record['mtime_ns']
