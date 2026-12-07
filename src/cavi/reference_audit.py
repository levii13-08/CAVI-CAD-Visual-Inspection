"""Phase 3.2 reference inventory diagnostics and photo relationship audit."""
import argparse
import csv
import hashlib
import json
import math
import re
from pathlib import Path

import cv2
import numpy as np

from .config import ProjectConfig
from .data_loader import discover_cases, load_image
from .inventory import _save, export_inventory
from .mask_parser import decode_mask


def opening_support(raw: np.ndarray, kernel: int, minimum_area: int) -> np.ndarray:
    """Apply the peer recipe to a single label, with explicit zero padding."""
    element = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (kernel, kernel))
    opened = cv2.morphologyEx(raw, cv2.MORPH_OPEN, element,
                             borderType=cv2.BORDER_CONSTANT, borderValue=0)
    _, components, stats, _ = cv2.connectedComponentsWithStats(opened, connectivity=8)
    keep = stats[:, cv2.CC_STAT_AREA] >= minimum_area
    keep[0] = False
    return keep[components].astype(np.uint8)


def raw_metrics(raw: np.ndarray, x0: int, y0: int) -> dict:
    _, _, stats, _ = cv2.connectedComponentsWithStats(raw, connectivity=8)
    moments = cv2.moments(raw, binaryImage=True)
    area = moments["m00"]
    return {
        "largest_raw_component_px": int(stats[1:, cv2.CC_STAT_AREA].max()),
        "raw_centroid": [x0 + moments["m10"] / area, y0 + moments["m01"] / area],
        "raw_rms_dispersion_px": math.sqrt((moments["mu20"] + moments["mu02"]) / area),
        "raw_bbox_fill": area / raw.size,
    }


def category(name: str, patterns: dict) -> str:
    matches = [kind for kind, pattern in patterns.items() if re.search(pattern, name, re.I)]
    return matches[0] if len(matches) == 1 else "unknown"


def photo_relationship(base, photo) -> dict:
    if base.pixels.shape != photo.pixels.shape:
        return {"same_grid": False}
    changed = np.any(base.pixels != photo.pixels, axis=2)
    x, y, width, height = cv2.boundingRect(changed.astype(np.uint8))
    return {"same_grid": True, "changed_pixels": int(changed.sum()),
            "identical_fraction": float(1 - changed.mean()),
            "changed_bbox": [x, y, x + width, y + height] if width else None}


def audit_case(case, output_root: Path, rules: dict) -> Path:
    directory = Path(export_inventory(case, output_root)["directory"])
    report = json.loads((directory / "inventory.json").read_text(encoding="utf-8"))
    cad = load_image(case.cad)
    mask = load_image(case.mask)
    mask_metadata = mask.metadata()
    labels = decode_mask(mask)
    del mask
    working = cad.pixels[:, :, :3].copy()
    kernel = max(1, round(.0016 * cad.width))
    kernel += kernel % 2 == 0
    minimum = math.ceil(.000025 * labels.size)
    rendered_area = int(np.count_nonzero(labels))
    for row in report["items"]:
        area = row["area"]
        row.update(category=category(row["part_name"], rules["name_patterns"]),
                   category_basis="name hint only",
                   structural_anchor_candidate=(row["status"] == "SUPPORTED_ROI"
                       and area >= rules["anchor_min_rendered_fraction"] * rendered_area),
                   equivalent_diameter_px=math.sqrt(4 * area / math.pi) if area else None,
                   physical_visibility="UNASSESSED", opening_area=0,
                   largest_raw_component_px=0, raw_centroid=None,
                   raw_rms_dispersion_px=None, raw_bbox_fill=None)
        if row["raw_bbox"] is not None:
            x0, y0, x1, y1 = row["raw_bbox"]
            raw = (labels[y0:y1, x0:x1] == row["mask_value"]).astype(np.uint8)
            row.update(raw_metrics(raw, x0, y0))
            cleaned = opening_support(raw, kernel, minimum)
            row["opening_area"] = int(cleaned.sum())
            view = working[y0:y1, x0:x1]
            selected = cleaned != 0
            hue = np.array([(row["mask_value"] * k) % 220 + 35 for k in (97, 53, 137)])
            view[selected] = .55 * view[selected] + .45 * hue
        row["opening_removed_px"] = row["raw_area"] - row["opening_area"]
    _save(directory / "opening_overlay.png", working)
    base = load_image(case.inspections[0])
    photos = []
    for path in case.inspections:
        photo = base if path == base.path else load_image(path)
        photos.append({**photo.metadata(), **photo_relationship(base, photo),
                       "sha256": hashlib.sha256(path.read_bytes()).hexdigest()})
    report.update(cad=cad.metadata(), mask=mask_metadata, photos=photos,
                  photo_comparison_base=str(base.path), known_good_reference=None,
                  opening_policy={"kernel_px": kernel, "minimum_area_px": minimum},
                  prior_policy="Consider identity on equal grids and existing original-coordinate CAD-to-photo hypotheses as broad seeds. Require local evidence. Absence projection is unverified.")
    (directory / "reference_audit.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    fields = ["mask_value", "part_name", "instance_id", "category", "structural_anchor_candidate",
              "status", "physical_visibility", "raw_area", "component_count", "raw_bbox",
              "largest_raw_component_px", "raw_rms_dispersion_px", "raw_bbox_fill",
              "area", "bbox", "centroid", "equivalent_diameter_px", "opening_area",
              "discarded_from_support_pixels", "opening_removed_px"]
    with (directory / "reference_table.csv").open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(report["items"])
    return directory


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path("."))
    config = ProjectConfig.from_root(parser.parse_args().root)
    rules = json.loads((config.root / "config/reference_categories.json").read_text())
    for case in discover_cases(config):
        print(audit_case(case, config.root / "outputs/diagnostics/reference32", rules), flush=True)


if __name__ == "__main__":
    main()
