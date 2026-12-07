"""Align major CAD surfaces to direction-compatible photo boundaries."""
import cv2
import numpy as np


class StructuralVerifier:
    def __init__(self, image):
        height, width = image.shape[:2]
        self.scale = min(1., 1100/max(height, width))
        gray = cv2.cvtColor(image[:, :, :3], cv2.COLOR_BGR2GRAY)
        gray = cv2.resize(gray, None, fx=self.scale, fy=self.scale, interpolation=cv2.INTER_AREA)
        edges = cv2.Canny(gray, 28, 85)
        if image.shape[2] == 4:
            opaque = cv2.resize(image[:,:,3], (gray.shape[1],gray.shape[0]), interpolation=cv2.INTER_AREA)
            edges[opaque != 255] = 0
        dx = abs(cv2.Sobel(gray,cv2.CV_32F,1,0))
        dy = abs(cv2.Sobel(gray,cv2.CV_32F,0,1))
        self.maps = [cv2.distanceTransform((~((edges>0)&axis)).astype(np.uint8),cv2.DIST_L2,3)
                     for axis in (dx>=.7*dy,dy>=.7*dx)]
        self.shape = (height,width)

    def measure(self,item):
        contours,_ = cv2.findContours(item.binary_mask,cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_NONE)
        if not contours:
            return None
        outline = max(contours,key=cv2.contourArea)[:,0].astype(float) + item.bbox[:2]
        if len(outline)<32:
            return None
        tangent=np.roll(outline,-8,axis=0)-np.roll(outline,8,axis=0)
        stride=max(1,len(outline)//500)
        points=outline[::stride]*self.scale
        vertical=np.abs(tangent[::stride,1])>=np.abs(tangent[::stride,0])
        lo,hi=points.min(axis=0),points.max(axis=0)
        center=(lo+hi)/2
        normalized=(points-center)/np.maximum(1,(hi-lo)/2)
        groups = np.where(vertical, (normalized[:,0]>0).astype(int),
                          2+(normalized[:,1]>0).astype(int))

        def fit(offset):
            placed=points+offset
            distances=np.empty(len(points),np.float32)
            for distance,selection in zip(self.maps,(vertical,~vertical)):
                if not selection.any():
                    continue
                coords=placed[selection].astype(np.float32)
                distances[selection]=cv2.remap(distance,coords[:,0,None],coords[:,1,None],
                    cv2.INTER_LINEAR,borderMode=cv2.BORDER_CONSTANT,borderValue=40).ravel()
            return float(np.minimum(distances,10).mean()), distances

        radius=int(np.clip(round(.045*min(hi-lo)),4,22))
        coarse=range(-radius,radius+1,3)
        best=min(((x,y) for x in coarse for y in coarse),
                 key=lambda shift:fit(shift)[0]+.018*np.linalg.norm(shift))
        fine=[(best[0]+x,best[1]+y) for x in range(-2,3) for y in range(-2,3)]
        offset=min(fine,key=lambda shift:fit(shift)[0]+.018*np.linalg.norm(shift))
        _, distances=fit(offset)
        tolerance=float(np.clip(.032*min(hi-lo),3,10))
        agreement=[float(np.mean(distances[groups==i]<=tolerance)) if np.count_nonzero(groups==i)>=10 else 0.
                   for i in range(4)]
        coverage=float(np.mean(distances<=tolerance))
        aligned=np.rint(outline+np.asarray(offset)/self.scale).astype(np.int32)
        x0,y0=aligned.min(axis=0);x1,y1=aligned.max(axis=0)+1
        height,width=self.shape
        in_frame=0<=x0<x1<=width and 0<=y0<y1<=height
        verified=in_frame and coverage>=.62 and min(agreement)>=.35 and max(map(abs,offset))<=radius
        simplified=cv2.approxPolyDP(aligned.reshape(-1,1,2),2.0,True)[:,0]
        return {"verified":bool(verified),"coverage":coverage,"side_agreement":agreement,
                "tolerance_px":tolerance/self.scale,"offset_px":[v/self.scale for v in offset],
                "median_boundary_distance_px":float(np.median(distances)/self.scale),
                "bbox":[int(x0),int(y0),int(x1),int(y1)],
                "contour":simplified.tolist()}


def observed_edge_segments(contours, offset, edges, diameter, *, closed=True):
    """Follow observed edges near a fitted hardware boundary, preserving gaps."""
    radius = max(2, min(7, round(.03*diameter)))
    segments, matched, total = [], 0, 0
    height,width=edges.shape
    for contour in contours:
        points=np.asarray(contour,dtype=float)+offset
        if len(points)<3:
            continue
        current=[]
        pairs=zip(points,np.roll(points,-1,axis=0)) if closed else zip(points[:-1],points[1:])
        for a,b in pairs:
            vector=b-a
            length=np.linalg.norm(vector)
            if length<1:
                continue
            normal=np.array([-vector[1],vector[0]])/length
            for point in np.linspace(a,b,max(1,round(length/3)),endpoint=False):
                total+=1
                offsets=[0]+[v for step in range(1,radius+1) for v in (-step,step)]
                coords=np.rint(point+np.outer(offsets,normal)).astype(int)
                hit=next(([int(x),int(y)] for x,y in coords if 0<=x<width and 0<=y<height and edges[y,x]),None)
                if hit is None or (current and np.linalg.norm(np.subtract(current[-1],hit))>2*radius+4):
                    if len(current)>=3:
                        segments.append(current)
                    current=[]
                if hit is not None:
                    current.append(hit)
                    matched+=1
        if len(current)>=3:
            segments.append(current)
    return segments, matched/max(1,total)
