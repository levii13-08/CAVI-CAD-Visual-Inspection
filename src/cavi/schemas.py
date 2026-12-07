"""Input contracts only; detection contracts will follow implemented stages."""
from dataclasses import dataclass
from pathlib import Path

import numpy as np


class InputError(ValueError):
    """An input cannot be interpreted safely; message identifies corrective action."""


@dataclass(frozen=True)
class PartDefinition:
    node_id: int
    name: str
    stencil_value: int


@dataclass(frozen=True)
class InspectionCase:
    name: str
    directory: Path
    cad: Path
    mask: Path
    mapping: Path
    inspections: tuple[Path, ...]
    mapping_key: str
    role_evidence: str
    mask_alias_reason: str | None = None


@dataclass(frozen=True)
class ImageInput:
    path: Path
    pixels: np.ndarray
    format: str
    channel_order: str
    source_mode: str
    storage_bits_per_pixel: int | None

    @property
    def width(self) -> int:
        return int(self.pixels.shape[1])

    @property
    def height(self) -> int:
        return int(self.pixels.shape[0])

    @property
    def channels(self) -> int:
        return 1 if self.pixels.ndim == 2 else int(self.pixels.shape[2])

    @property
    def bits_per_channel(self) -> int:
        return self.pixels.dtype.itemsize * 8

    def metadata(self) -> dict:
        return {"path": str(self.path), "format": self.format,
                "width": self.width, "height": self.height,
                "channels": self.channels, "channel_order": self.channel_order,
                "dtype": str(self.pixels.dtype), "bits_per_channel": self.bits_per_channel,
                "source_mode": self.source_mode,
                "storage_bits_per_pixel": self.storage_bits_per_pixel}


@dataclass(frozen=True)
class PartInstance:
    """One expected identity; disconnected support is not a physical count.

    Boxes use original-image (x0,y0,x1,y1), with exclusive upper bounds.
    Masks are ROI-local uint8 0/255; contours/centroid use original coordinates.
    """
    part_id: str
    part_name: str
    instance_id: str
    mask_value: int
    status: str
    reason: str
    raw_area: int
    raw_bbox: tuple[int, int, int, int] | None
    component_count: int
    supported_component_count: int
    bbox: tuple[int, int, int, int] | None
    area: int
    centroid: tuple[float, float] | None
    contours: tuple
    hierarchy: tuple
    binary_mask: np.ndarray | None
    cad_crop: np.ndarray | None
