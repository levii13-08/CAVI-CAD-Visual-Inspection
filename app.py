"""Streamlit front end for the same CAVI engine used by the CLI."""
import json
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory

import streamlit as st

from cavi.config import ProjectConfig
from cavi.data_loader import discover_cases, read_json
from cavi.pipeline import inspect_case
from cavi.schemas import InputError, InspectionCase

ROOT = Path(__file__).resolve().parent
st.set_page_config(page_title="CAVI | Assembly Inspection", layout="wide")
st.title("CAVI · Assembly Inspection")
st.caption("CAD-guided visual inspection")

source = st.sidebar.radio("Input source", ["Supplied cases", "Upload inputs"],
                          index=0 if (ROOT / "dataset").is_dir() else 1)
mode = st.sidebar.selectbox("Inspection mode", ["classical", "hybrid"],
                            format_func=lambda mode: "Classical CPU" if mode == "classical" else "Classical + DINOv2 evidence")
if source == "Supplied cases":
    cases = discover_cases(ProjectConfig.from_root(ROOT))
    by_name = {case.name: case for case in cases}
    case = by_name[st.sidebar.selectbox("Assembly", list(by_name))]
    photos = {path.name: path for path in case.inspections}
    photo = st.sidebar.selectbox("Inspection image", list(photos))
    selected = replace(case, inspections=(photos[photo],))
    ready = True
else:
    photo = st.sidebar.file_uploader("Real photo", type=["png","jpg","jpeg","bmp","tif","tiff"])
    cad = st.sidebar.file_uploader("CAD reference", type=["png","jpg","jpeg","bmp","tif","tiff"])
    mask = st.sidebar.file_uploader("CAD stencil", type=["png","bmp"])
    mapping = st.sidebar.file_uploader("Stencil mapping", type=["json"])
    ready = all(item is not None for item in (photo,cad,mask,mapping))
    if not ready:
        st.info("Upload a real photo, CAD reference, stencil and mapping to start.")

if st.sidebar.button("Run inspection", type="primary", disabled=not ready):
    st.session_state.pop("inspection", None)
    try:
        with st.spinner("Inspecting assembly…"), TemporaryDirectory(prefix="cavi_") as temporary:
            work = Path(temporary)
            if source == "Upload inputs":
                paths = [work/name for name in ("photo","cad","mask","mapping.json")]
                for path, upload in zip(paths,(photo,cad,mask,mapping)):
                    path.write_bytes(upload.getvalue())
                keys = read_json(paths[3])
                if not isinstance(keys,dict) or len(keys)!=1:
                    raise InputError("The mapping must contain one top-level stencil key.")
                selected = InspectionCase("Custom",work,paths[1],paths[2],paths[3],
                                          (paths[0],),next(iter(keys)),"User-selected inputs")
            result = inspect_case(selected, ROOT, mode=mode, output_root=work/"results")[0]
            folder = Path(result["directory"])
            files = {name:(folder/name).read_bytes() for name in (
                "report.json","report.csv","real.png","cad.png","comparison.png")}
            files["original_real"] = selected.inspections[0].read_bytes()
            files["original_cad"] = selected.cad.read_bytes()
            st.session_state["inspection"] = files
    except (InputError,OSError,ValueError) as error:
        st.error(str(error))

files = st.session_state.get("inspection")
if files:
    report=json.loads(files["report.json"])
    st.subheader(f'{report["case"]} · {Path(report["image"]).name}')
    statuses = ["PRESENT","ABSENT","UNCERTAIN","NOT_VERIFIABLE"]
    columns=st.columns(5)
    columns[0].metric("Expected",len(report["items"]))
    for column,status in zip(columns[1:],statuses):
        column.metric(status.replace("_"," ").title(),sum(row["status"]==status for row in report["items"]))
    st.caption(f'Inspection time {report["elapsed_seconds"]:.2f} s · {report["mode"]}')
    if report["ai"]["error"]:
        st.warning("DINOv2 unavailable. Classical evidence was used. "+report["ai"]["error"])
    annotated, originals, components = st.tabs(["Inspection overlays","Source images","Components"])
    with annotated:
        st.image(files["comparison.png"],caption="Real inspection · CAD reference",width="stretch")
    with originals:
        left,right=st.columns(2)
        left.image(files["original_real"],caption="Real",width="stretch")
        right.image(files["original_cad"],caption="CAD",width="stretch")
    with components:
        shown=st.multiselect("Verdicts",statuses,default=statuses)
        rows=[row for row in report["items"] if row["status"] in shown]
        st.dataframe([{key:row[key] for key in ("mask_value","part_name","category","status","reason")}
                      for row in rows],hide_index=True,width="stretch")
        if rows:
            by_label={f'{r["mask_value"]} · {r["part_name"]}':r for r in rows}
            row=by_label[st.selectbox("Component evidence",list(by_label))]
            from PIL import Image
            import io
            observed=row["observed_region"] or row["expected_region"]
            for column,key,box in zip(st.columns(2),["original_real","original_cad"],
                                      [observed["bbox"] if observed else None,row["cad_bbox"]]):
                if box:
                    column.image(Image.open(io.BytesIO(files[key])).crop(box),caption=key.replace("_"," "))
            st.json(row,expanded=False)
    for column,name in zip(st.columns(5),["report.json","report.csv","real.png","cad.png","comparison.png"]):
        column.download_button(name,files[name],file_name=name)
