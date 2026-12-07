import hashlib
import struct

import numpy as np
from PIL import Image

from cavi.config import ProjectConfig
from cavi.data_loader import discover_cases, load_image, load_parts, validate_case


def snapshot(root):
    return {str(p.relative_to(root)): (hashlib.sha256(p.read_bytes()).hexdigest(),
                                      p.stat().st_size, p.stat().st_mtime_ns)
            for p in root.rglob("*") if p.is_file()}


def test_real_inputs_discovery_loading_and_immutability(project_root):
    config = ProjectConfig.from_root(project_root)
    before = snapshot(config.dataset)
    cases = discover_cases(config)
    assert [c.name for c in cases] == ["TestCase1", "TestCase2"]
    assert [len(c.inspections) for c in cases] == [4, 1]
    expected_images = {p.resolve() for p in config.dataset.rglob("*") if p.suffix in {".png", ".bmp"}}
    actual_images = {p for c in cases for p in (c.cad, c.mask, *c.inspections)}
    assert expected_images == actual_images
    for case in cases:
        assert len(load_parts(case.mapping, case.mapping_key)) == 32
        result = validate_case(case)
        assert len(result["images"]) == 2 + len(case.inspections)
        for path in (case.cad, case.mask, *case.inspections):
            image = load_image(path)
            if path.suffix == ".png":
                with Image.open(path) as source:
                    expected = np.asarray(source)
                assert image.channel_order == "BGRA"
                np.testing.assert_array_equal(image.pixels, expected[:, :, [2, 1, 0, 3]])
            else:
                raw = path.read_bytes()
                offset = struct.unpack_from("<I", raw, 10)[0]
                expected = np.frombuffer(raw, np.uint8, offset=offset).reshape(image.height, image.width, 4)[::-1]
                assert image.channel_order == "BGRX"
                np.testing.assert_array_equal(image.pixels, expected)
            del image, expected
    assert cases[1].mapping_key == "0000_00.bmp"
    assert cases[1].mask.name == "Mask_00_00.bmp"
    assert cases[1].mask_alias_reason
    assert snapshot(config.dataset) == before
