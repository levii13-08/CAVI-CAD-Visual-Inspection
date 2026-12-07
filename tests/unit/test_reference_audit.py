import cv2
import numpy as np
from pathlib import Path

from cavi.mask_parser import extract_parts
from cavi.reference_audit import category, opening_support, raw_metrics
from cavi.schemas import ImageInput, PartDefinition


def test_blended_border_is_uncertain_and_excluded_from_clean_support():
    source = np.zeros((25, 25), np.uint8)
    source[5:20, 5:20] = 2
    blended = cv2.warpAffine(source, np.float32([[1, 0, .5], [0, 1, 0]]),
                             (25, 25), flags=cv2.INTER_LINEAR)
    items = list(extract_parts("fixture", [PartDefinition(0, "surface", 2),
                                         PartDefinition(0, "intermediate", 1)],
                               blended, ImageInput(Path("cad"), blended, "PNG", "GRAY", "L", None)))
    assert items[0].area > 0
    assert items[1].raw_area > 0 and items[1].area == 0
    assert items[1].status == "AMBIGUOUS_SUPPORT"
    assert not opening_support((blended == 1).astype(np.uint8), 3, 5).any()


def test_dispersion_and_ambiguous_name():
    raw = np.array([[1, 0, 0, 0, 1]], np.uint8)
    assert raw_metrics(raw, 10, 30) == {
        "largest_raw_component_px": 1, "raw_centroid": [12., 30.],
        "raw_rms_dispersion_px": 2., "raw_bbox_fill": .4}
    assert category("bolt and nut", {"bolt": "bolt", "nut": "nut"}) == "unknown"
