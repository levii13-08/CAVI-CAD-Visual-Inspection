"""Independent site evidence and geometry for final inspection."""
import math

import cv2
import numpy as np


def geometry(item, kind, rendered_area):
    if not item.bbox:
        return kind, {"aspect_ratio": None, "circularity": None, "structural_anchor": False}
    x0, y0, x1, y1 = item.bbox
    outlines, _ = cv2.findContours(item.binary_mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    perimeter = sum(cv2.arcLength(outline, True) for outline in outlines)
    outer_area = sum(cv2.contourArea(outline) for outline in outlines)
    anchor = item.area >= .08 * rendered_area
    if anchor:
        kind = "plate_or_housing"
    return kind, {"aspect_ratio": (x1-x0)/(y1-y0),
                  "circularity": min(1., 4*math.pi*outer_area/perimeter**2) if perimeter else None,
                  "structural_anchor": anchor}


def site_evidence(pixels, edges, box, occupied, structural):
    """Measure an eroded interior and outer annulus at the fixed expected site."""
    h, w = edges.shape
    x0, y0, x1, y1 = box
    rx, ry = (x1-x0)/2, (y1-y0)/2
    cx, cy = x0+rx, y0+ry
    if min(rx, ry) < 6 or cx-1.4*rx < 0 or cy-1.4*ry < 0 or cx+1.4*rx >= w or cy+1.4*ry >= h:
        return {"valid": False, "reason": "Expected site is clipped or too small."}
    left, top, right, bottom = int(cx-1.4*rx), int(cy-1.4*ry), math.ceil(cx+1.4*rx), math.ceil(cy+1.4*ry)
    region = np.s_[top:bottom, left:right]
    yy, xx = np.ogrid[top:bottom, left:right]
    radius = ((xx-cx)/rx)**2+((yy-cy)/ry)**2
    interior = radius < .45**2
    surround = (radius > 1.12**2) & (radius < 1.37**2)
    context = structural[region] & ~occupied[region] & surround
    roi = pixels[region]
    valid = roi[:,:,3] == 255 if roi.shape[2] == 4 else np.ones(interior.shape, bool)
    interior_count = np.count_nonzero(interior)
    interior &= valid
    context &= valid
    context_fraction = np.count_nonzero(context)/max(1, np.count_nonzero(surround))
    if interior.sum() < .97 * interior_count or context_fraction < .40:
        return {"valid": False, "reason": "Insufficient opaque plate context around site.",
                "context_fraction": context_fraction}
    light = cv2.cvtColor(roi[:,:,:3], cv2.COLOR_BGR2LAB)[:,:,0].astype(float)
    inside = light[interior]
    outside = light[context]
    dark_sectors = []
    directions = np.arctan2((yy-cy)/ry, (xx-cx)/rx)
    for angle in np.linspace(-math.pi, math.pi, 9)[:-1]:
        sector = context & (directions >= angle) & (directions < angle + math.pi/4)
        if sector.sum() >= 16:
            dark_sectors.append(float(np.median(light[sector])-np.median(inside)))
    return {"valid": True, "context_fraction": context_fraction,
            "center_delta": float(np.median(inside)-np.median(outside)),
            "core_range": float(np.percentile(inside,90)-np.percentile(inside,10)),
            "core_edge_density": float(np.mean(edges[region][interior] > 0)),
            "core_std": float(inside.std()),
            "dark_sectors": dark_sectors}


def absence_pattern(cues, kind, rule):
    if not cues["valid"]:
        return None
    if cues["core_edge_density"] > rule["max_core_edges"]:
        return None
    if (kind in {"bolt", "nut"} and cues["center_delta"] <= -rule["hole_contrast"]
            and cues["core_range"] <= rule["hole_range"]
            and sum(delta >= rule["hole_contrast"] for delta in cues["dark_sectors"]) >= 4):
        return "Dark, low-texture opening against surrounding plate in multiple directions."
    if (kind in {"bolt", "nut", "washer"} and cues["core_range"] <= rule["flat_range"]
            and abs(cues["center_delta"]) <= rule["flat_contrast"]):
        return "Low-texture interior consistent with the adjacent bare plate."
    return None
