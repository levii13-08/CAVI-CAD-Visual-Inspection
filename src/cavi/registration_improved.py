"""Phase 3.1 experiments composed with, not replacing, Phase 3 registration."""
import time
import cv2
import numpy as np
from .features import patch_selection,match_patches
from .registration import register,normalize,structure_masks,fit_models,project_points,edge_quality,RegistrationPolicy
from .structural_refinement import refine_edges


def assess(matrix,source,target,anchors,feature,edges,policy=RegistrationPolicy()):
    """Use the Phase 3 gate constants, reporting original-coordinate errors upstream."""
    if len(source)<4 or not np.any(anchors):
        return {'inliers':0,'inlier_ratio':0.,'geometry_sane':False,'reason':'Insufficient correspondences or anchors'}
    residual=np.linalg.norm(project_points(matrix,source)-target,axis=1)
    keep=residual<=3.;n=int(keep.sum());ratio=n/max(1,len(source))
    coverage=float(cv2.contourArea(cv2.convexHull(source[keep].astype(np.float32)))/max(1,np.count_nonzero(feature))) if n>=3 else 0.
    quality=edge_quality(matrix,anchors,edges)
    ys,xs=np.nonzero(anchors)
    probes=np.array([[xs.min(),ys.min()],[xs.max(),ys.min()],[xs.max(),ys.max()],[xs.min(),ys.max()]],float)
    mapped=project_points(matrix,probes)
    area=abs(cv2.contourArea(mapped.astype(np.float32)))/max(1,abs(cv2.contourArea(probes.astype(np.float32))))
    sane=.2<=area<=5 and cv2.isContourConvex(mapped.astype(np.float32)) and np.linalg.det(matrix[:2,:2])>0
    return {'inliers':n,'inlier_ratio':ratio,'source_coverage':coverage,
            'median_reprojection_work_px':float(np.median(residual[keep])) if n else None,
            'geometry_sane':bool(sane),**quality}


def register_improved(cad,photo,labels,extractor,policy=RegistrationPolicy()):
    start=time.perf_counter()
    baseline,display=register(cad,photo,labels,policy)
    cb,pb,anchors,edges=display
    feature,_,_=structure_masks(labels,(cb.shape[1],cb.shape[0]))
    cadf=extractor.extract(cad);realf=extractor.extract(photo)
    structure=cv2.resize(feature,(cad.width,cad.height),interpolation=cv2.INTER_NEAREST)
    valid=np.ones(photo.pixels.shape[:2],np.uint8)
    if photo.channel_order=='BGRA':valid[photo.pixels[:,:,3]!=255]=0
    source,target,qualities=match_patches(cadf,realf,patch_selection(cadf,structure),patch_selection(realf,valid))
    cs=np.asarray(baseline['cad_scale']);ps=np.asarray(baseline['real_scale'])
    sw=project_points(cs,source);tw=project_points(ps,target)
    attempts=[];seeds=[]
    if baseline['matrix_cad_to_real'] is not None:
        seeds.append(('phase3',ps@np.asarray(baseline['matrix_cad_to_real'])@np.linalg.inv(cs)))
    for name,matrix,inliers in fit_models(sw,tw,policy):
        try:
            metrics=assess(matrix,sw,tw,anchors,feature,edges,policy)
            original=np.linalg.inv(ps)@matrix@cs
            errors=np.linalg.norm(project_points(original,source)-target,axis=1)
            keep=np.linalg.norm(project_points(matrix,sw)-tw,axis=1)<=3
            metrics['median_reprojection_original_px']=float(np.median(errors[keep])) if np.any(keep) else None
            metrics['matrix_cad_to_real']=original.tolist();metrics['model']=name
            # Subset refit stability uses the same max drift gate as Phase 3.
            rng=np.random.default_rng(policy.seed);shifts=[]
            ys,xs=np.nonzero(anchors);probes=np.array([[xs.min(),ys.min()],[xs.max(),ys.min()],[xs.max(),ys.max()],[xs.min(),ys.max()]])
            ids=np.flatnonzero(keep)
            if len(ids)>=5:
                for _ in range(8):
                    idx=rng.choice(ids,max(4,int(len(ids)*.8)),replace=False)
                    fits=[m for m in fit_models(sw[idx],tw[idx],policy) if m[0]==name]
                    if fits:shifts.append(float(np.linalg.norm(project_points(fits[0][1],probes)-project_points(matrix,probes),axis=1).max()))
            metrics['stability_max_work_px']=max(shifts) if len(shifts)==8 else None
            metrics['accepted']=bool(metrics['geometry_sane'] and metrics['inliers']>=policy.min_inliers
                and metrics['inlier_ratio']>=.4 and metrics['source_coverage']>=policy.min_coverage
                and metrics['edge_overlap']>=policy.min_edge_overlap and metrics['edge_in_bounds_fraction']>=.95
                and metrics['stability_max_work_px'] is not None and metrics['stability_max_work_px']<=policy.max_stability_px)
            attempts.append(metrics)
            if metrics['geometry_sane'] and metrics['source_coverage']>=.1:seeds.append(('dino_'+name,matrix))
        except (ValueError,cv2.error):attempts.append({'model':name,'accepted':False,'reason':'degenerate geometry'})
    candidates=[]
    for seed_name,seed in seeds:
        for model in ['affine','homography']:
            refined=refine_edges(seed,anchors,edges,model)
            if refined:
                matrix,metrics=refined
                metrics.update(edge_quality(matrix,anchors,edges))
                metrics.update({'seed':seed_name,'model':model,'matrix_cad_to_real':(np.linalg.inv(ps)@matrix@cs).tolist()})
                candidates.append(metrics)
    result=dict(baseline)
    # Keep edge-refined results provisional even if edge scores are excellent.
    best=None
    for candidate in candidates:
        if candidate['seed']!='phase3':continue
        if candidate['edge_in_bounds_fraction']>=.95 and candidate['refined_median_edge_px']<candidate['initial_median_edge_px']:
            if best is None or candidate['edge_overlap']>best['edge_overlap']+.02:best=candidate
    accepted=next((m for m in attempts if m.get('accepted')),None)
    if accepted:
        # Patch centers quantize localization. A zero fitting error cannot certify
        # a subpatch transform. Retain as a better coarse seed, not trusted mapping.
        result.update(matrix_cad_to_real=accepted['matrix_cad_to_real'],status='FALLBACK_SEARCH',model='dino_'+accepted['model'],mapping_reliable=False,quality=accepted)
    elif best:
        result.update(matrix_cad_to_real=best['matrix_cad_to_real'],model='edge_refined_'+best['model'],quality=best,status='FALLBACK_SEARCH',mapping_reliable=False)
    regions=[]
    for value in baseline['structural_label_values']:
        idx=(labels[np.clip(source[:,1].astype(int),0,labels.shape[0]-1),np.clip(source[:,0].astype(int),0,labels.shape[1]-1)]==value) if len(source) else np.zeros(0,bool)
        fits=fit_models(sw[idx],tw[idx],policy)
        regions.append({'mask_value':value,'correspondences':int(idx.sum()),
                        'max_ransac_inliers':max((int(f[2].sum()) for f in fits),default=0),
                        'enabled':False,'reason':'Evaluation only; separate planes/held-out improvement not established.'})
    result.update({'phase':'3.1','feature_gate_passed':accepted is not None,
                   'reason':'Improved coarse search seed only. Patch-grid quantization or insufficient inliers prevents defensible precise global registration.',
                   'localization_resolution_px':{'cad_patch_size':[cad.width/cadf.grid[1],cad.height/cadf.grid[0]],
                       'real_patch_size':[photo.width/realf.grid[1],photo.height/realf.grid[0]],
                       'warning':'Patch-center residual and refit stability can be zero under grid locking; not pixel-level accuracy.'},
                   'dino':{'provenance':extractor.provenance,'correspondences':len(source),
                   'source_points':source.tolist(),'target_points':target.tolist(),'quality':qualities,'attempts':attempts},
                   'structural_refinement':candidates,'phase3_baseline':baseline,
                   'registration_seconds':time.perf_counter()-start,
                   'region_wise':regions})
    return result,display
