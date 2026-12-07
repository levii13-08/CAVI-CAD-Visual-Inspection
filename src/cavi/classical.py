"""CPU classical baseline. Measurements and provisional decisions are traceable."""
import math
import cv2
import numpy as np
from scipy.optimize import linear_sum_assignment


def edge_distance(bgr):
    gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
    edges = cv2.Canny(gray, 50, 130)
    return edges, cv2.distanceTransform((edges == 0).astype(np.uint8), cv2.DIST_L2, 3)


def candidates(item, distance, config, center=None, *, allowed_centers=None):
    """Search full-resolution ROI distance maps with transformed contour templates."""
    if item.bbox is None:
        return []
    diameter = math.sqrt(4 * item.area / math.pi)
    x0, y0, x1, y1 = item.bbox
    expected = np.array(center if center is not None else [(x0+x1)/2, (y0+y1)/2])
    contours, _ = cv2.findContours(item.binary_mask, cv2.RETR_LIST, cv2.CHAIN_APPROX_NONE)
    boundary = np.concatenate(contours)[:, 0].astype(float)
    boundary -= [(x1-x0)/2, (y1-y0)/2]
    h, w = distance.shape
    proposals = []
    for radius_factor in config["search_radii_diameters"]:
        radius = diameter * radius_factor
        for scale in config["scales"]:
            for angle in config["angles"]:
                theta = math.radians(angle)
                rotation = np.array([[math.cos(theta), -math.sin(theta)],
                                     [math.sin(theta), math.cos(theta)]])
                points = boundary @ rotation.T * scale
                low = np.floor(points.min(axis=0)).astype(int)
                high = np.ceil(points.max(axis=0)).astype(int)
                tw, th = high-low+1
                kernel = np.zeros((th, tw), np.float32)
                q = np.rint(points-low).astype(int)
                kernel[q[:, 1], q[:, 0]] = 1
                left = max(0, int(expected[0]-radius+low[0]))
                top = max(0, int(expected[1]-radius+low[1]))
                right = min(w, int(expected[0]+radius+high[0]+2))
                bottom = min(h, int(expected[1]+radius+high[1]+2))
                if right-left < tw or bottom-top < th:
                    continue
                scores = cv2.matchTemplate(distance[top:bottom, left:right], kernel,
                                           cv2.TM_CCORR) / (kernel.sum()*diameter*scale)
                if allowed_centers is not None:
                    cl, ct = left-low[0], top-low[1]
                    allowed = allowed_centers[ct:ct+scores.shape[0],cl:cl+scores.shape[1]]
                    scores[~allowed] = 1e6
                for _ in range(2):
                    score, _, location, _ = cv2.minMaxLoc(scores)
                    if score >= 1e6:
                        break
                    cx = left+location[0]-low[0]
                    cy = top+location[1]-low[1]
                    proposals.append({"score": float(score), "center": [float(cx), float(cy)],
                                      "bbox": [left+location[0], top+location[1],
                                               left+location[0]+int(tw), top+location[1]+int(th)],
                                      "scale": scale, "angle": angle, "radius_diameters": radius_factor})
                    cv2.circle(scores, location, max(2, int(diameter*.3)), 1e6, -1)
    return deduplicate(proposals, diameter, config["max_candidates"])


def deduplicate(proposals, diameter, limit=4):
    retained = []
    for candidate in sorted(proposals, key=lambda row: row["score"]):
        if all(np.linalg.norm(np.array(candidate["center"])-r["center"]) > .3*diameter
               for r in retained):
            retained.append(candidate)
        if len(retained) == limit:
            break
    return retained


def evidence(photo, item, candidate, edges, occupied):
    """Mask-local robust luminance and texture with a neighbor-excluding ring."""
    x0,y0,x1,y1 = item.bbox
    width,height = x1-x0,y1-y0
    center = candidate["center"]
    matrix = cv2.getRotationMatrix2D((width/2,height/2), -candidate["angle"], candidate["scale"])
    matrix[:,2] += np.array(center)-[width/2,height/2]
    left,top,right,bottom = candidate["bbox"]
    margin = max(3, round(math.sqrt(item.area/math.pi)*.25))
    left=max(0,left-margin);top=max(0,top-margin)
    right=min(photo.shape[1],right+margin);bottom=min(photo.shape[0],bottom+margin)
    matrix[:,2] -= [left,top]
    support=cv2.warpAffine(item.binary_mask,matrix,(right-left,bottom-top),flags=cv2.INTER_NEAREST)>0
    ring=cv2.dilate(support.astype(np.uint8),cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(2*margin+1,2*margin+1)))>0
    ring &= ~support
    ring &= ~occupied[top:bottom,left:right]
    roi=photo[top:bottom,left:right]
    valid=np.ones(support.shape,bool)
    if photo.shape[2]==4:
        valid=roi[:,:,3]==255
    support &= valid;ring &= valid
    luminance=cv2.cvtColor(roi[:,:,:3],cv2.COLOR_BGR2LAB)[:,:,0].astype(float)
    light=luminance.astype(np.float32)
    gradient=cv2.magnitude(cv2.Sobel(light,cv2.CV_32F,1,0),cv2.Sobel(light,cv2.CV_32F,0,1))
    def variation(values):
        return float(np.percentile(values,90)-np.percentile(values,10))
    good=int(support.sum())>=16 and int(ring.sum())>=16
    return {"E1_chamfer":candidate["score"], "E2_valid":good,"E3_valid":good,
            "luminance_delta":float(np.median(luminance[support])-np.median(luminance[ring])) if good else None,
            "texture_range":variation(luminance[support]) if good else None,
            "ring_texture_range":variation(luminance[ring]) if good else None,
            "gradient_mean":float(gradient[support].mean()) if good else None,
            "ring_gradient_mean":float(gradient[ring].mean()) if good else None,
            "edge_density":float(np.mean(edges[top:bottom,left:right][support]>0)) if support.any() else None,
            "valid_pixels":int(support.sum()),"ring_pixels":int(ring.sum()),
            "invalid_reason":None if good else "Insufficient valid support or uncontaminated ring",
            "observed_contours":[c[:,0,:].tolist() for c in cv2.findContours(support.astype(np.uint8),cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_SIMPLE)[0]],
            "contour_offset":[left,top]}


def assign(rows, *, gated=False):
    """Same-category candidates share slots. Bolt and washer slots remain distinct."""
    slots=[]
    for row in rows:
        for candidate in row["candidates"]:
            candidate.pop("slot", None)
            if gated and not candidate.get("eligible"):
                continue
            kind = ("head" if row["category"] in {"bolt", "nut"} else row["category"]) if gated else row["category"]
            slot=next((i for i,s in enumerate(slots) if s["category"]==kind and
                       np.linalg.norm(np.array(s["center"])-candidate["center"])<
                       .4*min(row["diameter"], s["diameter"])),None)
            if slot is None:
                slot=len(slots);slots.append({"category":kind,"center":candidate["center"],"diameter":row["diameter"]})
            candidate["slot"]=slot
    costs=np.full((len(rows),len(slots)+len(rows)),1e3)
    for i,row in enumerate(rows):
        costs[i,len(slots)+i]=.12
        for c in row["candidates"]:
            if "slot" in c:
                costs[i,c["slot"]]=min(costs[i,c["slot"]],c.get("assignment_cost",c["score"]))
    if not rows:return {}
    indices,columns=linear_sum_assignment(costs)
    return {int(i):next((c for c in rows[i]["candidates"] if c.get("slot")==j and c.get("assignment_cost",c["score"])==costs[i,j]),None)
            for i,j in zip(indices,columns)}


def verdict(cues, category, config):
    rule=config["classes"].get(category)
    if cues is None:
        return "UNCERTAIN","No uniquely assigned candidate within the finite search."
    if rule and cues["E2_valid"] and cues["E3_valid"]:
        if (cues["E1_chamfer"]<=rule["edge_max"] and
                cues["luminance_delta"]>=rule["luminance_min"] and
                cues["texture_range"]>=rule["texture_min"]):
            return "PRESENT","Assigned boundary fit, relative luminance and texture meet provisional class rules."
        if category in {"bolt","nut"} and cues.get("head_boundary_verified"):
            return "PRESENT","Near-site head is supported by photo edges, contrast and texture."
    if category=="washer" and cues.get("rim_verified"):
        return "PRESENT","Distributed outer rim evidence remains after masking the matched head."
    return "UNCERTAIN","Evidence does not meet provisional presence rules. Finite search and unverified visibility prevent absence."
