import json
import subprocess
import sys
from pathlib import Path


def test_classical_cli_all_images(project_root):
    process=subprocess.run([sys.executable,"-m","cavi","inspect","--root",str(project_root)],
                           capture_output=True,text=True,timeout=180)
    assert process.returncode==0,process.stderr
    result=json.loads(process.stdout)
    reports=[image for case in result["cases"] for image in case]
    assert len(reports)==5
    for image in reports:
        directory=Path(image["directory"])
        report=json.loads((directory/"report.json").read_text())
        assert len(report["items"])==32
        assert len({r["part_id"] for r in report["items"]})==32
        assert (directory/"real.png").is_file() and (directory/"cad.png").is_file()
        assert len((directory/"report.csv").read_text().splitlines())==33
        assert all(r["status"] in {"PRESENT","ABSENT","UNCERTAIN","NOT_VERIFIABLE"} for r in report["items"])
        assert not report["prior"]["reliable"]
        assert not report["assembly_complete"]
