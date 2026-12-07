from types import SimpleNamespace

import cv2
import numpy as np

from cavi.fastener import verify_washer_rim


def test_rim_requires_evidence_outside_head_and_across_sectors():
    photo = np.full((220,240,3),90,np.uint8)
    expected = np.zeros(photo.shape[:2], np.uint8)
    cv2.ellipse(expected,(115,110),(52,44),12,0,360,255,-1)
    corners = cv2.ellipse2Poly((121,112),(33,32),15,0,360,60)
    cv2.fillConvexPoly(expected,corners,0)
    x,y,w,h = cv2.boundingRect(expected)
    washer = SimpleNamespace(bbox=(x,y,x+w,y+h),binary_mask=expected[y:y+h,x:x+w])
    head = {"center":[121,112],"evidence":{"observed_contours":[corners.tolist()],
                                           "contour_offset":[0,0]}}
    head_box = (88,80,154,144)
    cv2.fillConvexPoly(photo,corners,(188,188,188))
    # Bright head and one unrelated long line are insufficient.
    cv2.line(photo,(20,69),(220,69),(48,48,48),2)
    assert verify_washer_rim(photo,washer,head,head_box) is None

    photo[:] = 90
    cv2.ellipse(photo,(118,112),(53,41),19,0,360,(142,142,142),-1)
    cv2.fillConvexPoly(photo,corners,(188,188,188))
    photo[146:] = 90  # Part of the bottom arc is unavailable.
    fit = verify_washer_rim(photo,washer,head,head_box)
    assert fit and fit["rim_sectors"]>=4 and fit["edge_segments"]
    assert np.linalg.norm(np.subtract(fit["center"],[118,112]))<=9
