"""Offline landmark audit. Annotations never enter registration fitting/selection."""
import argparse
import json
from pathlib import Path
import numpy as np
from .registration import project_points


def landmark_error(matrix,source,target):
    source=np.asarray(source,float);target=np.asarray(target,float)
    if source.shape!=target.shape or source.ndim!=2 or source.shape[1]!=2 or len(source)<3:
        raise ValueError('Require at least three paired xy landmarks')
    errors=np.linalg.norm(project_points(matrix,source)-target,axis=1)
    return {'errors_px':errors.tolist(),'mean_px':float(errors.mean()),'median_px':float(np.median(errors)),
            'max_px':float(errors.max())}


def evaluate(root):
    annotations=json.loads((root/'docs/phase31_landmarks.json').read_text())
    rows=[]
    for row in annotations['items']:
        runs=root/'outputs/diagnostics/registration31'/row['case']/Path(row['image']).stem
        path=sorted(runs.glob('*/registration.json'))[-1]
        report=json.loads(path.read_text())
        records={}
        candidates=[('phase3',report['phase3_baseline']['matrix_cad_to_real']),('selected',report['matrix_cad_to_real'])]
        candidates += [(r['seed']+'_'+r['model'],r['matrix_cad_to_real']) for r in report['structural_refinement']]
        for name,matrix in candidates:
            if matrix is not None:records[name]=landmark_error(matrix,row['cad_xy'],row['real_xy'])
        rows.append({'case':row['case'],'image':row['image'],'registration_report':str(path),
            'status':report['status'],'method':report['model'],'correspondences':report['dino']['correspondences'],
            'seconds':report['registration_seconds'],'annotation_uncertainty_px':row['annotation_uncertainty_px'],
            'landmark_results':records})
    return {'coordinate_system':'original image pixels','caveat':annotations['usage'],'items':rows}


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--root',type=Path,default=Path('.'))
    args=parser.parse_args();root=args.root.resolve();report=evaluate(root)
    output=root/'outputs/diagnostics/registration31/comparison.json'
    output.write_text(json.dumps(report,indent=2),encoding='utf-8')
    for row in report['items']:
        print(row['case'],row['image'],{k:round(v['mean_px'],2) for k,v in row['landmark_results'].items()})
