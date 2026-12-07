"""Local secondary verification of partially visible washer rims."""

import cv2
import numpy as np


def verify_washer_rim(photo, item, head, head_box):
    """Fit a bounded CAD-seeded ellipse using independent, distributed rim edges."""
    x0, y0, x1, y1 = item.bbox
    contour = cv2.findNonZero(item.binary_mask)
    hull = cv2.convexHull(contour)
    if len(hull) < 5:
        return None
    (cx, cy), axes, angle = cv2.fitEllipse(hull)
    radii = np.asarray(axes) / 2
    if min(radii) < 8 or max(radii) > .85 * max(x1-x0, y1-y0):
        return None
    diameter = 2 * min(radii)
    expected = np.array([cx+x0, cy+y0])
    hx0, hy0, hx1, hy1 = head_box
    head_expected = np.array([(hx0+hx1)/2, (hy0+hy1)/2])
    drift = np.asarray(head["center"]) - head_expected
    margin = round(max(radii)*1.8 + np.linalg.norm(drift))
    left, top = np.maximum(0, expected.astype(int)-margin)
    right, bottom = np.minimum([photo.shape[1], photo.shape[0]], expected.astype(int)+margin+1)
    crop = photo[top:bottom,left:right]
    origin = np.array([left,top])
    light = cv2.cvtColor(crop[:,:,:3],cv2.COLOR_BGR2LAB)[:,:,0]
    light = cv2.GaussianBlur(light.astype(np.float32),(0,0),1.25)
    head_mask = np.zeros(light.shape,np.uint8)
    head_cues = head["evidence"]
    polygons = [np.asarray(c,np.int32)+head_cues["contour_offset"]-origin
                for c in head_cues["observed_contours"] if len(c)>=3]
    if not polygons:
        return None
    cv2.fillPoly(head_mask, [p.astype(np.int32) for p in polygons], 1)
    clearance = max(2, round(.023*diameter))
    head_mask = cv2.dilate(head_mask,np.ones((2*clearance+1,2*clearance+1),np.uint8))
    if crop.shape[2] == 4:
        head_mask[crop[:,:,3] != 255] = 1
    theta = np.linspace(0,2*np.pi,96,endpoint=False)
    unit = np.column_stack([np.cos(theta),np.sin(theta)])
    shifts = np.array([(x,y) for x in np.linspace(-.15,.15,7) for y in np.linspace(-.15,.15,7)])*diameter
    centers = expected-origin+np.vstack([shifts, shifts+drift*.65])
    # Probe low-contrast boundaries using averaged lightness on either side.
    # Normal polarity can change around a metal ring under directional lighting.
    probe = max(3., .033*diameter)
    best = None
    best_score = -np.inf
    for width in (.88, 1., 1.12):
        for height in (.86, 1., 1.14):
            fitted_radii = radii*[width,height]
            for delta in (-18,0,18):
                rad = np.radians(angle+delta)
                rotation = np.array([[np.cos(rad),-np.sin(rad)],[np.sin(rad),np.cos(rad)]])
                points = (unit*fitted_radii)@rotation.T+centers[:,None,:]
                normal = (unit/fitted_radii)@rotation.T
                normal /= np.linalg.norm(normal,axis=1,keepdims=True)

                def sample(image, coords, interpolation=cv2.INTER_LINEAR, border=0):
                    return cv2.remap(image,coords[:,:,0].astype(np.float32),
                                     coords[:,:,1].astype(np.float32),
                                     interpolation,borderMode=cv2.BORDER_CONSTANT,borderValue=border)

                inner = points-probe*normal
                outer = points+probe*normal
                inner_light = sample(light,inner)
                outer_light = sample(light,outer)
                contrast = inner_light-outer_light
                valid = ((sample(head_mask,inner,cv2.INTER_NEAREST,1)==0)
                         & (sample(head_mask,outer,cv2.INTER_NEAREST,1)==0))
                # Reject smooth ramps. The center step should exceed the local
                # change on the neighboring surface on either side.
                outer_change = abs(outer_light-sample(light,points+2*probe*normal))
                inner_change = abs(inner_light-sample(light,points-2*probe*normal))
                strength = abs(contrast)-.6*np.maximum(inner_change,outer_change)
                supported = valid & (strength>=3.) & (abs(contrast)>=5.)
                arc_support = supported.reshape(-1,12,8).mean(axis=2)
                sectors = arc_support>=.5
                coverage = supported.mean(axis=1)
                distribution = sectors.reshape(-1,4,3).any(axis=2).sum(axis=1)
                displacement = np.linalg.norm(centers-(expected-origin),axis=1)/diameter
                scores = (coverage+.02*sectors.sum(axis=1)
                          +.004*np.minimum(np.maximum(strength,0),22).mean(axis=1)
                          -.35*displacement-.09*(abs(width-1)+abs(height-1)))
                accepted = ((sectors.sum(axis=1)>=4)&(distribution>=3)&(coverage>=.30)
                            &(displacement<=.28))
                scores[~accepted] = -np.inf
                index = int(scores.argmax())
                if scores[index] <= best_score:
                    continue
                best_score = scores[index]
                outline = points[index]+origin
                lo = np.floor(outline.min(axis=0)).astype(int)
                hi = np.ceil(outline.max(axis=0)).astype(int)+1
                if np.any(lo<0) or np.any(hi>[photo.shape[1],photo.shape[0]]):
                    continue
                runs = np.split(outline,np.flatnonzero(np.diff(supported[index]))+1)
                flags = np.split(supported[index],np.flatnonzero(np.diff(supported[index]))+1)
                segments=[np.rint(run).astype(int).tolist() for run,flag in zip(runs,flags)
                          if flag[0] and len(run)>=3]
                if not segments:
                    continue
                best = {"bbox":[*lo.tolist(),*hi.tolist()],"center":(centers[index]+origin).tolist(),
                        "angle":float(angle+delta),"scale":float(np.sqrt(width*height)),
                        "rim_sectors":int(sectors[index].sum()),"rim_coverage":float(coverage[index]),
                        "rim_quadrants":int(distribution[index]),
                        "rim_median_contrast":float(np.median(abs(contrast[index,supported[index]]))),
                        "edge_segments":segments,
                        "displacement_diameters":float(displacement[index])}
    return best
