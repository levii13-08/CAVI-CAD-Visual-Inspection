"""Explicit role discovery and unchanged pixel loading; no mask interpretation."""
import io
import json
import logging
import struct
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, UnidentifiedImageError

from .config import ProjectConfig
from .schemas import ImageInput, InputError, InspectionCase, PartDefinition

LOG = logging.getLogger("cavi")


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise InputError(f"Duplicate JSON key: {key!r}")
        result[key] = value
    return result


def read_json(path: Path):
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=_unique_object)
    except (OSError, UnicodeError, ValueError) as exc:
        raise InputError(f"Cannot parse JSON {path}: {exc}") from exc


def load_parts(path: Path, mapping_key: str) -> tuple[PartDefinition, ...]:
    data = read_json(path)
    if not isinstance(data, dict) or set(data) != {mapping_key}:
        raise InputError(f"{path}: expected exactly mapping key {mapping_key!r}; check manifest")
    rows = data[mapping_key]
    if not isinstance(rows, list) or not rows:
        raise InputError(f"{path}: mapping must contain a nonempty list")
    parts, values = [], set()
    for index, row in enumerate(rows):
        prefix = f"{path}: entry {index}"
        if not isinstance(row, dict) or set(row) != {"NodeId", "Name", "StencilValue"}:
            raise InputError(f"{prefix}: require NodeId, Name, StencilValue only")
        node, name, value = row["NodeId"], row["Name"], row["StencilValue"]
        if type(node) is not int or node < 0 or type(value) is not int or value <= 0:
            raise InputError(f"{prefix}: NodeId must be nonnegative integer; StencilValue positive integer")
        if not isinstance(name, str) or not name.strip():
            raise InputError(f"{prefix}: Name must be a nonempty string")
        if value in values:
            raise InputError(f"{prefix}: duplicate StencilValue; identity must be unique")
        values.add(value)
        parts.append(PartDefinition(node, name, value))
    return tuple(parts)


def _input_path(directory: Path, value) -> Path:
    if not isinstance(value, str) or not value:
        raise InputError(f"{directory}: file path must be a nonempty string")
    path = (directory / value).resolve()
    if not path.is_relative_to(directory.resolve()):
        raise InputError(f"Input path escapes case directory: {value}")
    if not path.is_file():
        raise InputError(f"Missing input file: {path}; correct the manifest or supply the original input")
    return path


def discover_cases(config: ProjectConfig) -> tuple[InspectionCase, ...]:
    if not config.dataset.is_dir():
        raise InputError(f"Missing dataset directory: {config.dataset}")
    folders = sorted(p for p in config.dataset.iterdir() if p.is_dir())
    if not folders:
        raise InputError(f"No case folders found in {config.dataset}")
    cases = []
    for directory in folders:
        manifest = config.manifests / f"{directory.name}.json"
        data = read_json(manifest)
        required = {"version", "case", "cad", "mask", "mapping", "inspections", "mapping_key", "role_evidence"}
        if not isinstance(data, dict) or not required <= data.keys() or data.keys() - required - {"mask_alias_reason"}:
            raise InputError(f"{manifest}: unsupported manifest fields; required: {sorted(required)}")
        if type(data["version"]) is not int or data["version"] != 1 or data["case"] != directory.name:
            raise InputError(f"{manifest}: require version 1 and matching case name")
        for key in ["mapping_key", "role_evidence"]:
            if not isinstance(data[key], str) or not data[key].strip():
                raise InputError(f"{manifest}: {key} must be a nonempty string")
        if not isinstance(data["inspections"], list) or not data["inspections"]:
            raise InputError(f"{manifest}: inspections must be a nonempty list")
        paths = [_input_path(directory, data[k]) for k in ["cad", "mask", "mapping"]]
        inspections = tuple(_input_path(directory, p) for p in data["inspections"])
        all_paths = paths + list(inspections)
        if len(set(all_paths)) != len(all_paths):
            raise InputError(f"{manifest}: duplicate file assigned to input roles")
        reason = data.get("mask_alias_reason")
        if reason is not None and (not isinstance(reason, str) or not reason.strip()):
            raise InputError(f"{manifest}: mask_alias_reason must be a nonempty string")
        if data["mapping_key"] != paths[1].name and not reason:
            raise InputError(f"{manifest}: mapping key differs from mask filename; provide mask_alias_reason")
        extra = set(p.resolve() for p in directory.rglob("*") if p.is_file()) - set(all_paths)
        if extra:
            raise InputError(f"{manifest}: unassigned files: {sorted(str(p) for p in extra)}; review roles explicitly")
        case = InspectionCase(directory.name, directory.resolve(), *paths, inspections,
                              data["mapping_key"], data["role_evidence"], reason)
        LOG.info("Discovered case %s with %d inspections", case.name, len(inspections))
        if reason:
            LOG.warning("%s mapping alias %s -> %s: %s", case.name, case.mapping_key, case.mask.name, reason)
        cases.append(case)
    return tuple(cases)


def load_image(path: Path) -> ImageInput:
    """Decode by contents, preserving depth/order and the BMP reserved fourth byte.

    No resizing, EXIF rotation, alpha compositing, grayscale conversion, or label
    decoding occurs. BGRX denotes storage padding, not declared transparency.
    """
    path = Path(path)
    try:
        raw = path.read_bytes()
        with Image.open(io.BytesIO(raw)) as source:
            fmt, mode = source.format, source.mode
            size = source.size
            source_depth = None
            if getattr(source, "n_frames", 1) != 1:
                raise InputError(f"{path}: multiple frames unsupported; select an explicit single-frame input")
            if fmt not in {"PNG", "BMP", "JPEG", "TIFF"} or mode in {"P", "1", "CMYK", "LA"}:
                raise InputError(f"{path}: unsupported format/mode {fmt}/{mode}; no implicit conversion allowed")
            if fmt == "PNG":
                source_depth = raw[24]
            elif fmt == "JPEG":
                source_depth = 8
            elif fmt == "TIFF":
                depths = source.tag_v2.get(258, (1,))
                depths = (depths,) if isinstance(depths, int) else depths
                sample_format = source.tag_v2.get(339, (1,))
                sample_format = (sample_format,) if isinstance(sample_format, int) else sample_format
                if len(set(depths)) != 1 or any(v != 1 for v in sample_format):
                    raise InputError(f"{path}: unsupported TIFF sample type/depth")
                source_depth = depths[0]
            if source_depth is not None and source_depth not in {8, 16}:
                raise InputError(f"{path}: unsupported sample depth {source_depth}")
        pixels = cv2.imdecode(np.frombuffer(raw, dtype=np.uint8), cv2.IMREAD_UNCHANGED)
        if pixels is None:
            raise InputError(f"{path}: OpenCV could not decode image contents")
        storage_bits = None
        order = "GRAY" if pixels.ndim == 2 else {3: "BGR", 4: "BGRA"}.get(pixels.shape[2])
        if fmt == "BMP":
            storage_bits = struct.unpack_from("<H", raw, 28)[0]
            compression = struct.unpack_from("<I", raw, 30)[0]
            if storage_bits == 32 and compression == 0:
                offset = struct.unpack_from("<I", raw, 10)[0]
                width, height = struct.unpack_from("<ii", raw, 18)
                if width <= 0 or height == 0 or (width, abs(height)) != size:
                    raise InputError(f"{path}: inconsistent BMP dimensions")
                stored = np.frombuffer(raw, dtype=np.uint8, count=width * abs(height) * 4,
                                       offset=offset).reshape(abs(height), width, 4)
                pixels = (stored[::-1] if height > 0 else stored).copy()
                order = "BGRX"
            elif storage_bits not in {24, 32}:
                raise InputError(f"{path}: unsupported BMP storage depth {storage_bits}; no palette expansion allowed")
            elif storage_bits == 32:
                raise InputError(f"{path}: unsupported 32-bit BMP compression {compression}; fourth-byte semantics unknown")
        if order is None or pixels.dtype not in (np.uint8, np.uint16):
            raise InputError(f"{path}: unsupported decoded shape/depth {pixels.shape}/{pixels.dtype}")
        if (pixels.shape[1], pixels.shape[0]) != size:
            raise InputError(f"{path}: decoder/header dimensions disagree")
        if source_depth is not None and pixels.dtype.itemsize * 8 != source_depth:
            raise InputError(f"{path}: decoder changed source depth {source_depth} to {pixels.dtype}")
        pixels.flags.writeable = False
        result = ImageInput(path.resolve(), pixels, fmt, order, mode, storage_bits)
        LOG.info("Loaded image %s: %s %s %s", path, pixels.shape, pixels.dtype, order)
        return result
    except (OSError, ValueError, struct.error, UnidentifiedImageError, cv2.error) as exc:
        if isinstance(exc, InputError):
            raise
        raise InputError(f"Cannot load image {path}: {exc}") from exc


def validate_case(case: InspectionCase) -> dict:
    """Validate sequentially to bound memory; return metadata, not image tensors."""
    parts = load_parts(case.mapping, case.mapping_key)
    images = []
    reference_size = None
    for role, path in [("cad", case.cad), ("mask", case.mask)] + [("inspection", p) for p in case.inspections]:
        image = load_image(path)
        size = (image.width, image.height)
        if role == "cad":
            reference_size = size
        if role == "mask" and size != reference_size:
            raise InputError(f"{case.name}: CAD/mask dimensions differ: {reference_size} vs {size}")
        images.append({"role": role, **image.metadata()})
        del image
    return {"case": case.name, "part_count": len(parts), "mapping_key": case.mapping_key,
            "mask_alias_reason": case.mask_alias_reason, "images": images}
