# CAVI — CAD-Guided Visual Inspection

CAVI compares an assembly photograph with a CAD render and a labeled stencil to
report evidence for expected components. It includes a Python inspection engine,
a command line interface, and a Streamlit application for reviewing results.

The default classical pipeline runs on CPU without model downloads or a paid
service. Optional DINOv2 features provide diagnostic appearance scores; final
verdicts currently come from the classical evidence rules.

## Features

- Validate image inputs, case manifests, stencil values, and component mappings.
- Extract a CAD component inventory while retaining unsupported and ambiguous items.
- Search for hardware using contour alignment, local contrast, texture, and geometry.
- Verify major surfaces and partially visible washer rims with photo-edge evidence.
- Assign candidates to components and report reasons for each verdict.
- Review separate head and washer annotations, source images, and component evidence.
- Export JSON, CSV, annotated real/CAD images, and a side-by-side comparison.

## Quick start

Requires **Python 3.10 or newer**. Run commands from the repository root.

```sh
git clone https://github.com/levii13-08/CAVI-CAD-Visual-Inspection.git
cd CAVI-CAD-Visual-Inspection
python -m venv .venv
```

Activate the environment:

```powershell
# Windows PowerShell
.\.venv\Scripts\Activate.ps1
```

```sh
# Linux / macOS
source .venv/bin/activate
```

Install and launch:

```sh
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python -m streamlit run app.py
```

Open the local URL printed by Streamlit. A fresh clone starts in **Upload inputs**
mode because the original dataset is distributed separately. Upload a real photo,
CAD render, stencil mask, and JSON component mapping, then click **Run inspection**.

The dashboard provides verdict counts, annotated overlays, original images,
verdict filters, per-component evidence and five downloadable report files.
With the local dataset installed, **Supplied cases** also becomes available.

## Inputs and case configuration

Each inspection needs four input roles:

| Input | Purpose |
| --- | --- |
| Real photograph | Assembly view to inspect |
| CAD render | Reference geometry and appearance |
| Stencil mask | Encoded component regions aligned with the CAD render |
| JSON mapping | Association between stencil values and expected component names |

The verified stencil convention uses uint8 red-channel label values with an
opaque fourth byte when present. CAD and stencil dimensions must match. The
loader decodes supported PNG, BMP, JPEG and TIFF inputs by contents and rejects
unsupported formats explicitly. The dashboard restricts upload extensions to
its supported input choices. Do not resize or recolor stencil masks.

A mapping contains one top-level stencil key and a list of entries:

```json
{
  "mask.bmp": [
    {"NodeId": 0, "Name": "Bolt", "StencilValue": 1},
    {"NodeId": 1, "Name": "Washer", "StencilValue": 2}
  ]
}
```

Stencil values must be unique positive integers. Names and node IDs may repeat.
A mapping entry is an expected identity, not proof that the part is visible.

For CLI processing, place original files under `dataset/<case>/` and create
`config/cases/<case>.json`. For example:

```json
{
  "version": 1,
  "case": "ExampleCase",
  "cad": "cad.png",
  "mask": "mask.bmp",
  "mapping": "parts.json",
  "inspections": ["photo.png"],
  "mapping_key": "mask.bmp",
  "role_evidence": "File roles verified against the supplied CAD and photo."
}
```

Paths are relative to the case folder and must stay inside it. Every file in the
case must have an explicit role. Use the supplied manifests as working examples.
The original TestCase1 and TestCase2 files are **not included in Git**; obtain
them separately and preserve the filenames referenced by their manifests.

## Command line usage

After installing the package and preparing local cases:

```sh
python -m cavi validate --root .
python -m cavi inventory --root .
python -m cavi inspect --root . --mode classical
```

| Command | Result |
| --- | --- |
| `validate` | Input metadata and schema validation |
| `inventory` | Component masks, ROI crops and inventory diagnostics |
| `inspect` | Component verdicts and report exports |
| `register` | Classical registration diagnostics |
| `register31` | Registration diagnostics using optional DINOv2 features |

Use `python -m cavi --help` for options. Common flags include `--root`,
`--log-level DEBUG`, `--mode` and `--device`. Validation and inspection commands
print JSON summaries to stdout, diagnostics to stderr and logs under `logs/`.
Handled input or I/O errors return exit code 2; successful commands return 0.

## How inspection works

```mermaid
flowchart LR
    A[Photo, CAD, stencil and mapping] --> B[Validate and extract inventory]
    B --> C[Spatial hints and candidate search]
    C --> D[Boundary, contrast, texture and site evidence]
    D --> E[Unique candidate assignment]
    E --> F[Component verdicts and reasons]
    F --> G[Streamlit review and CLI exports]
    C --> H[Optional DINOv2 appearance scores]
    H --> G
```

The engine searches around CAD-derived locations and checks candidate boundaries
against photo edges. Local brightness, texture, expected-site evidence and
assignment constraints help distinguish plausible matches from neighboring parts.
Secondary checks verify distributed washer-rim support outside a matched head.
Structural surfaces use direction-compatible boundary evidence.

The default location prior assumes matching image grids. Different grids require
a validated prior for meaningful localization; unsupported cases abstain.
Registration diagnostics retain fallback/search status when evidence does not
justify a reliable transform.

## Understanding results

| Verdict | Meaning |
| --- | --- |
| `PRESENT` | Available evidence meets the implemented presence rules |
| `ABSENT` | Observable expected-site evidence supports absence within the searched region |
| `UNCERTAIN` | Evidence is insufficient, ambiguous or contradictory |
| `NOT_VERIFIABLE` | The available reference/input support cannot verify the component |

An absence verdict is local to the observable image region and search coverage.
It does not establish physical absence throughout the assembly. Labels marked
`approx` indicate approximate localization. Review the component reasons and
evidence alongside overlays; scores are measurements rather than calibrated
probabilities. An assembly is marked complete only when every expected row is
`PRESENT`.

CLI inspection exports are created under:

```text
outputs/<case>/<image-stem>/<unique-run>/
├── report.json       # Evidence, verdicts, reasons, coordinates and source hashes
├── report.csv        # Component summary
├── real.png          # Annotated photograph
├── cad.png           # Annotated CAD reference
└── comparison.png    # Side-by-side panels
```

The dashboard makes these files available as downloads for the current run.
Inventory and registration diagnostics use `outputs/diagnostics/`.

## Optional DINOv2 setup

Install PyTorch through the registration extra and provision the project cache:

```sh
python -m pip install -e '.[registration]'
python -m cavi.features --download --root .
python -m cavi inspect --root . --mode hybrid
```

The download command retrieves pinned Meta DINOv2 code and weights. Subsequent
runs use the local cache offline. Review the upstream license and model card
before redistributing model assets. Use a compatible CUDA PyTorch installation
and `--device cuda` for GPU execution.

Inspection modes are `classical`, `cad`, `sibling` and `hybrid`; the latter three
add CAD, sibling, or combined appearance evidence. These scores are diagnostic
and do not alter verdicts. If optional model initialization fails during
inspection, the engine records the reason and falls back to classical evidence.
The dashboard exposes classical and hybrid modes.

## Dependencies and configuration

`pyproject.toml` defines package metadata and dependency ranges;
`requirements.txt` installs the local package with its dashboard extra.

| Dependency group | Packages |
| --- | --- |
| Core | NumPy, OpenCV, Pillow, SciPy |
| `dashboard` extra | Streamlit |
| `test` extra | pytest |
| `registration` extra | PyTorch |

`config/classical.json` controls candidate scales, angles, search radii and
evidence thresholds. `config/reference_categories.json` defines category name
patterns. Case manifests live in `config/cases/`. Thresholds are development
settings, not calibrated guarantees for new assemblies.

## Tests and evaluation

Run the synthetic unit suite without the original dataset:

```sh
python -m pip install -e '.[dashboard,test]'
python -m pytest tests/unit -q
```

Dataset integration tests need the separately supplied original files. Full
regression testing also requires the optional model dependency and cache:

```sh
python -m pip install -e '.[dashboard,test,registration]'
python -m cavi.features --download --root .
python -m pytest -q
```

On systems with unrelated global pytest plugins, set
`PYTEST_DISABLE_PLUGIN_AUTOLOAD=1` before running the suite. Tests cover input
validation, masks, geometry, candidate assignment, washer rims, CLI exports,
registration and the Streamlit workflow. Pytest uses the ignored `.pytest_tmp/`
directory to keep Windows temporary paths short.

The latest focused verification before this README update passed **67 tests**
(unit tests plus classical-report integration). The documented full visual
correction run passed **73 tests**; see the
[test and evaluation report](docs/TEST_RESULTS.md#final-visual-corrections) for
its setup, per-image verdicts and historical comparisons.

Evaluation uses two related assemblies and edited photographs, including labels
used during development. It does not establish independent accuracy or
performance on unseen assemblies. Occlusion, missing stencil support, perspective
changes, ambiguous neighboring hardware and weak boundaries can prevent a
verdict. Optional AI scoring has not demonstrated an independent decision benefit.

## Repository layout

```text
.
├── app.py                     # Streamlit application
├── src/cavi/                  # Inspection engine, CLI and diagnostics
├── config/                    # Case manifests and evidence configuration
├── tests/
│   ├── unit/                  # Synthetic and focused regression tests
│   └── integration/           # Dataset, CLI, model and dashboard tests
├── docs/                      # Installation, implementation and evaluation
├── pyproject.toml             # Package and dependency configuration
├── requirements.txt           # Dashboard installation entry point
├── .gitignore
└── README.md
```

Local `dataset/`, `.venv/`, model caches, logs, outputs and Python/test caches
are excluded from Git. References to generated galleries and logs in historical
documentation refer to local artifacts; regenerate them with the documented
commands after provisioning the inputs.

## Further documentation

- [Installation and development](docs/INSTALLATION.md)
- [Test results, visual corrections and limitations](docs/TEST_RESULTS.md)
- [Implementation history and file registry](docs/IMPLEMENTATION_LOG.md)
- [Example case manifest](config/cases/TestCase1.json)
- [Classical inspection configuration](config/classical.json)
