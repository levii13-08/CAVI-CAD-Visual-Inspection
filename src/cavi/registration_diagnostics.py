"""Export registration evidence without changing input images or inventory."""
from dataclasses import asdict
from datetime import datetime,timezone
import hashlib
import json
import logging
from uuid import uuid4

import cv2
import numpy as np

from .data_loader import load_image,load_parts
from .inventory import _save
from .mask_parser import decode_mask,extract_parts
from .registration import RegistrationPolicy,register,project_box
from .schemas import InputError


def export_registration(case,root,policy=RegistrationPolicy(),extractor=None):
    root=root.resolve()
    if root.is_relative_to(case.directory.parent.resolve()):
        raise InputError('Registration output root must be outside the dataset')
    cad=load_image(case.cad);labels=decode_mask(load_image(case.mask))
    parts=load_parts(case.mapping,case.mapping_key)
    boxes=[{'part_id':i.part_id,'part_name':i.part_name,'instance_id':i.instance_id,
            'mask_value':i.mask_value,'reference_status':i.status,'cad_bbox':i.bbox}
           for i in extract_parts(case.name,parts,labels,cad)]
    results=[]
    for path in case.inspections:
        photo=load_image(path)
        if extractor is None:
            result,display=register(cad,photo,labels,policy)
        else:
            from .registration_improved import register_improved
            result,display=register_improved(cad,photo,labels,extractor,policy)
        cb,pb,anchors,edges=display
        run=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'_'+uuid4().hex[:10]
        directory=root/'outputs'/'diagnostics'/('registration31' if extractor else 'registration')/case.name/path.stem/run
        directory.mkdir(parents=True,exist_ok=False)
        before=cv2.addWeighted(pb,.6,cv2.resize(cb,(pb.shape[1],pb.shape[0])),.4,0)
        _save(directory/'before_unregistered.png',before)
        _save(directory/'structural_anchors.png',anchors)
        _save(directory/'real_edges.png',edges)
        if 'dino' in result:
            matches_image=np.zeros((max(cb.shape[0],pb.shape[0]),cb.shape[1]+pb.shape[1],3),np.uint8)
            matches_image[:cb.shape[0],:cb.shape[1]]=cb
            matches_image[:pb.shape[0],cb.shape[1]:]=pb
            from .registration import project_points
            sp=project_points(result['cad_scale'],result['dino']['source_points'])
            tp=project_points(result['real_scale'],result['dino']['target_points'])
            for index,(s,t) in enumerate(zip(sp,tp)):
                color=tuple(int(v) for v in np.random.default_rng(index).integers(50,256,3))
                cv2.line(matches_image,tuple(s.astype(int)),(int(t[0])+cb.shape[1],int(t[1])),color,1)
            _save(directory/'dino_correspondences.png',matches_image)
        after=pb.copy();projections=[]
        matrix=result['matrix_cad_to_real']
        if matrix is not None:
            working=np.asarray(result['real_scale'])@np.asarray(matrix)@np.linalg.inv(np.asarray(result['cad_scale']))
            warped=cv2.warpPerspective(cb,working,(pb.shape[1],pb.shape[0]))
            warped_mask=cv2.warpPerspective((np.any(cb>0,axis=2)*255).astype(np.uint8),working,(pb.shape[1],pb.shape[0]))
            blend=cv2.addWeighted(pb,.6,warped,.4,0);after[warped_mask>0]=blend[warped_mask>0]
            outline=cv2.warpPerspective(anchors,working,(pb.shape[1],pb.shape[0]))
            after[outline>0]=(0,255,255)
        for item in boxes:
            row={**item,'real_projection':None,'search_window':None,
                 'projection_reliable_for_absence':False,'presence_status':'NOT_EVALUATED'}
            if matrix is not None and item['cad_bbox'] is not None:
                try:
                    row['real_projection']=project_box(matrix,item['cad_bbox'],photo.pixels.shape)
                    b=row['real_projection']['clipped_bbox']
                    # Enlarged local window is a search domain, never a detected box.
                    margin=max(photo.width,photo.height)*(.04 if result['mapping_reliable'] else .15)
                    row['search_window']=[max(0,b[0]-margin),max(0,b[1]-margin),min(photo.width,b[2]+margin),min(photo.height,b[3]+margin)]
                except ValueError:
                    row['projection_error']='Invalid projection; no usable region'
            projections.append(row)
        cv2.putText(after,result['status']+' - DIAGNOSTIC ONLY',(10,25),cv2.FONT_HERSHEY_SIMPLEX,.55,(0,0,255),2)
        _save(directory/'after_hypothesis.png',after)
        result.update({'case':case.name,'inspection':str(path),'policy':asdict(policy),'parts':projections,
                       'coordinate_convention':'matrix maps original CAD xy to original real xy; diagnostic images resized only',
                       'source_sha256':{str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in [case.cad,case.mask,case.mapping,path]}})
        (directory/'registration.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
        logging.getLogger('cavi').info('Registration %s/%s: %s, matches=%d, quality=%s, output=%s',case.name,path.name,result['status'],result['feature_matches'],result['quality'],directory)
        results.append({'image':str(path),'status':result['status'],'directory':str(directory)})
    return {'case':case.name,'images':results}
