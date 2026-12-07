"""Bounded structural refinement; diagnostic hypotheses, never edge-only acceptance."""
import cv2
import numpy as np
from scipy.optimize import least_squares
from .registration import project_points


def refine_edges(initial, anchors, edges, model='affine'):
    ys,xs=np.nonzero(anchors)
    if len(xs)<20 or np.count_nonzero(edges)<20:return None
    points=np.column_stack([xs,ys])[::max(1,len(xs)//600)].astype(float)
    distance=cv2.distanceTransform((edges==0).astype(np.uint8),cv2.DIST_L2,3)
    # Transform is a small correction in target coordinates to the seed.
    p=project_points(initial,points);center=p.mean(axis=0);scale=max(np.ptp(p,axis=0).max(),1.)
    def matrix(z):
        delta=np.array([[1+z[0],z[1],z[2]],[z[3],1+z[4],z[5]],[z[6] if model=='homography' else 0,z[7] if model=='homography' else 0,1.]])
        norm=np.array([[1/scale,0,-center[0]/scale],[0,1/scale,-center[1]/scale],[0,0,1.]])
        return np.linalg.inv(norm)@delta@norm@initial
    def residual(z):
        q=project_points(matrix(z),points).astype(np.float32)
        dist=cv2.remap(distance,q[:,0].reshape(-1,1),q[:,1].reshape(-1,1),cv2.INTER_LINEAR,borderMode=cv2.BORDER_CONSTANT,borderValue=50).ravel()
        return np.r_[dist,z*3.]
    n=8 if model=='homography' else 6
    # Numerical image sampling needs finite-difference steps larger than remap quantization.
    def jac(z):
        base=residual(z);columns=[]
        for i in range(n):
            test=z.copy();test[i]+=.002;columns.append((residual(test)-base)/.002)
        return np.column_stack(columns)
    fit=least_squares(residual,np.zeros(n),jac=jac,bounds=(-.15,.15),loss='soft_l1',f_scale=3,max_nfev=100)
    result=matrix(fit.x)
    return result,{'initial_median_edge_px':float(np.median(residual(np.zeros(n))[:len(points)])),
                   'refined_median_edge_px':float(np.median(residual(fit.x)[:len(points)])),
                   'max_correction_px':float(np.linalg.norm(project_points(result,points)-p,axis=1).max()),
                   'model':model,'optimizer_success':bool(fit.success)}
