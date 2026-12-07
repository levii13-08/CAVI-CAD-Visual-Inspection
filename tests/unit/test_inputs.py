import json
import struct

import cv2
import numpy as np
import pytest
from PIL import Image

from cavi.cli import main
from cavi.config import ProjectConfig
from cavi.data_loader import discover_cases, load_image, load_parts, read_json, validate_case
from cavi.schemas import InputError


@pytest.mark.parametrize("suffix,shape,dtype", [
    (".png", (9, 11), np.uint8), (".png", (9, 11, 3), np.uint8),
    (".png", (9, 11, 4), np.uint8), (".png", (9, 11), np.uint16),
    (".png", (9, 11, 3), np.uint16), (".bmp", (9, 11, 3), np.uint8),
    (".tiff", (9, 11), np.uint16)])
def test_lossless_formats(tmp_path, suffix, shape, dtype):
    rng = np.random.default_rng(17)
    source = rng.integers(0, np.iinfo(dtype).max + 1, size=shape, dtype=dtype)
    path = tmp_path / "unusual Ω name.input"
    ok, encoded = cv2.imencode(suffix, source)
    assert ok
    path.write_bytes(encoded.tobytes())
    image = load_image(path)
    np.testing.assert_array_equal(image.pixels, source)
    assert (image.height, image.width) == shape[:2]
    assert image.bits_per_channel == np.dtype(dtype).itemsize * 8
    assert not image.pixels.flags.writeable


@pytest.mark.parametrize("top_down", [False, True])
def test_bmp_reserved_byte_is_preserved(tmp_path, top_down):
    pixels = np.arange(3 * 5 * 4, dtype=np.uint8).reshape(3, 5, 4)
    height = -3 if top_down else 3
    raw = (pixels if top_down else pixels[::-1]).tobytes()
    header = b"BM" + struct.pack("<IHHI", 54 + len(raw), 0, 0, 54)
    dib = struct.pack("<IiiHHIIiiII", 40, 5, height, 1, 32, 0, len(raw), 0, 0, 0, 0)
    path = tmp_path / "mask.bmp"
    path.write_bytes(header + dib + raw)
    image = load_image(path)
    assert image.channel_order == "BGRX"
    assert image.storage_bits_per_pixel == 32
    np.testing.assert_array_equal(image.pixels, pixels)


def test_jpeg_supported_without_claiming_lossless_encoding(tmp_path):
    ok, encoded = cv2.imencode(".jpg", np.full((7, 13, 3), 50, np.uint8))
    assert ok
    path = tmp_path / "photo.bin"
    path.write_bytes(encoded.tobytes())
    image = load_image(path)
    assert (image.format, image.width, image.height, image.channels) == ("JPEG", 13, 7, 3)


@pytest.mark.parametrize("kind", ["missing", "corrupt", "palette", "multiframe"])
def test_reject_unsupported_images(tmp_path, kind):
    path = tmp_path / "bad.input"
    if kind == "corrupt":
        path.write_bytes(b"not an image")
    elif kind == "palette":
        Image.new("P", (3, 4)).save(path, format="PNG")
    elif kind == "multiframe":
        Image.new("RGB", (3, 4)).save(path, format="TIFF", save_all=True,
                                       append_images=[Image.new("RGB", (3, 4))])
    with pytest.raises(InputError, match="unsupported|Cannot load|multiple frames"):
        load_image(path)


@pytest.mark.parametrize("body", ["{", '{"a":1,"a":2}', '[]', '{"mask":[]}',
    '{"wrong":[]}', '{"mask":[{}]}',
    '{"mask":[{"NodeId":true,"Name":"x","StencilValue":1}]}',
    '{"mask":[{"NodeId":0,"Name":" ","StencilValue":1}]}',
    '{"mask":[{"NodeId":0,"Name":"x","StencilValue":0}]}'])
def test_bad_json_schema(tmp_path, body):
    path = tmp_path / "mapping.json"
    path.write_text(body, encoding="utf-8")
    with pytest.raises(InputError):
        load_parts(path, "mask")


@pytest.mark.parametrize("field", ["StencilValue"])
def test_duplicate_part_identifiers(tmp_path, field):
    rows = [{"NodeId": 0, "Name": "a", "StencilValue": 1},
            {"NodeId": 0, "Name": "b", "StencilValue": 2}]
    rows[1][field] = rows[0][field]
    path = tmp_path / "parts.json"
    path.write_text(json.dumps({"mask": rows}))
    with pytest.raises(InputError, match="duplicate"):
        load_parts(path, "mask")


def test_unusual_names_and_root_independence(synthetic_project, monkeypatch, tmp_path):
    root, directory, _, _ = synthetic_project
    monkeypatch.chdir(tmp_path.parent)
    case, = discover_cases(ProjectConfig.from_root(root))
    result = validate_case(case)
    assert case.name == "Case Ω"
    assert result["part_count"] == 1
    assert load_parts(case.mapping, case.mapping_key)[0].name == "part α"
    assert all(im["width"] == 10 for im in result["images"])


@pytest.mark.parametrize("change,match", [
    ("missing", "Missing input"), ("duplicate", "duplicate file"),
    ("extra", "unassigned files"), ("alias", "mask_alias_reason"),
    ("escape", "escapes case"), ("manifest_missing", "Cannot parse JSON"),
    ("version", "version 1"), ("empty", "nonempty list")])
def test_manifest_failures(synthetic_project, change, match):
    root, directory, manifest_path, data = synthetic_project
    if change == "missing":
        data["cad"] = "missing.png"
    elif change == "duplicate":
        data["inspections"] *= 2
    elif change == "extra":
        (directory / "unexpected.png").write_bytes(b"x")
    elif change == "alias":
        data["mapping_key"] = "old-mask.bmp"
    elif change == "escape":
        data["cad"] = "../outside.png"
    elif change == "version":
        data["version"] = True
    elif change == "empty":
        data["inspections"] = []
    manifest_path.write_text(json.dumps(data))
    if change == "manifest_missing":
        manifest_path.unlink()
    with pytest.raises(InputError, match=match):
        discover_cases(ProjectConfig.from_root(root))


def test_dimension_policy(synthetic_project):
    root, directory, _, _ = synthetic_project
    case, = discover_cases(ProjectConfig.from_root(root))
    _, encoded = cv2.imencode(".png", np.zeros((12, 15, 3), np.uint8))
    case.inspections[0].write_bytes(encoded.tobytes())
    assert validate_case(case)["images"][-1]["height"] == 12
    case.mask.write_bytes(encoded.tobytes())
    with pytest.raises(InputError, match="dimensions differ"):
        validate_case(case)


def test_cli_success_and_actionable_failure(synthetic_project, capsys):
    root, directory, _, _ = synthetic_project
    assert main(["validate", "--root", str(root)]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["status"] == "VALID_INPUTS"
    logs = list((root / "logs").glob("*.log"))
    assert len(logs) == 1
    assert "Loaded image" in logs[0].read_text()
    (directory / "real photo.weird").unlink()
    assert main(["validate", "--root", str(root)]) == 2
    assert "Missing input file" in capsys.readouterr().err


def test_empty_dataset_and_missing_root(tmp_path):
    (tmp_path / "dataset").mkdir()
    with pytest.raises(InputError, match="No case folders"):
        discover_cases(ProjectConfig.from_root(tmp_path))
    with pytest.raises(InputError, match="root does not exist"):
        ProjectConfig.from_root(tmp_path / "missing")
