"""Optional DINOv2 evidence for ambiguous local hardware proposals."""
from dataclasses import replace
import numpy as np
import cv2

from .features import DinoFeatures, patch_selection
from .schemas import InputError


def optional_extractor(root, mode, device):
    if mode == "classical":
        return None, None
    try:
        return DinoFeatures(root, device=device, max_side=112), None
    except (ImportError, InputError, OSError, RuntimeError) as error:
        return None, str(error)


def local_descriptor(model, image, box, mask, angle=0):
    x0,y0,x1,y1 = box
    pad = round(.18 * max(x1-x0,y1-y0))
    left, top = max(0,x0-pad), max(0,y0-pad)
    right, bottom = min(image.width,x1+pad), min(image.height,y1+pad)
    crop = image.pixels[top:bottom,left:right]
    if min(crop.shape[:2]) < 12:
        return None
    if angle:
        matrix = cv2.getRotationMatrix2D((crop.shape[1]/2,crop.shape[0]/2), angle, 1)
        crop = cv2.warpAffine(crop,matrix,(crop.shape[1],crop.shape[0]),borderMode=cv2.BORDER_REFLECT)
    support=np.zeros(crop.shape[:2],np.uint8)
    support[y0-top:y1-top,x0-left:x1-left]=mask if mask is not None else 255
    features=model.extract(replace(image,pixels=crop))
    selected=patch_selection(features,support,.40)
    if not selected.any():
        return None
    vector=features.descriptors[selected].mean(axis=0)
    norm=np.linalg.norm(vector)
    return vector/norm if norm>0 else None


def add_appearance(model, mode, cad, photo, parts, rows):
    """Measure complementary appearance on contested candidates. No label input."""
    bank={}
    for row in rows if mode in {"sibling","hybrid"} else []:
        if row.get("site_pattern") or not row["candidates"]:
            continue
        best=row["candidates"][0]
        if best["eligible"] and best["displacement_diameters"] < .25 and best["score"] < .025:
            vector=local_descriptor(model,photo,best["bbox"],None,best["angle"])
            if vector is not None:
                bank.setdefault(row["category"],[]).append((row["part_id"],vector))
    for item,row in zip(parts,rows):
        proposals=row["candidates"]
        fit=row.get("structural_boundary")
        if fit and fit["verified"] and mode in {"cad","hybrid"}:
            reference=local_descriptor(model,cad,item.bbox,item.binary_mask)
            observed=local_descriptor(model,photo,fit["bbox"],None)
            row["dino_structural_cosine"]=float(reference@observed) if reference is not None and observed is not None else None
        if not proposals or item.bbox is None:
            continue
        cad_vector=local_descriptor(model,cad,item.bbox,item.binary_mask) if mode in {"cad","hybrid"} else None
        siblings=[v for key,v in bank.get(row["category"],[]) if key!=row["part_id"]] if mode in {"sibling","hybrid"} else []
        ranked=sorted(proposals,key=lambda candidate:(not candidate["eligible"],candidate["assignment_cost"]))
        for candidate in ranked[:2]:
            vector=local_descriptor(model,photo,candidate["bbox"],None,candidate["angle"])
            if vector is None:
                continue
            candidate["dino_cad_cosine"]=float(cad_vector@vector) if cad_vector is not None else None
            candidate["dino_sibling_cosine"]=float(max(v@vector for v in siblings)) if siblings else None
