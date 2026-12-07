"""Conservative stencil inventory: preserve raw evidence, never infer absences."""
from dataclasses import dataclass
import hashlib

import cv2
import numpy as np

from .schemas import ImageInput, InputError, PartInstance


@dataclass(frozen=True)
class MaskPolicy:
    # Uncalibrated diagnostic defaults, not presence/absence thresholds.
    min_component_area: int = 64
    min_core_area: int = 9

    def __post_init__(self):
        if any(type(v) is not int or v < 1 for v in (self.min_component_area, self.min_core_area)):
            raise InputError("Mask policy areas must be positive integers")


def decode_mask(image: ImageInput) -> np.ndarray:
    """Verified convention: uint8 red-only BGR/BGRX with opaque stored byte.

    Unknown encodings are rejected rather than guessing grayscale/color semantics.
    """
    a = image.pixels
    if a.dtype != np.uint8 or image.channel_order not in {"BGR", "BGRX", "BGRA"}:
        raise InputError(f"{image.path}: mask requires verified uint8 red-only encoding")
    if np.any(a[:, :, :2]) or (a.shape[2] == 4 and np.any(a[:, :, 3] != 255)):
        raise InputError(f"{image.path}: mask has nonzero blue/green or nonopaque fourth byte; encoding unverified")
    labels = a[:, :, 2].copy()
    labels.flags.writeable = False
    return labels


def _bbox(binary):
    x, y, width, height = cv2.boundingRect(binary)
    return (x, y, x+width, y+height) if width else None


def extract_parts(case_id, parts, labels, cad: ImageInput, policy=MaskPolicy()):
    """Yield each JSON identity including empty or unusable support.

    A component is diagnostic support only if large enough AND it contains a
    3x3 eroded core. All qualifying pieces remain grouped. Several substantial
    pieces are ambiguous, not automatically multiple physical instances.
    Raw labels remain authoritative evidence and are never rewritten.
    """
    if labels.dtype != np.uint8 or labels.ndim != 2:
        raise InputError("Decoded labels must be a two-dimensional uint8 image")
    if labels.shape != cad.pixels.shape[:2]:
        raise InputError("CAD/mask dimensions differ; no implicit coordinate transformation")
    values = [p.stencil_value for p in parts]
    if len(values) != len(set(values)) or any(v < 1 or v > 255 for v in values):
        raise InputError("Mask values must be unique integers in the verified encoding range 1..255")
    for part in parts:
        raw = (labels == part.stencil_value).astype(np.uint8)
        raw_bbox = _bbox(raw)
        ox, oy = (raw_bbox[:2] if raw_bbox else (0, 0))
        if raw_bbox:
            raw = np.ascontiguousarray(raw[oy:raw_bbox[3], ox:raw_bbox[2]])
        else:
            raw = np.zeros((1,1), np.uint8)
        raw_area = cv2.countNonZero(raw)
        count, components, stats, _ = cv2.connectedComponentsWithStats(raw, connectivity=8)
        core = cv2.erode(raw, np.ones((3, 3), np.uint8), borderType=cv2.BORDER_CONSTANT, borderValue=0)
        core_counts = np.bincount(components[core != 0], minlength=count)
        keep = [i for i in range(1, count) if stats[i, cv2.CC_STAT_AREA] >= policy.min_component_area
                and core_counts[i] >= policy.min_core_area]
        selected_components = np.zeros(count,np.uint8)
        selected_components[keep] = 1
        support = selected_components[components] if keep else np.zeros_like(raw)
        local_box = _bbox(support)
        box = None if local_box is None else tuple(v+(ox if i%2==0 else oy)
                                                   for i,v in enumerate(local_box))
        if not raw_area:
            status, reason = "NO_RENDERED_SUPPORT", "No stencil pixels: hidden, not rendered, or export issue; not physical absence."
        elif not keep:
            status, reason = "AMBIGUOUS_SUPPORT", "Only small/thin fragments; interpolation artifacts or genuinely tiny geometry cannot be distinguished."
        elif len(keep) > 1:
            status, reason = "AMBIGUOUS_MULTIREGION", "Several substantial regions share one label; pieces versus physical instances unresolved."
        else:
            status, reason = "SUPPORTED_ROI", "One substantial connected region has interior support; semantic identity still relies on the supplied mapping."
        contours, hierarchy, centroid, crop, binary = (), (), None, None, None
        area = int(support.sum())
        if box:
            x0, y0, x1, y1 = box
            binary = support[y0-oy:y1-oy, x0-ox:x1-ox] * 255
            crop = cad.pixels[y0:y1, x0:x1].copy()
            cs, hs = cv2.findContours(binary, cv2.RETR_TREE, cv2.CHAIN_APPROX_SIMPLE, offset=(x0, y0))
            contours = tuple(tuple(tuple(int(v) for v in point) for point in c[:, 0, :]) for c in cs)
            hierarchy = tuple(tuple(int(v) for v in h) for h in hs[0]) if hs is not None else ()
            moments = cv2.moments(support, binaryImage=True)
            centroid = (ox+moments['m10'] / area, oy+moments['m01'] / area)
            binary.flags.writeable = crop.flags.writeable = False
        identity = hashlib.sha256(f"{case_id}\0{part.stencil_value}".encode()).hexdigest()[:20]
        yield PartInstance(identity, part.name, identity + ":expected-1", part.stencil_value,
                           status, reason, raw_area, raw_bbox, count - 1, len(keep), box,
                           area, centroid, contours, hierarchy, binary, crop)
