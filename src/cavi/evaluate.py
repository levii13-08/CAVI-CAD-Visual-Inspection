"""Offline evaluation of saved reports. This module is never loaded for inspection."""
import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
from statistics import median


def manifest_json(path):
    data = path.read_bytes()
    encoding = "utf-16" if data.startswith((b"\xff\xfe",b"\xfe\xff")) else "utf-8-sig"
    return json.loads(data.decode(encoding))


def evaluate(root, summaries):
    observations = manifest_json(root/"docs/phase32_development_labels.json")["observations"]
    baseline = manifest_json(root/"outputs/phase4_evaluation.json")
    runs = {"phase4": [dict(row, category="washer" if "TestCase1"==row["case"] else "bolt")
                       for row in baseline]}
    timings = {}
    paths = {}
    structural = {}
    supplemental = manifest_json(root/"docs/final_structural_labels.json")["observations"]
    for path in summaries:
        summary=manifest_json(path)
        reports={}
        for case in summary["cases"]:
            for image in case:
                report_path=Path(image["directory"])/"report.json"
                report=manifest_json(report_path)
                reports[(report["case"],Path(report["image"]).name)]=(report,report_path)
        mode=next(iter(reports.values()))[0]["mode"]
        paths[mode]=[str(path) for _,path in reports.values()]
        timings[mode]={"median_image_seconds":median(r["elapsed_seconds"] for r,_ in reports.values()),
                       "run_seconds":summary["elapsed_seconds"]}
        rows=[]
        structural[mode]=[]
        for obs in supplemental:
            report,_=reports[(obs["case"],obs["image"])]
            row=next(r for r in report["items"] if r["mask_value"]==obs["mask_value"])
            structural[mode].append(dict(obs,predicted=row["status"]))
        for obs in observations:
            report,_=reports[(obs["case"],obs["image"])]
            row=next(r for r in report["items"] if r["mask_value"]==obs["mask_value"])
            cad=[c["dino_cad_cosine"] for c in row["candidates"] if c.get("dino_cad_cosine") is not None]
            sibling=[c["dino_sibling_cosine"] for c in row["candidates"] if c.get("dino_sibling_cosine") is not None]
            rows.append(dict(obs,predicted=row["status"],category=row["category"],
                             cad_similarity=max(cad,default=None),sibling_similarity=max(sibling,default=None)))
        runs[mode]=rows
    result={}
    for mode,rows in runs.items():
        matrix=defaultdict(Counter)
        categories=defaultdict(Counter)
        for row in rows:
            matrix[row["label"]][row["predicted"]]+=1
            categories[row["category"]][row["label"]+" → "+row["predicted"]]+=1
        decisive=sum(row["predicted"] in {"PRESENT","ABSENT"} for row in rows)
        result[mode]={"n":len(rows),"decisive_coverage":decisive/len(rows),
                      "confusion":matrix,"per_category":categories,"observations":rows,
                      "present_recall":matrix["PRESENT"]["PRESENT"]/sum(matrix["PRESENT"].values()),
                      "absent_recall":matrix["ABSENT"]["ABSENT"]/sum(matrix["ABSENT"].values()),
                      "present_precision":matrix["PRESENT"]["PRESENT"]/max(1,sum(r["predicted"]=="PRESENT" for r in rows)),
                      "false_presence":matrix["ABSENT"]["PRESENT"],"false_absence":matrix["PRESENT"]["ABSENT"]}
    return {"runs":result,"supplemental_structural":structural,"timings":timings,"reports":paths,
            "scope":"Development labels only. Related photos and development thresholds preclude independent accuracy."}


def visual_review(root, paths, baseline):
    labels = manifest_json(root/"docs/visual_correction_labels.json")

    def read_verdicts(report_paths):
        verdicts={}
        for path in report_paths:
            report=manifest_json(Path(path))
            for row in report["items"]:
                verdicts[(report["case"],Path(report["image"]).name,row["mask_value"])]=row["status"]
        return verdicts

    old=read_verdicts(manifest_json(baseline)["reports"]["classical"])
    review={}
    for mode,new_paths in paths.items():
        new=read_verdicts(new_paths)
        targets=[]
        for case,image,part,description in labels["confirmed_present"]:
            key=(case,image,part)
            targets.append({"case":case,"image":image,"mask_value":part,"location":description,
                            "expected":"PRESENT","before":old[key],"after":new[key]})
        preserved=[]
        for case,image,part,expected in labels["preserve"]:
            key=(case,image,part)
            preserved.append({"case":case,"image":image,"mask_value":part,"expected":expected,
                              "before":old[key],"after":new[key]})
        changes=[{"case":key[0],"image":key[1],"mask_value":key[2],"before":verdict,"after":new[key]}
                 for key,verdict in old.items() if new[key]!=verdict]
        review[mode]={"targets":targets,"preservation_checks":preserved,
                      "all_changed_verdicts":changes,
                      "previous_decisive_preserved":all(new[k]==v for k,v in old.items()
                                                        if v in {"PRESENT","ABSENT"})}
    return review


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root",type=Path,default=Path("."))
    parser.add_argument("--output",type=Path,default=Path("outputs/final_evaluation.json"))
    parser.add_argument("--visual-baseline",type=Path,
                        help="Previous completion evaluation for the offline visual corrections comparison.")
    parser.add_argument("summaries",nargs="+",type=Path)
    args=parser.parse_args()
    result=evaluate(args.root,args.summaries)
    if args.visual_baseline:
        result["visual_corrections"]=visual_review(args.root,result["reports"],args.visual_baseline)
    target=args.root/args.output
    target.write_text(json.dumps(result,indent=2),encoding="utf-8")
    print(target)
