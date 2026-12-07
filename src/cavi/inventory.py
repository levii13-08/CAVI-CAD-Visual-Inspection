"""Phase 2 reference diagnostics, separate from eventual inspection reports."""
from dataclasses import asdict
from datetime import datetime, timezone
import hashlib
import json
import logging
from pathlib import Path
from uuid import uuid4

import cv2
import numpy as np

from .data_loader import load_image, load_parts
from .mask_parser import MaskPolicy, decode_mask, extract_parts
from .schemas import InputError


def _save(path, pixels):
    ok, encoded = cv2.imencode(".png", pixels)
    if not ok:
        raise InputError(f"Could not encode diagnostic {path}")
    path.write_bytes(encoded.tobytes())


def export_inventory(case, output_root: Path, policy=MaskPolicy()):
    # Do not allow diagnostics to target original inputs, even through a symlink.
    output_root = output_root.resolve()
    dataset_root = case.directory.parent.resolve()
    if output_root.is_relative_to(dataset_root):
        raise InputError("Diagnostic output must be outside the dataset")
    cad, mask = load_image(case.cad), load_image(case.mask)
    labels = decode_mask(mask)
    del mask
    parts = load_parts(case.mapping, case.mapping_key)
    run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "_" + uuid4().hex[:10]
    directory = output_root / case.name / run_id
    directory.mkdir(parents=True, exist_ok=False)
    # Overlay display requires opaque color CAD; do not silently composite alpha.
    if cad.channel_order not in {"BGR", "BGRA", "BGRX"} or cad.pixels.dtype != np.uint8:
        raise InputError("Diagnostic CAD display requires uint8 color input")
    if cad.channel_order == "BGRA" and np.any(cad.pixels[:, :, 3] != 255):
        raise InputError("Diagnostic CAD has transparency; explicit compositing policy required")
    overlay = cad.pixels[:, :, :3].copy()
    palette = np.array([[0, 0, 0]] + [[35 + (i*97)%220, 35 + (i*53)%220, 35 + (i*137)%220]
                                    for i in range(1, 256)], np.uint8)
    raw_overlay = overlay.copy()
    selected = labels != 0
    raw_overlay[selected] = (raw_overlay[selected] * .55 + palette[labels[selected]] * .45).astype(np.uint8)
    rows = []
    for item in extract_parts(case.name, parts, labels, cad, policy):
        # Avoid dataclasses.asdict copying potentially large pixel arrays.
        row = {key: value for key, value in vars(item).items() if key not in {"binary_mask", "cad_crop"}}
        prefix = item.part_id
        row['raw_mask_path'] = f"{prefix}_raw.png"
        _save(directory / row['raw_mask_path'], (labels == item.mask_value).astype(np.uint8) * 255)
        row['support_mask_path'] = row['cad_crop_path'] = None
        row['roi_usable_as_search_hint'] = item.status == "SUPPORTED_ROI"
        row['instance_count_verified'] = False
        row['discarded_from_support_pixels'] = item.raw_area - item.area
        if item.bbox:
            x0, y0, x1, y1 = item.bbox
            row['support_mask_path'], row['cad_crop_path'] = f"{prefix}_support.png", f"{prefix}_cad.png"
            _save(directory / row['support_mask_path'], item.binary_mask)
            _save(directory / row['cad_crop_path'], item.cad_crop)
            region = overlay[y0:y1, x0:x1]
            selection = item.binary_mask != 0
            region[selection] = (region[selection] * .55 + palette[item.mask_value] * .45).astype(np.uint8)
            color = (0, 220, 0) if row['roi_usable_as_search_hint'] else (0, 180, 255)
            cv2.rectangle(overlay, (x0, y0), (x1-1, y1-1), color, 2)
            cv2.putText(overlay, str(item.mask_value), (x0, max(20, y0)), cv2.FONT_HERSHEY_SIMPLEX, .8, (255,255,255), 2)
        rows.append(row)
    expected = {p.stencil_value for p in parts}
    report = {'schema_version': 1, 'case': case.name, 'run_id': run_id,
              'coordinate_system': 'original CAD pixels; xyxy boxes upper-exclusive; contours global; support masks/crops ROI-local',
              'encoding': 'uint8 red-only; background=0', 'policy': asdict(policy),
              'policy_caveat': 'Diagnostic defaults are not calibrated. Thin/tiny legitimate parts can be rejected. No presence decisions.',
              'instance_assumption': 'One expected identity per unique JSON stencil; disconnected pieces grouped, never automatically split.',
              'mapping_key': case.mapping_key, 'mask_alias_reason': case.mask_alias_reason,
              'source_sha256': {str(p): hashlib.sha256(p.read_bytes()).hexdigest() for p in [case.cad, case.mask, case.mapping]},
              'width': cad.width, 'height': cad.height,
              'unmapped_values': sorted(set(int(v) for v in np.unique(labels)) - expected - {0}),
              'zero_support_values': [r['mask_value'] for r in rows if r['raw_area'] == 0],
              'items': rows}
    _save(directory / 'raw_overlay.png', raw_overlay)
    _save(directory / 'support_overlay.png', overlay)
    (directory / 'inventory.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
    logging.getLogger('cavi').info('Inventory %s: %d expected items; statuses=%s; diagnostics=%s', case.name,
        len(rows), {s: sum(r['status']==s for r in rows) for s in sorted({r['status'] for r in rows})}, directory)
    return {'case': case.name, 'items': len(rows), 'directory': str(directory)}
