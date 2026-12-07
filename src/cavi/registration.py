"""Structural registration with explicit rejected hypotheses and search fallback.

All public transforms map original CAD xy coordinates to original photo xy.
Quality scores are diagnostics, not calibrated probabilities or absence evidence.
"""
from dataclasses import dataclass
import cv2
import numpy as np

from .schemas import InputError


@dataclass(frozen=True)
class RegistrationPolicy:
    max_side: int = 800
    seed: int = 17
    min_inliers: int = 10
    min_coverage: float = .15
    min_edge_overlap: float = .55
    max_stability_px: float = 5.0


def normalize(image, max_side=800):
    """Preserve original image; derive BGR, validity and CLAHE luminance copies."""
    if max_side < 64:
        raise InputError('Registration max_side must be at least 64')
    a = image.pixels
    if image.channel_order not in {'BGR','BGRA','BGRX'} or a.dtype != np.uint8:
        raise InputError('Registration currently requires verified uint8 color input')
    scale = min(1., max_side / max(a.shape[:2]))
    size = (max(1, round(a.shape[1]*scale)), max(1, round(a.shape[0]*scale)))
    bgr = cv2.resize(a[:,:,:3], size, interpolation=cv2.INTER_AREA)
    valid = np.ones(a.shape[:2],np.uint8)*255
    if image.channel_order == 'BGRA':
        valid[a[:,:,3] != 255] = 0
    valid = cv2.resize(valid,size,interpolation=cv2.INTER_NEAREST)
    valid = cv2.erode(valid,np.ones((5,5),np.uint8),borderType=cv2.BORDER_CONSTANT,borderValue=255)
    # Invalid alpha is excluded, never interpreted as background/absence.
    bgr[valid==0] = 0
    gray = cv2.cvtColor(bgr,cv2.COLOR_BGR2GRAY)
    gray = cv2.createCLAHE(2.,(8,8)).apply(gray)
    sx,sy = size[0]/a.shape[1],size[1]/a.shape[0]
    return bgr,gray,valid,np.diag([sx,sy,1.])


def project_points(matrix, points):
    h=np.asarray(matrix,dtype=float); p=np.asarray(points,dtype=float).reshape(-1,2)
    if h.shape!=(3,3) or not np.isfinite(h).all() or not np.isfinite(p).all():
        raise InputError('Projection requires finite 3x3 matrix and xy points')
    q=np.column_stack([p,np.ones(len(p))])@h.T
    if np.any(np.abs(q[:,2])<1e-9):
        raise InputError('Projection crosses the transform horizon')
    return q[:,:2]/q[:,2,None]


def project_box(matrix, box, photo_shape):
    x0,y0,x1,y1=box
    if x1<=x0 or y1<=y0:
        raise InputError('Projection box must have positive size')
    poly=project_points(matrix,[[x0,y0],[x1,y0],[x1,y1],[x0,y1]])
    h,w=photo_shape[:2]
    low=poly.min(axis=0);high=poly.max(axis=0)
    clipped=[max(0.,min(float(w),low[0])),max(0.,min(float(h),low[1])),
             max(0.,min(float(w),high[0])),max(0.,min(float(h),high[1]))]
    inside=bool(np.all(poly[:,0]>=0) and np.all(poly[:,0]<=w) and np.all(poly[:,1]>=0) and np.all(poly[:,1]<=h))
    return {'polygon':poly.tolist(),'clipped_bbox':clipped,'fully_in_bounds':inside,
            'intersects_image':bool(clipped[2]>clipped[0] and clipped[3]>clipped[1])}


def structure_masks(labels, size):
    """Select large CAD surfaces by area, independent of names/fastener identities.

    Small labels and boundaries are excluded from keypoints. External contours
    of large surfaces supply edge anchors without hardware holes.
    """
    counts=np.bincount(labels.ravel(),minlength=256)
    threshold=max(1, int(np.count_nonzero(labels)*.08))
    values=[i for i in range(1,len(counts)) if counts[i]>=threshold]
    large=np.isin(labels,values).astype(np.uint8)*255
    large=cv2.resize(large,size,interpolation=cv2.INTER_NEAREST)
    feature=cv2.erode(large,np.ones((9,9),np.uint8))
    anchors=np.zeros_like(large)
    for value in values:
        region=cv2.resize((labels==value).astype(np.uint8)*255,size,interpolation=cv2.INTER_NEAREST)
        contours,_=cv2.findContours(region,cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_SIMPLE)
        for contour in contours:
            if cv2.contourArea(contour)>=.02*np.count_nonzero(large):
                cv2.drawContours(anchors,[contour],-1,255,1)
    return feature,anchors,values


def fit_models(source, target, policy=RegistrationPolicy()):
    """RANSAC estimates ordered by complexity; failures return empty hypotheses."""
    source=np.asarray(source,np.float32).reshape(-1,2);target=np.asarray(target,np.float32).reshape(-1,2)
    if len(source)!=len(target):
        raise InputError('Correspondence counts differ')
    if len(source)<4 or not np.isfinite(source).all() or not np.isfinite(target).all():
        return []
    cv2.setRNGSeed(policy.seed)
    candidates=[]
    for name,method in [('similarity',cv2.estimateAffinePartial2D),('affine',cv2.estimateAffine2D),('homography',cv2.findHomography)]:
        try:
            if name=='homography':
                matrix,inliers=method(source,target,cv2.RANSAC,3.)
            else:
                matrix,inliers=method(source,target,method=cv2.RANSAC,ransacReprojThreshold=3.)
                if matrix is not None:matrix=np.vstack([matrix,[0,0,1]])
            if matrix is not None and inliers is not None and np.isfinite(matrix).all() and abs(np.linalg.det(matrix))>1e-10:
                candidates.append((name,matrix,inliers.ravel().astype(bool)))
        except cv2.error:
            continue
    return candidates


def edge_quality(matrix, anchors, photo_edges):
    ys,xs=np.nonzero(anchors)
    if not len(xs):return {'edge_overlap':0.,'edge_median_px':None,'edge_in_bounds_fraction':0.}
    points=project_points(matrix,np.column_stack([xs,ys]))
    h,w=photo_edges.shape
    valid=(points[:,0]>=0)&(points[:,0]<w)&(points[:,1]>=0)&(points[:,1]<h)
    distance=cv2.distanceTransform((photo_edges==0).astype(np.uint8),cv2.DIST_L2,3)
    q=points[valid].astype(int)
    distances=distance[q[:,1],q[:,0]] if len(q) else np.array([])
    return {'edge_overlap':float(np.count_nonzero(distances<=3.)/len(points)),
            'edge_median_px':float(np.median(distances)) if len(distances) else None,
            'edge_in_bounds_fraction':float(valid.mean())}


def coarse_edge_search(anchors, edges):
    """Coarse scale/translation proposals then local translation refinement.

    Long-edge distance matching is intentionally only an uncertain search hint:
    background clutter or repeated panels can produce deceptively good scores.
    """
    ys,xs=np.nonzero(anchors)
    if len(xs)<20 or np.count_nonzero(edges)<20:return None
    x0,y0,x1,y1=xs.min(),ys.min(),xs.max()+1,ys.max()+1
    template=anchors[y0:y1,x0:x1]
    interior=np.zeros_like(template)
    contours,_=cv2.findContours(template,cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_SIMPLE)
    cv2.drawContours(interior,contours,-1,255,-1)
    interior=cv2.erode(interior,np.ones((9,9),np.uint8))
    factor=.5
    small=cv2.resize(edges,None,fx=factor,fy=factor,interpolation=cv2.INTER_NEAREST)
    distance=cv2.distanceTransform((small==0).astype(np.uint8),cv2.DIST_L2,3)
    trials=[]
    for scale in [.65,.8,.95,1.1,1.25,1.4]:
        t=cv2.resize(template,None,fx=scale*factor,fy=scale*factor,interpolation=cv2.INTER_AREA)
        if min(t.shape)<3 or t.shape[0]>=small.shape[0] or t.shape[1]>=small.shape[1] or not np.any(t):continue
        weights=(t>0).astype(np.float32)
        scores=cv2.matchTemplate(distance,weights,cv2.TM_CCORR)/weights.sum()
        inside=(cv2.resize(interior,(t.shape[1],t.shape[0]),interpolation=cv2.INTER_AREA)>0).astype(np.float32)
        if inside.sum():
            density=cv2.matchTemplate((small>0).astype(np.float32),inside,cv2.TM_CCORR)/inside.sum()
            scores += 40.*density
        score,_,loc,_=cv2.minMaxLoc(scores)
        matrix=np.array([[scale,0,loc[0]/factor-scale*x0],[0,scale,loc[1]/factor-scale*y0],[0,0,1.]])
        trials.append((score,matrix))
    if not trials:return None
    trials.sort(key=lambda x:x[0]);matrix=trials[0][1]
    # Explicit local search around coarse placement, leaving model unchanged.
    best=(-1.,matrix,None)
    for dy in [-8,-4,0,4,8]:
        for dx in [-8,-4,0,4,8]:
            trial=matrix.copy();trial[0,2]+=dx;trial[1,2]+=dy
            quality=edge_quality(trial,anchors,edges)
            if quality['edge_overlap']>best[0]:best=(quality['edge_overlap'],trial,quality)
    return {'matrix':best[1],'quality':best[2], 'coarse_distance_px':float(trials[0][0]/factor),
            'alternate_distance_gap_px':float((trials[1][0]-trials[0][0])/factor) if len(trials)>1 else None}


def register(cad, photo, labels, policy=RegistrationPolicy()):
    if labels.shape!=cad.pixels.shape[:2]:raise InputError('CAD/mask dimensions differ')
    cb,cg,cv,cs=normalize(cad,policy.max_side)
    pb,pg,pv,ps=normalize(photo,policy.max_side)
    feature,anchors,values=structure_masks(labels,(cg.shape[1],cg.shape[0]))
    feature=cv2.bitwise_and(feature,cv)
    edges=cv2.Canny(pg,60,150);edges[pv==0]=0
    # Long segments reduce fine carpet/fastener texture in coarse fallback.
    long_edges=np.zeros_like(edges)
    lines=cv2.HoughLinesP(edges,1,np.pi/180,40,minLineLength=35,maxLineGap=8)
    if lines is not None:
        for x0,y0,x1,y1 in lines[:,0]:cv2.line(long_edges,(x0,y0),(x1,y1),255,1)
    sift=cv2.SIFT_create(nfeatures=2500)
    k1,d1=sift.detectAndCompute(cg,feature);k2,d2=sift.detectAndCompute(pg,pv)
    matches=[]
    if d1 is not None and d2 is not None and len(d2)>=2:
        for pair in cv2.BFMatcher().knnMatch(d1,d2,k=2):
            if len(pair)==2 and pair[0].distance<.7*pair[1].distance:matches.append(pair[0])
    # Unique photo keypoint correspondences; avoid duplicate support.
    matches=sorted(matches,key=lambda m:m.distance)
    seen=set();unique=[]
    for m in matches:
        if m.trainIdx not in seen:unique.append(m);seen.add(m.trainIdx)
    source=np.float32([k1[m.queryIdx].pt for m in unique]).reshape(-1,2)
    target=np.float32([k2[m.trainIdx].pt for m in unique]).reshape(-1,2)
    attempts=[];accepted=None
    ys,xs=np.nonzero(anchors)
    probes=np.array([[xs.min(),ys.min()],[xs.max(),ys.min()],[xs.max(),ys.max()],[xs.min(),ys.max()]],float) if len(xs) else np.zeros((4,2))
    for name,matrix,inliers in fit_models(source,target,policy):
        try:
            quality=edge_quality(matrix,anchors,edges)
            n=int(inliers.sum())
            error=np.linalg.norm(project_points(matrix,source[inliers])-target[inliers],axis=1)
            coverage=float(cv2.contourArea(cv2.convexHull(source[inliers]))/max(1,np.count_nonzero(feature))) if n>=3 else 0.
            # Refit subsets; evaluate shifts at structural boundary probes, not just fitted points.
            rng=np.random.default_rng(policy.seed); shifts=[]
            for _ in range(8):
                indices=rng.choice(np.flatnonzero(inliers),max(4,int(n*.8)),replace=False) if n>=5 else []
                subset=[m for m in fit_models(source[indices],target[indices],policy) if m[0]==name] if len(indices) else []
                if subset:shifts.append(float(np.max(np.linalg.norm(project_points(subset[0][1],probes)-project_points(matrix,probes),axis=1))))
            stability=max(shifts) if len(shifts)==8 else None
            polygon=project_points(matrix,probes)
            area_ratio=abs(cv2.contourArea(polygon.astype(np.float32)))/max(1,abs(cv2.contourArea(probes.astype(np.float32))))
            good=(n>=policy.min_inliers and n/max(1,len(source))>=.4 and coverage>=policy.min_coverage
                  and np.median(error)<=3 and stability is not None and stability<=policy.max_stability_px
                  and quality['edge_overlap']>=policy.min_edge_overlap and quality['edge_in_bounds_fraction']>=.95
                  and .2<=area_ratio<=5 and cv2.isContourConvex(polygon.astype(np.float32)))
            attempt={'model':name,'inliers':n,'matches':len(source),'source_coverage':coverage,
                     'median_reprojection_px':float(np.median(error)) if len(error) else None,
                     'stability_max_px':stability,'accepted':bool(good),**quality}
            attempts.append(attempt)
            if good and accepted is None:accepted=(matrix,attempt)
        except (InputError,cv2.error,ValueError):
            attempts.append({'model':name,'accepted':False,'reason':'Degenerate projection or unstable fit'})
    fallback=None
    if accepted:
        work_matrix=accepted[0];status='ACCEPTED_STRUCTURAL';model=accepted[1]['model'];quality=accepted[1]
    else:
        fallback=coarse_edge_search(anchors,long_edges)
        work_matrix=fallback['matrix'] if fallback else None
        status='FALLBACK_SEARCH' if fallback else 'FAILED'
        model='coarse_similarity_search' if fallback else None
        quality=fallback['quality'] if fallback else {}
    original=np.linalg.inv(ps)@work_matrix@cs if work_matrix is not None else None
    return {'status':status,'model':model,'matrix_cad_to_real':original.tolist() if original is not None else None,
            'quality':quality,'attempts':attempts,'feature_matches':len(unique),'structural_label_values':values,
            'mapping_reliable':accepted is not None,'presence_inference_allowed':False,
            'reason':'Structural mapping only; depth/parallax and per-part visibility still require validation.' if accepted else
                     'No defensible global feature mapping. Edge hypothesis is only a broad local-search seed.' if fallback else
                     'Insufficient structural evidence; no projection available.',
            'fallback':{k:v for k,v in fallback.items() if k!='matrix'} if fallback else None,
            'working_cad_shape':list(cg.shape),'working_real_shape':list(pg.shape),
            'cad_scale':cs.tolist(),'real_scale':ps.tolist()}, (cb,pb,anchors,edges)
