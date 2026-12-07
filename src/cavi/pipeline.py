"""Classical inspection CLI backend and initial report export."""
import csv
import hashlib
import json
import logging
import math
from time import perf_counter
from datetime import datetime, timezone
from uuid import uuid4

import cv2
import numpy as np

from .annotations import draw_labels, draw_paths, label_spec, reference_paths
from .classical import assign, candidates, deduplicate, edge_distance, evidence, verdict
from .data_loader import load_image, load_parts
from .inventory import _save
from .mask_parser import decode_mask, extract_parts
from .reference_audit import category
from .decision import absence_pattern, geometry, site_evidence
from .fastener import verify_washer_rim
from .registration import project_box
from .schemas import InputError
from .structure import StructuralVerifier, observed_edge_segments

COLORS={"PRESENT":(0,200,0),"ABSENT":(0,0,255),"UNCERTAIN":(0,180,255),"NOT_VERIFIABLE":(140,140,140)}


def registration_hint(root, case, photo):
    """Use archived matrices only when their input hashes still match."""
    directory = root/"outputs/diagnostics/registration31"/case.name/photo.path.stem
    if not directory.exists():
        return None
    for path in sorted(directory.glob("*/registration.json"), reverse=True):
        report = json.loads(path.read_text(encoding="utf-8"))
        matrix = report.get("matrix_cad_to_real")
        paths = [case.cad, case.mask, case.mapping, photo.path]
        if matrix is not None and all(
                report.get("source_sha256", {}).get(str(source)) == hashlib.sha256(source.read_bytes()).hexdigest()
                for source in paths):
            return matrix
    return None


def verify_site(pixels, edges, box, occupied, structural, kind, thresholds):
    center = site_evidence(pixels,edges,box,occupied,structural)
    pattern = absence_pattern(center,kind,thresholds)
    result = {"primary": center, "secondary": []}
    if pattern or kind not in {"bolt","nut"} or not center["valid"]:
        return result, pattern
    # Only recheck dark sites. Require agreement across more than one sample.
    if center["center_delta"] > -thresholds["hole_contrast"]:
        return result, None
    x0,y0,x1,y1=box
    step=max(1,round(.12*min(x1-x0,y1-y0)))
    hits=[]
    for dx,dy in ((x,y) for x in (-step,0,step) for y in (-step,0,step) if x or y):
        cues=site_evidence(pixels,edges,(x0+dx,y0+dy,x1+dx,y1+dy),occupied,structural)
        alternative=absence_pattern(cues,kind,thresholds)
        result["secondary"].append({"offset":[dx,dy],"evidence":cues,"pattern":alternative})
        if alternative and alternative.startswith("Dark"):
            hits.append(alternative)
    return result, hits[0] if len(hits)>=2 else None


def inspect_case(case, root, *, mode="classical", device="cpu", extractor=None, ai_error=None,
                 output_root=None):
    config=json.loads((root/"config/classical.json").read_text())
    categories=json.loads((root/"config/reference_categories.json").read_text())
    cad=load_image(case.cad)
    labels=decode_mask(load_image(case.mask))
    parts=list(extract_parts(case.name,load_parts(case.mapping,case.mapping_key),labels,cad))
    if mode != "classical" and extractor is None and ai_error is None:
        from .appearance import optional_extractor
        extractor, ai_error = optional_extractor(root,mode,device)
    rendered_area=int(np.count_nonzero(labels))
    counts=np.bincount(labels.ravel(),minlength=256)
    large=[i for i in range(1,len(counts)) if counts[i] and counts[i]>=.08*rendered_area]
    structural=np.isin(labels,large)
    contours,_=cv2.findContours(structural.astype(np.uint8),cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_NONE)
    part_geometry=[geometry(item,category(item.part_name,categories["name_patterns"]),rendered_area)
                   for item in parts]
    cad_paths=[reference_paths(item,kind=="washer") if item.bbox else []
               for item,(kind,_) in zip(parts,part_geometry)]
    owner_centers=[(item.part_id, (item.bbox[0]+item.bbox[2])/2,
                    (item.bbox[1]+item.bbox[3])/2, math.sqrt(4*item.area/math.pi),
                    kind=="washer") for item,(kind,shape) in zip(parts,part_geometry)
                   if item.status=="SUPPORTED_ROI" and not shape["structural_anchor"]]
    outputs=[]
    for path in case.inspections:
        start=perf_counter()
        photo=load_image(path)
        if photo.pixels.dtype != np.uint8 or photo.channel_order not in {"BGR","BGRA","BGRX"}:
            raise InputError("Inspection images require 8-bit color pixels.")
        edges,distance=edge_distance(photo.pixels[:,:,:3])
        occupied=np.zeros(edges.shape,bool)
        same_grid=labels.shape==edges.shape
        if same_grid:
            occupied=(labels>0)&~structural
        hint=registration_hint(root,case,photo)
        structure=StructuralVerifier(photo.pixels) if same_grid and large else None
        anchor_overlap=None
        outside_distance=None
        silhouette_integral=None
        if same_grid and contours:
            points=np.concatenate(contours)[:,0]
            anchor_overlap=float(np.mean(distance[points[:,1],points[:,0]] <= 9))
            if anchor_overlap >= .45:
                silhouette=np.zeros_like(edges)
                cv2.drawContours(silhouette,contours,-1,1,cv2.FILLED)
                outside_distance=cv2.distanceTransform(1-silhouette,cv2.DIST_L2,3)
                silhouette_integral=cv2.integral(silhouette)
        rows=[]
        for item,(kind,shape) in zip(parts,part_geometry):
            diameter=math.sqrt(4*item.area/math.pi) if item.area else 0
            row={"part_id":item.part_id,"instance_id":item.instance_id,"part_name":item.part_name,
                 "mask_value":item.mask_value,"category":kind,"reference_status":item.status,
                 "diameter":diameter,"cad_bbox":item.bbox,"candidates":[],"evidence":None,
                 "status":"NOT_VERIFIABLE","reason":item.reason,
                 "expected_region_reliable":False,"observed_region":None,
                 "expected_region":None,"geometry":shape,"visibility":"unverified",
                 "site_evidence":None,"site_pattern":None,"assignment":None}
            if item.status=="SUPPORTED_ROI" and same_grid:
                if shape["structural_anchor"]:
                    fit=structure.measure(item)
                    row["structural_boundary"]=fit
                    if fit and fit["verified"]:
                        row.update(status="PRESENT",reason="Direction-compatible boundaries corroborate the structural silhouette.",
                                   observed_region={"bbox":fit["bbox"],"contour":fit["contour"]},
                                   visibility="observed structural boundary")
                    else:
                        row.update(status="UNCERTAIN",reason="Structural boundary support is incomplete.")
                elif diameter <= .25*max(edges.shape):
                    row["candidates"]=candidates(item,distance,config)
                    local=candidates(item,distance,{**config,"search_radii_diameters":[.45],"max_candidates":1})
                    if local and all(np.linalg.norm(np.subtract(local[0]["center"],c["center"]))>.22*diameter
                                     for c in row["candidates"]):
                        row["candidates"].extend(local)
                row["expected_region"]=dict(bbox=item.bbox,approximate=True,prior="identity")
                if hint is not None:
                    row["phase31_projected_region"]=project_box(hint,item.bbox,photo.pixels.shape)
                    if anchor_overlap is None or anchor_overlap < .45:
                        projected=np.asarray(row["phase31_projected_region"]["polygon"]).mean(axis=0)
                        if row["candidates"]:
                            extra=candidates(item,distance,config,projected)
                            row["candidates"]=deduplicate(row["candidates"]+extra,diameter,config["max_candidates"])
                if not shape["structural_anchor"] and shape["aspect_ratio"] is not None and .6<=shape["aspect_ratio"]<=1.65:
                    site,pattern=verify_site(photo.pixels,edges,item.bbox,occupied,structural,kind,config["absence"])
                    row["site_evidence"]=site
                    if anchor_overlap is not None and anchor_overlap>=.45:
                        row["site_pattern"]=pattern
                    if site["primary"]["valid"] and anchor_overlap is not None and anchor_overlap>=.45:
                        row["visibility"]="plate context supported; physical occlusion unverified"
                def score_candidate(proposal, *, expanded=False):
                    x0,y0,x1,y1=item.bbox
                    displacement=float(np.linalg.norm(np.array(proposal["center"])-[(x0+x1)/2,(y0+y1)/2])/diameter)
                    cues=evidence(photo.pixels,item,proposal,edges,occupied)
                    rule=config["classes"].get(kind)
                    if (kind in {"bolt","nut"} and rule and not expanded and not row["site_pattern"]
                            and displacement<=.25 and rule["edge_max"]<proposal["score"]<=1.12*rule["edge_max"]
                            and cues["E2_valid"] and cues["E3_valid"]
                            and cues["luminance_delta"]>=max(8,rule["luminance_min"])
                            and cues["texture_range"]>=20):
                        segments,coverage=observed_edge_segments(cues["observed_contours"],
                            cues["contour_offset"],edges,diameter)
                        points=np.asarray([p for segment in segments for p in segment])
                        quadrants=(np.unique(points>proposal["center"],axis=0).shape[0]
                                   if len(points) else 0)
                        cues["head_boundary_support"]=coverage
                        cues["head_boundary_quadrants"]=quadrants
                        cues["head_boundary_verified"]=coverage>=.35 and quadrants>=3
                    proposal.update(evidence=cues,displacement_diameters=displacement,
                                    assignment_cost=proposal["score"]+.035*displacement)
                    px,py=map(int,proposal["center"])
                    outside=(float(outside_distance[py,px]) if outside_distance is not None
                             and 0<=py<edges.shape[0] and 0<=px<edges.shape[1] else None)
                    proposal["distance_outside_assembly_px"]=outside
                    on_assembly=outside is None or outside<=max(16,.15*diameter)
                    if silhouette_integral is not None and displacement>.55:
                        left,top,right,bottom=proposal["bbox"]
                        integral=silhouette_integral
                        inside=(int(integral[bottom,right])-int(integral[top,right])
                                -int(integral[bottom,left])+int(integral[top,left]))
                        fraction=inside/((right-left)*(bottom-top))
                        proposal["assembly_box_fraction"]=fraction
                        on_assembly=on_assembly and fraction>=.85
                    claimed=displacement>.55 and any(other!=item.part_id and washer==(kind=="washer")
                         and math.hypot(px-x,py-y)<.42*size and math.hypot(px-x,py-y)<displacement*diameter
                         for other,x,y,size,washer in owner_centers)
                    proposal["near_competing_site"]=claimed
                    strong=not expanded or proposal["score"]<=.75*config["classes"][kind]["edge_max"]
                    proposal["eligible"]=on_assembly and not claimed and strong and verdict(cues,kind,config)[0]=="PRESENT"
                for proposal in row["candidates"]:
                    score_candidate(proposal)
                if (row["candidates"] and kind in config["classes"] and outside_distance is not None
                        and not any(c["eligible"] for c in row["candidates"])):
                    recovery={**config,"angles":[-90,90,180],"scales":[1.0],
                              "search_radii_diameters":[2.6],"max_candidates":3}
                    wider=candidates(item,distance,recovery,allowed_centers=outside_distance<=max(16,.15*diameter))
                    for proposal in wider:
                        score_candidate(proposal,expanded=True)
                    row["candidates"].extend(wider)
                if not shape["structural_anchor"]:
                    row["status"]="UNCERTAIN"
                    row["reason"]="No eligible hardware candidate supported by local evidence."
            elif item.status=="SUPPORTED_ROI":
                row["reason"]="Image grids differ and a validated coordinate prior was not supplied."
            rows.append(row)
        preliminary=assign(rows,gated=True)
        for item,row in zip(parts,rows):
            if row["category"]!="washer" or not row["candidates"] or row["site_pattern"]:
                continue
            if any(c["eligible"] for c in row["candidates"]):
                continue
            x0,y0,x1,y1=item.bbox
            for index,other in enumerate(rows):
                box=other["cad_bbox"]
                if other["category"] not in {"bolt","nut"} or not box or other["site_pattern"]:
                    continue
                head_origin=np.array([(box[0]+box[2])/2,(box[1]+box[3])/2])
                if not (x0<head_origin[0]<x1 and y0<head_origin[1]<y1):
                    continue
                head=preliminary.get(index)
                if head is None or head["displacement_diameters"]>.40:
                    continue
                competing=any(c.get("slot")==head["slot"] and c["assignment_cost"]-head["assignment_cost"]<.008
                              for rival in rows if rival is not other for c in rival["candidates"])
                if competing:
                    continue
                rim=verify_washer_rim(photo.pixels,item,head,box)
                if rim:
                    # Keep chamfer and rim evidence separate. Cost keeps a rim
                    # proposal comparable with other washer assignment options.
                    cost=.045+.025*(1-rim["rim_coverage"])+.035*rim["displacement_diameters"]
                    rim.update(score=cost,assignment_cost=cost,eligible=True,score_kind="rim_assignment_cost",
                               paired_head_id=other["part_id"],
                               evidence={"rim_verified":True,"rim_sectors":rim["rim_sectors"],
                                         "rim_coverage":rim["rim_coverage"],
                                         "rim_quadrants":rim["rim_quadrants"],
                                         "rim_median_contrast":rim["rim_median_contrast"],"E1_chamfer":None,
                                         "E2_valid":False,"E3_valid":False})
                    row["candidates"].append(rim)
        if extractor is not None:
            from .appearance import add_appearance
            add_appearance(extractor,mode,cad,photo,parts,rows)
        assignments=assign(rows,gated=True)
        winning_slots={c["slot"]:i for i,c in assignments.items() if c is not None}
        real=photo.pixels[:,:,:3].copy();cad_view=cad.pixels[:,:,:3].copy()
        real_labels,cad_labels=[],[]
        for index,(item,row) in enumerate(zip(parts,rows)):
            candidate=assignments.get(index)
            reference=cad_paths[index]
            washer=row["category"]=="washer"
            if candidate:
                cues=candidate["evidence"]
                row["evidence"]=cues
                row["status"],row["reason"]=verdict(cues,row["category"],config)
                rivals=[c["assignment_cost"] for j,other in enumerate(rows) if j!=index
                        for c in other["candidates"] if c.get("slot")==candidate["slot"]]
                gap=min(rivals,default=1.)-candidate["assignment_cost"]
                row["assignment"]={"margin_to_competing_identity":gap,"slot":candidate["slot"]}
                if gap<.008 or (row["site_pattern"] and candidate["displacement_diameters"]<.35):
                    row["status"]="UNCERTAIN"
                    row["reason"]="Competing identity or contradictory expected-site evidence."
                elif row["status"]=="PRESENT":
                    row["observed_region"]={k:candidate[k] for k in ("bbox","center","angle","scale")}
                    if cues.get("rim_verified"):
                        segments,coverage=candidate["edge_segments"],candidate["rim_coverage"]
                    elif washer and reference:
                        x0,y0,x1,y1=item.bbox
                        center=((x0+x1)/2,(y0+y1)/2)
                        transform=cv2.getRotationMatrix2D(center,-candidate["angle"],candidate["scale"])
                        transform[:,2]+=np.subtract(candidate["center"],center)
                        paths=[path@transform[:,:2].T+transform[:,2] for path in reference]
                        segments,coverage=observed_edge_segments(paths,[0,0],edges,row["diameter"],closed=False)
                    else:
                        segments,coverage=observed_edge_segments(cues["observed_contours"],
                            cues["contour_offset"],edges,row["diameter"])
                    row["observed_region"].update(edge_segments=segments,boundary_support=coverage)
                    row["visibility"]="observed candidate"
            elif row["status"]=="UNCERTAIN":
                if row["candidates"]:
                    row["evidence"]=row["candidates"][0]["evidence"]
                    row["reason"]="No eligible uniquely assigned candidate."
                alternatives=[c for c in row["candidates"] if c["eligible"]]
                resolved=all(c.get("slot") in winning_slots and
                             assignments[winning_slots[c["slot"]]]["assignment_cost"]+.008<c["assignment_cost"]
                             for c in alternatives)
                if row["site_pattern"] and row["candidates"] and resolved:
                    row["status"]="ABSENT"
                    row["reason"]=row["site_pattern"]+" No credible unclaimed alternative in the expanded search."
            color=COLORS[row["status"]]
            if item.bbox:
                x0,y0,x1,y1=item.bbox
                if row["geometry"]["structural_anchor"]:
                    region=cad_view[y0:y1,x0:x1]
                    selection=item.binary_mask>0
                    region[selection]=region[selection]*.78+np.array(color)*.22
                else:
                    draw_paths(cad_view,reference,color,closed=not washer)
                cad_labels.append(label_spec(row,reference,item.bbox,color))
                if same_grid and row["status"]!="NOT_VERIFIABLE":
                    observed=row["observed_region"]
                    box=observed["bbox"] if observed else item.bbox
                    if observed and "contour" in observed:
                        paths,closed,approx=[np.asarray(observed["contour"])],True,False
                    elif observed and observed["edge_segments"]:
                        paths=[np.asarray(s) for s in observed["edge_segments"]]
                        closed,approx=False,observed["boundary_support"]<.35
                    elif observed:
                        paths=[np.asarray([box[:2],[box[2]-1,box[1]],
                                           [box[2]-1,box[3]-1],[box[0],box[3]-1]])]
                        closed,approx=True,True
                    else:
                        paths,closed,approx=reference,not washer,True
                    draw_paths(real,paths,color,closed=closed)
                    real_labels.append(label_spec(row,paths,box,color,approx))
        draw_labels(real,real_labels)
        draw_labels(cad_view,cad_labels)
        for view in [real,cad_view]:
            for i,(status,color) in enumerate(COLORS.items()):
                cv2.putText(view,status,(15,30+35*i),cv2.FONT_HERSHEY_SIMPLEX,.8,color,2)
        run=datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")+"_"+uuid4().hex[:8]
        directory=(output_root or root/"outputs")/case.name/path.stem/run
        directory.mkdir(parents=True)
        _save(directory/"real.png",real);_save(directory/"cad.png",cad_view)
        panels=[cv2.resize(view,(round(660*view.shape[1]/view.shape[0]),660),interpolation=cv2.INTER_AREA)
                for view in (real,cad_view)]
        _save(directory/"comparison.png",np.concatenate(panels,axis=1))
        report={"case":case.name,"image":str(path),"backend":"cavi_final","config":config,
                "mode":mode,"ai":{"available":extractor is not None,"error":ai_error,
                                  "decision_use":"diagnostic only","provenance":getattr(extractor,"provenance",None)},
                "elapsed_seconds":perf_counter()-start,
                "prior":{"method":"identity" if same_grid else "unavailable","reliable":False,
                         "structural_edge_support":anchor_overlap,"phase31_matrix":hint},
                "assembly_complete":all(row["status"]=="PRESENT" for row in rows),"items":rows,
                "source_sha256":{str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in [case.cad,case.mask,case.mapping,path]}}
        (directory/"report.json").write_text(json.dumps(report,indent=2,allow_nan=False),encoding="utf-8")
        with (directory/"report.csv").open("w",encoding="utf-8",newline="") as stream:
            writer=csv.DictWriter(stream,fieldnames=["part_id","instance_id","part_name","mask_value","status","reason"],extrasaction="ignore")
            writer.writeheader();writer.writerows(rows)
        counts={s:sum(r["status"]==s for r in rows) for s in COLORS}
        logging.getLogger("cavi").info("Classical %s/%s statuses=%s output=%s",case.name,path.name,counts,directory)
        outputs.append({"image":str(path),"directory":str(directory),"counts":counts})
    return outputs
