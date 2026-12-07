"""Separate component outlines and collision-free label lanes."""

import cv2
import numpy as np


def reference_paths(item, washer):
    if not washer:
        return [np.asarray(path,np.int32) for path,h in zip(item.contours,item.hierarchy)
                if h[3]<0 and len(path)>=3]
    contours,_=cv2.findContours(item.binary_mask,cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_NONE)
    if not contours:
        return []
    outer=max(contours,key=cv2.contourArea)[:,0]
    hull=cv2.convexHull(outer)
    tolerance=max(2., .035*np.sqrt(item.area))
    valid=np.array([cv2.pointPolygonTest(hull,tuple(map(float,p)),True)<=tolerance for p in outer])
    offset=np.asarray(item.bbox[:2])
    if valid.all():
        return [np.vstack([outer,outer[0]])+offset]
    start=np.flatnonzero(~valid)[0]
    outer=np.roll(outer,-start,axis=0)
    valid=np.roll(valid,-start)
    breaks=np.flatnonzero(np.diff(valid))+1
    return [path+offset for path,flags in zip(np.split(outer,breaks),np.split(valid,breaks))
            if flags[0] and len(path)>=3]


def draw_paths(image, paths, color, *, closed=False):
    if paths:
        thickness=max(2,round(image.shape[1]/960))
        cv2.polylines(image,[np.rint(path).astype(np.int32) for path in paths],closed,
                      (21,24,26),thickness+3,cv2.LINE_AA)
        cv2.polylines(image,[np.rint(path).astype(np.int32) for path in paths],closed,
                      color,thickness,cv2.LINE_AA)


def label_spec(row, paths, box, color, approximate=False):
    kind={"bolt":"Head","nut":"Head","washer":"Washer","plate_or_housing":"Structure"}.get(
        row["category"],"Component")
    return {"text":f'{row["mask_value"]} {kind} | {row["status"]}'
                   + (" (approx.)" if approximate else ""),
            "paths":paths,"box":box,"color":color}


def draw_labels(image, entries):
    """Place labels by edge lane, leaving component contours visible."""
    height,width=image.shape[:2]
    font=cv2.FONT_HERSHEY_SIMPLEX
    margin=max(5,width//100)
    leader=max(1,width//1700)
    cards=[]
    for left in (True,False):
        lane=sorted((e for e in entries if ((e["box"][0]+e["box"][2])/2<width/2)==left),
                    key=lambda e:(e["box"][1]+e["box"][3])/2)
        if not lane:
            continue
        longest=max(len(e["text"]) for e in lane)
        scale=min(max(.35,width/2200), (height-2*margin)/(34*len(lane)),
                  (width*.43-2*margin)/(19*longest))
        if scale<=0:
            continue
        stroke=max(1,round(scale))
        pad=max(3,round(scale*6))
        dims=[cv2.getTextSize(e["text"],font,scale,stroke)[0] for e in lane]
        row_height=max(h for _,h in dims)+3*pad
        low=margin+row_height//2+round(120*width/4000)
        high=height-margin-row_height//2
        centers=[]
        for e in lane:
            desired=(e["box"][1]+e["box"][3])/2
            centers.append(int(max(low,desired,centers[-1]+row_height if centers else low)))
        for i in range(len(centers)-1,-1,-1):
            centers[i]=min(centers[i],high if i==len(centers)-1 else centers[i+1]-row_height)
        for entry,(tw,th),y in zip(lane,dims,centers):
            start=margin if left else width-margin-tw-2*pad
            end=start+tw+2*pad
            top=y-row_height//2
            color=entry["color"]
            x0,y0,x1,y1=entry["box"]
            axis=(end,y) if left else (start,y)
            if entry["paths"]:
                points=np.concatenate(entry["paths"])
                endpoint=tuple(np.rint(points[np.linalg.norm(points-axis,axis=1).argmin()]).astype(int))
            else:
                endpoint=(x0 if left else x1-1,(y0+y1)//2)
            cv2.line(image,axis,endpoint,(21,24,26),leader+3,cv2.LINE_AA)
            cv2.line(image,axis,endpoint,color,leader,cv2.LINE_AA)
            cards.append((entry["text"],(start,top),(end,top+row_height-2),
                          (start+pad,y+th//2),scale,stroke,color))
    for text,corner,opposite,origin,scale,stroke,color in cards:
        cv2.rectangle(image,corner,opposite,(21,24,26),-1)
        cv2.rectangle(image,corner,opposite,color,leader)
        cv2.putText(image,text,origin,font,scale,(247,248,249),stroke,cv2.LINE_AA)
