import json
from pathlib import Path

import cv2
import numpy as np
import pytest


@pytest.fixture
def synthetic_project(tmp_path):
    case = tmp_path / "dataset" / "Case Ω"
    case.mkdir(parents=True)
    manifests = tmp_path / "config" / "cases"
    manifests.mkdir(parents=True)
    # Deliberately misleading extensions: decode by bytes, not suffix.
    for name in ["CAD strange.data", "mask source.bin", "real photo.weird"]:
        ok, encoded = cv2.imencode(".png", np.zeros((8, 10, 4), dtype=np.uint8))
        assert ok
        (case / name).write_bytes(encoded.tobytes())
    (case / "parts.data").write_text(json.dumps({"mask source.bin": [
        {"NodeId": 0, "Name": "part α", "StencilValue": 999}]}), encoding="utf-8")
    manifest = {"version": 1, "case": case.name, "cad": "CAD strange.data",
                "mask": "mask source.bin", "mapping": "parts.data",
                "inspections": ["real photo.weird"], "mapping_key": "mask source.bin",
                "role_evidence": "Synthetic fixture"}
    manifest_path = manifests / f"{case.name}.json"
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    return tmp_path, case, manifest_path, manifest


@pytest.fixture
def project_root():
    return Path(__file__).resolve().parents[1]
