# CAVI engineering implementation log

## A. Project status

- Date: 2026-12-07 (Asia/Calcutta).
- Current implementation: final classical inspection, optional AI evidence and Streamlit.
- Final visual corrections add bounded washer rim verification, complementary
  head evidence and separate head/washer label lanes.
- Completion update adds dedicated major-surface boundary verification, guarded
  wider hardware proposals and observed-edge annotation. Results are in
  [TEST_RESULTS.md](TEST_RESULTS.md).
- Phase 3.2 measurements and validation are in [TEST_RESULTS.md](TEST_RESULTS.md).
- Implemented architecture: manifests -> unchanged loading -> reference inventory ->
  structural feature/edge registration -> quality gates -> uncertain local-search
  fallback -> original-coordinate projections and diagnostic exports.
  Phase 1 validation CLI remains available with regression coverage.
- No component detection, learned models, assignment, final inspection report,
  or UI is implemented. Phase 4 has not started.
- Phase 1 blockers: none after installing pytest. Network resolution failed inside
  the sandbox; the authorized escalated installation succeeded in the local venv.
- Assumptions: manifests record Phase 0 verified image roles, not ground truth;
  no verified clean photograph exists. TestCase2's filename alias is explicit.
- Open later-phase issues: contaminated mask boundaries, zero-support expected
  items, visibility ambiguity, CPU-only torch, unavailable DINOv2 cache, limited RAM.

## B. File registry

All following authored files were **created in Phase 1**, last changed in Phase 1.
There are no renamed/deleted project files. The dependencies below refer to actual
runtime or development dependencies, not future planned modules.

| Exact relative path | Purpose / key functions or classes | Inputs -> outputs | Dependencies; called by / calls | Tests / caveats |
|---|---|---|---|---|
| `pyproject.toml` | Single dependency/build source; cavi CLI registration; pytest discovery | Build/install config -> editable package and test configuration | setuptools; pip; pytest | Editable install and full pytest run; only current-phase dependencies declared |
| `.gitignore` | Exclude environments, weights, logs, outputs, temporary files, local datasets | Git path rules -> exclusions | Git, when initialized | Read inspection; does not prevent filesystem writes or replace dataset backups |
| `README.md` | Setup, CLI, input contracts, format limits, scope | User instructions -> reproducible commands | Package and manifest documentation | Commands exercised; fresh isolated environment not benchmarked |
| `config/cases/TestCase1.json` | Explicit CAD/mask/mapping/four inspection roles | Relative original filenames -> discovery inputs | `discover_cases` | Real integration test; does not mark BG as complete |
| `config/cases/TestCase2.json` | Explicit roles and documented mask-key alias | Original key plus supplied filename -> traceable association | `discover_cases` | Real integration test and warning; alias remains evidence-based rather than original-export confirmation |
| `src/cavi/__init__.py` | Package version | Import -> version string | Python package import | Editable installation / tests |
| `src/cavi/__main__.py` | Module entry point | CLI arguments -> process exit code | Calls `cli.main` | Real CLI smoke command |
| `src/cavi/config.py` | `ProjectConfig.from_root` resolves dataset/manifests/logs | Explicit root or source location -> immutable paths | pathlib; schemas; called by CLI/tests | Unit unusual-name/CWD and missing-root tests; installed distributions should use explicit root |
| `src/cavi/schemas.py` | `InputError`, `PartDefinition`, `InspectionCase`, `ImageInput`; metadata properties | Validated paths/parts/pixels -> typed contracts/metadata | dataclasses, pathlib, NumPy; used by loader/config/CLI | Unit and integration metadata assertions; later-stage contracts intentionally deferred |
| `src/cavi/data_loader.py` | `read_json`, `load_parts`, `discover_cases`, `load_image`, `validate_case` | Manifests, JSON, image bytes -> cases, parts, read-only arrays, summary | NumPy, OpenCV, Pillow, stdlib; called by CLI/tests; calls schemas | Unit malformed-input/format/dimension tests and real exact-pixel integration; no mask decoding or alpha compositing |
| `src/cavi/logging_config.py` | `configure_logging` creates unique run file/console handlers | Log directory/level -> log path and cavi logger | logging, datetime UTC, UUID; called by CLI | Unit CLI success/failure and real log inspection; unrelated loggers left alone |
| `src/cavi/cli.py` | `main` validates inputs, emits JSON, logs elapsed time/errors | validate command/root/verbosity -> stdout metadata, stderr/log, exit 0 or 2 | argparse, loader, config, logging config | Unit CLI and real smoke test; VALID_INPUTS is not a detection result |
| `tests/conftest.py` | Temporary synthetic project and repository-root fixtures | pytest tmp_path -> Unicode/misleading-extension fixture | pytest, NumPy, OpenCV, JSON | Used by unit/integration; temporary inputs never overwrite dataset |
| `tests/unit/test_inputs.py` | Format fidelity, BMP storage, schema, discovery, dimension, CLI tests | Synthetic images/JSON/manifests -> assertions | pytest, NumPy, OpenCV, Pillow, cavi | 37 parametrized tests in first full run; synthetic evidence only |
| `tests/integration/test_dataset.py` | `snapshot`; real discovery/exact pixel/immutability test | Both original cases -> exhaustive comparisons and before/after hashes | pytest, hashlib, NumPy, Pillow, struct, cavi | 1 integration test covers all 9 images and both JSONs; no defect labels inferred |
| `docs/phase1_dataset_integrity.json` | Recorded before-implementation vs after-tests comparison | SHA-256/size/mtime_ns of all 11 files -> unchanged evidence | hashlib/pathlib audit snippet | Exact comparison passed; mtime is machine-specific and not an accuracy metric |
| `docs/IMPLEMENTATION_LOG.md` | Status, registry, code flow, test/change history, decisions | Observed changes/executed results -> engineering record | This implementation session | Updated after tests; no future stage represented as implemented |

### Generated artifacts (separate from authored source and original inputs)

- `logs/validate_20261207T103955Z_c84e9df569.log`: created by Phase 1 CLI;
  input selections, alias warning, decoded shapes/types/orders, elapsed time, and
  output path. Read back and inspected. Plain text; no arrays or credentials.
- `.venv/`: generated by Python venv and pip, with inherited system site packages;
  executable environment, not application source. Installed cavi 0.1.0 editable,
  pytest 9.2.0, pluggy 1.7.0, iniconfig 2.3.1. No model weights installed.
- `src/cavi.egg-info/PKG-INFO`, `SOURCES.txt`, `dependency_links.txt`,
  `entry_points.txt`, `requires.txt`, `top_level.txt`: generated editable-install
  metadata, ignored and rebuildable from pyproject.toml.
- `.pytest_cache/`, Python `__pycache__/` directories: generated test/import
  caches, ignored and not source. Pytest temporary fixtures/logs reside in its
  temporary directory, not dataset/.
- Original `dataset/` files: none created/modified/deleted. Recorded separately
  in the integrity artifact; never treated as generated output.

## C. Actual code flow / call graph

```text
python -m cavi validate --root .  (or installed cavi command)
  __main__ -> cli.main
    ProjectConfig.from_root -> absolute project paths
    configure_logging -> logs/<UTC timestamp + UUID>.log + stderr
    discover_cases
      enumerate dataset case directories
      read config/cases/<case>.json with duplicate-key rejection
      validate explicit roles, path containment, unique assignments, all files
      preserve original mapping key; log explicit alias where present
      -> tuple[InspectionCase]
    for each case: validate_case
      load_parts -> read_json -> tuple[PartDefinition]
      sequentially load CAD, mask, each real inspection
        Pillow header validation -> OpenCV IMREAD_UNCHANGED
        BI_RGB 32-bit BMP: recover original BGRX bytes with row orientation
        verify dimensions/depth; mark ndarray read-only -> ImageInput
      require CAD/mask dimensions equal; allow inspection resolution differences
      collect metadata only and release each image array
      -> validation summary dict
    log elapsed seconds and path; emit JSON stdout; return 0
  InputError / I/O error -> diagnostic logger -> return 2
```

Callables do not write inputs. Only the CLI logging setup writes run files.
No model initialization, part-instance extraction, candidate generation, matching,
secondary verification, or visual/report export is in this flow. DetectionResult,
Candidate, PartInstance and InspectionReport are deferred until their consumers
exist; the Phase 1 summary is explicitly an input-validation summary.

## D. Phase history

### Phase 0 — read-only audit (completed before this log existed)

Date: 2026-12-07. Chat-only dataset/environment review established nine images,
two JSON mappings with 32 entries each, CAD/real roles, red-only stencil encoding,
mask contamination, TestCase2 key mismatch, and partial PNG alpha. No project
files were written. This retrospective records findings, not rerun tests.

### Phase 1 — foundation, I/O and tests

Date: 2026-12-07. Authorized by explicit user command. Baseline SHA-256, sizes and
mtime_ns collected for every original file before implementation. Created the
files in registry B and the local virtual environment. Explicit role manifests
avoid extension/prefix heuristics. Added sequential decoding because available
RAM was low. Kept BMP padding distinct from transparency and preserved PNG alpha.
Strict JSON/manifest validation produces actionable failures rather than guessed
roles. Added real and synthetic tests, CLI and run logging.

Initial sandbox pip installation failed because DNS resolution was unavailable.
Escalated installation into .venv succeeded. The first full test run passed all
38 tests but inherited anyio emitted a pytest deprecation warning, and an unrelated
pyreadline3 destructor emitted a console error at process shutdown. Exit code was
0. An isolated plugin-autoload-disabled rerun passed cleanly; assertions
and inputs were not loosened. No application test failures occurred.

Real CLI validated two cases, nine images, and 64 mapping entries in 1.259 seconds
(validation body only, not process startup and not inference). Logs and JSON
stdout were inspected. No visual annotation was generated because this phase has
no visualization behavior; pixel fidelity is checked exactly instead.

After tests and CLI, all 11 original SHA-256/size/mtime_ns records exactly matched
the pre-implementation baseline. Saved evidence in phase1_dataset_integrity.json.

## E. Test execution history

### Dependency preparation

Commands executed:
```powershell
python -B -m venv --system-site-packages .venv
.\.venv\Scripts\python.exe -m pip install pytest
.\.venv\Scripts\python.exe -m pip install -e '.[test]'
```
First pip attempt: failed (sandbox DNS). Editable/test-extra installation:
PASS with escalated network access. Existing NumPy 2.2.6, OpenCV 4.13.0.92,
Pillow 12.2.0 reused. Python 3.10.11, Windows, CPU execution.

### Full unit + integration regression

Phase: 1. Command:
```powershell
.\.venv\Scripts\python.exe -m pytest -q
```
Result: PASS, **38 passed, 1 warning in 11.35s**, exit 0. Breakdown: 37 synthetic
unit cases, 1 real integration test. External-plugin warning/destructor issue
described above; no application failure. No earlier implementation suite existed.

### CLI smoke test

Phase: 1. Command:
```powershell
.\.venv\Scripts\python.exe -m cavi validate --root .
```
Result: PASS, exit 0; VALID_INPUTS; 2 cases; 9 images; 32 parts per mapping.
Inspected stdout metadata and `logs/validate_20261207T103955Z_c84e9df569.log` using
`Get-Content`. CAD/mask dimensions matched; TestCase2 alias warning was explicit.

### Final isolated regression

Phase: 1. Exact command:
```powershell
$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD = '1'
.\.venv\Scripts\python.exe -m pytest -q
```
Result: **PASS, 38 passed in 17.34s**, exit 0; no warnings or shutdown errors.
Same complete unit/integration suite, unchanged assertions. README now includes
this test-environment isolation command. No application code changed after testing.

### Dataset integrity audit

Executed before implementation and after CLI/tests via `python -B -`:
```python
import pathlib, hashlib, json
print(json.dumps({str(p): {
    'sha256': hashlib.sha256(p.read_bytes()).hexdigest(),
    'size': p.stat().st_size, 'mtime_ns': p.stat().st_mtime_ns
} for p in pathlib.Path('dataset').rglob('*') if p.is_file()}))
```
The orchestration compared parsed snapshots exactly: **11 files, unchanged=true**.
The integration suite independently compares snapshots around all real loading.

Final artifact verification initially failed on timestamp fields only: the
orchestration's JavaScript JSON numeric round trip rounded nanosecond integers
beyond its exact integer range. SHA-256 and sizes were unchanged. Compared all
11 timestamps against the original pre-implementation Python command output,
confirmed exact equality, and repaired the artifact to store decimal strings.
The final verification passed for all 11 files (hash, size, exact original
timestamp). This was an audit-artifact serialization defect, not a dataset change
or loader/test failure. The integration test uses Python integers throughout.

## F. Design decisions and technical debt

1. Explicit manifests contain asset roles only, never detection answers. New cases
   require reviewed manifests; any unassigned case file is an actionable error.
2. Dataset key aliases are documented in config; original JSON is never rewritten.
3. BGR/BGRA/BGRX channel names are explicit. No implicit conversion, orientation
   normalization, alpha policy, or mask cleanup is hidden in I/O.
4. Single-frame supported modes only. Palettes, CMYK, grayscale-alpha, one-bit,
   signed/float samples, multi-frame data and unsupported BMP variants fail clearly.
5. Exact pixel fidelity is tested, but no detection accuracy is claimed. Phase 0
   support IoU is provenance for the alias, not a runtime detection score.
6. Immutable dataclasses/read-only arrays help prevent accidental input mutation;
   these are API safeguards, not filesystem access control.
7. Preserve all JSON entries; mask support and visibility are Phase 2+ concerns.
   No physical-instance count is inferred from connected components in Phase 1.
8. Environment inherits system packages to avoid duplicate heavy installs. The
   dependency specification supports a clean venv, but clean-room reproduction
   has not been executed. Test autoload isolation avoids unrelated global plugins.
9. No DINOv2, torch, SciPy or Streamlit dependency is imposed before its phase.
   CUDA/model availability and performance remain later-stage work.
10. Ancillary source metadata remains in untouched originals. ImageInput carries
    pixel/format metadata only; it does not claim a complete image-file round trip.

## Phase 2 additions to B: file registry (current overrides)

The Phase 1 registry above is historical. Entries below give Phase 2 last changes.
No original inputs or manifests were modified. No files were renamed or deleted.

| Exact relative path | Change / last phase | Purpose and functions | Inputs -> outputs; dependencies and call relationships | Tests and caveats |
|---|---|---|---|---|
| `src/cavi/mask_parser.py` | Created / 2 | `MaskPolicy`, `decode_mask`, `extract_parts`; verified encoding and conservative geometry | ImageInput/PartDefinition -> label array/generator of PartInstance; NumPy/OpenCV; called by inventory | New unit tests; unknown encodings rejected, support thresholds uncalibrated |
| `src/cavi/inventory.py` | Created / 2 | `export_inventory`, `_save`; diagnostic images and inventory | InspectionCase/policy/output root -> JSON, PNGs, run summary; calls loader/parser, uses OpenCV/NumPy | Integration tests, actual CLI, visual inspection; outputs prohibited inside dataset; no presence claims |
| `src/cavi/schemas.py` | Modified / 2 | Added PartInstance with stable IDs, raw/support geometry and ROI-local arrays | Parser -> exporter; dataclass/NumPy | Geometry/identity tests; one expected slot does not verify physical instance count |
| `src/cavi/data_loader.py` | Modified / 2 | Accept duplicate names, continue rejecting duplicate stencil values | JSON -> PartDefinition tuple; same consumers | Updated duplicate test plus same-name identity test; avoids collapsing identical components |
| `src/cavi/cli.py` | Modified / 2 | Added inventory command and two support-policy options | CLI -> export_inventory, existing validation retained | Actual inventory CLI + all previous CLI tests; output status INVENTORY_EXPORTED |
| `tests/unit/test_inputs.py` | Modified / 2 | Duplicate rejection now targets stencil identity only | Synthetic mappings -> assertions | Old name-rejection expectation replaced by explicit name-acceptance coverage; required semantic change, not weakening to hide failure |
| `tests/unit/test_mask_parser.py` | Created / 2 | Encoding, holes/centroids, original boxes, noise, names, stable IDs, multi-region, thin support, policy sensitivity, unsafe inputs | Synthetic arrays/JSON -> assertions; pytest/OpenCV/NumPy | 5 unit tests; synthetic outcomes are not real detection accuracy |
| `tests/integration/test_inventory.py` | Created / 2 | Both-case exhaustive raw-mask checks, inventory completeness, bounds/support, unmapped/empty report, dataset-output guard | Real cases and temporary fixture -> verified artifacts; pytest/OpenCV | 2 integration tests; all expected entries covered, no ground truth manufactured |
| `README.md` | Modified / 2 | Current scope, inventory usage, formats, IDs, support policy and coordinates | Documentation -> reproducible commands | CLI executed; limitations stated |
| `docs/IMPLEMENTATION_LOG.md` | Modified / 2 | Status, registry, actual flow, phase history, tests and debt | Executed evidence -> engineering record | Current Phase 2 report; Phase 1 history retained |
| `docs/phase2_artifacts.json` | Created / 2 | Exact generated-file registry with roles, sizes and SHA-256 | Actual diagnostics -> 114 artifact records | Files enumerated after run; each inventory additionally links its per-part outputs |

Generated outputs (Phase 2): 63 files under
`outputs/diagnostics/TestCase1/20261207T104952Z_b862eb31ff/` and 51 under
`outputs/diagnostics/TestCase2/20261207T105000Z_c76f837d45/`. Exact paths/purposes
are in phase2_artifacts.json: 64 raw masks, 22 support masks, 22 CAD crops,
4 overlays, 2 reports. These are diagnostic artifacts, not final inspection results.
Runtime log: `logs/validate_20261207T104952Z_43932f1c3d.log`, created / Phase 2;
logger retains its original validation filename prefix. Tests also generate
temporary outputs outside dataset, plus normal ignored pytest/import caches.

## Phase 2 additions to C: implemented inventory call graph

```text
python -m cavi inventory --root . [--min-component-area 64 --min-core-area 9]
  cli.main -> ProjectConfig / configure_logging / discover_cases
    MaskPolicy -> validates positive integer settings
    export_inventory(case, root/outputs/diagnostics, policy)
      load_image CAD and mask -> load_parts original JSON
      decode_mask -> exact red uint8 labels, validate other channels/opaque byte
      extract_parts -> yield every expected PartInstance
        exact raw binary region, count/area/bbox
        8-connected regions + 3x3 interior-core test
        retain qualifying components without changing their boundaries
        classify zero/fragmented/multiregion/single-supported reference evidence
        original-coordinate bbox, centroid, contours + hole hierarchy
        local support mask and unchanged CAD crop when support exists
      write exact raw masks (including empty), support masks, CAD crops
      render separate raw/support overlays; preserve unknown labels in raw view
      inventory.json: all expected IDs, uncertainty, unknown/zero-support values,
                      policy, source hashes, coordinates, artifact paths
    log counts / elapsed time / output locations -> JSON run summary
```

InputError routes to existing CLI exit 2. Output writes are isolated from inputs.
The parser does not alter original masks or relabel interpolated pixels. The
report's raw masks retain rejected fragments for audit; their union is not used
as an automatically trusted search ROI. CAD/mask size mismatches are rejected.

## Phase 2 additions to D: phase history

Date: 2026-12-07 (Asia/Calcutta). Objective: reference inventory/ROI extraction.
Created parser, diagnostic exporter, PartInstance schema, and tests. Extended the
CLI; adapted name uniqueness to preserve repeated same-type components. Defaults
require >=64 component pixels and >=9 interior pixels after 3x3 erosion. This
narrows trusted support without pretending to repair uncertain source labels.
One expected slot per stencil is a documented assumption; multi-region labels
remain ambiguous rather than being split into invented objects.

Actual real results:

| Case | Listed / retained | Supported ROI | Ambiguous fragments | No rendered support | Unmapped values |
|---|---:|---:|---:|---:|---:|
| TestCase1 | 32 / 32 | 14 | 15 | 3 | 0 |
| TestCase2 | 32 / 32 | 8 | 14 | 10 | 0 |

Status: PASS for Phase 2 reference accounting and conservative ROI extraction.
Not a claim that all parts have usable reference regions or known physical state.
No real mask produced multiple qualifying regions under these defaults; the
ambiguous-multiregion branch is tested synthetically. Missing support is not
equated with hidden with certainty, nor with missing in the photograph.

## Phase 2 additions to E: executed validation

Exact regression command:
```powershell
$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD = '1'
.\.venv\Scripts\python.exe -m pytest -q
```
Result: **PASS, 44 passed in 33.63s**, exit 0. Includes all Phase 1 regressions
(one old name-rejection parameter intentionally replaced by valid repeated-name
coverage), 5 new parser tests, 2 new inventory integration tests. The environment
again emitted a pyreadline3 Console destructor OSError at shutdown after successful
pytest completion; it is an inherited environment issue, not suppressed or a
test failure. No application assertions failed and none were loosened to pass.

Exact real CLI command:
```powershell
.\.venv\Scripts\python.exe -m cavi inventory --root .
```
Result: PASS, INVENTORY_EXPORTED, both cases, 64 entries, 12.147 seconds including
diagnostic writing (not an inference benchmark). Outputs listed above. Concurrent
test activity means this is an observed run time, not a controlled performance test.

Visual inspection: opened all four generated overlays via in-memory reduced
contact sheet and all 22 CAD-crop/support-mask pairs via a second contact sheet.
Confirmed front washer rings and heads remain separate in Case1, side/interior
hardware retains localized support, and Case2 panel/cover/four heads/two edge
regions align with CAD. Holes remain unfilled. Large raw bounding boxes from
scattered noise are not used as usable ROIs. All original-size PNGs are retained.
These contact sheets were display-only; no extra project artifacts were written.

Dataset integrity: executed a Python audit against docs/phase1_dataset_integrity.json,
checking each file's SHA-256, size, and exact decimal-string mtime_ns. Result:
**PASS: all 11 original files unchanged**. The existing integration snapshot test
also passed. No changes to original filenames, formats, pixel values or mappings.

## Phase 2 additions to F: decisions and remaining limitations

- Stable IDs hash case identifier + stencil value, independent of names/order.
  Renaming the case changes IDs intentionally; within a case duplicate stencils
  remain invalid. No JSON part names, coordinates or defect answers are hardcoded.
- Raw mask evidence and filtered support are separate. Small/thin legitimate
  components may be rejected by the diagnostic defaults; uncertainty is retained.
- Contours and hierarchy describe only accepted support, not discarded fragments;
  raw binary masks, area and bbox remain available for every label.
- Null geometry/crop for no usable support is intentional: a fabricated reference
  location would violate the task. Those JSON entries remain in the inventory.
- A substantial region cannot establish whether a repeated class denotes one or
  several physical instances. No physical count is claimed without more evidence.
- Green is a diagnostic support designation, not PRESENT. No physical absence,
  installation quality, or measurement decisions occur in Phase 2.
- No new model, package, architecture change, registration, or Phase 3 work.

## Phase 3 additions to B: file registry

Date: 2026-12-07, Asia/Calcutta. No dataset files or role manifests changed.
Earlier phase registry entries remain historical; the rows below supersede their
last-change phase where applicable. No files were renamed or deleted.

| Exact path | Change / phase | Purpose; key functions | Inputs -> outputs; dependencies / callers | Tests / caveats |
|---|---|---|---|---|
| `src/cavi/registration.py` | Created / 3 | RegistrationPolicy; normalize, structure_masks, fit_models, edge_quality, coarse_edge_search, register, project_points/box | CAD/photo/labels -> matrices, quality, status, display arrays; OpenCV/NumPy; called by exporter/tests | Known-transform, alpha, hardware-removal, degenerate/empty, clipping tests; actual photos all use uncertain fallback |
| `src/cavi/registration_diagnostics.py` | Created / 3 | export_registration | InspectionCase/root/policy -> per-photo JSON + four PNGs; calls Phase 1 loaders, Phase 2 parser, registration; logging/JSON/hashlib | Both-case integration + real CLI + visual review; root guarded against writing inside dataset |
| `src/cavi/cli.py` | Modified / 3 | register command | CLI -> exporter; summary REGISTRATION_EVALUATED | Real CLI, complete regression; existing commands retained |
| `tests/unit/test_registration.py` | Created / 3 | Synthetic geometry, resolution, alpha, failure, anchors, hardware-removal tests | Known arrays/transforms -> assertions; pytest/OpenCV/NumPy | 8 parametrized tests; synthetic recovery is not real accuracy |
| `tests/integration/test_registration.py` | Created / 3 | All 5 real photos have safe registration/fallback states; input integrity | Both real cases -> temporary diagnostics and assertions | 1 test across all images; 32 entries per image, no absence inference |
| `pyproject.toml` | Modified / 3 | pytest importlib mode and short basetemp | Test settings -> collision-free module import, bounded Windows paths | Full regression; no new dependency |
| `.gitignore` | Modified / 3 | Ignore .pytest_tmp/ | Rules -> excludes pytest-owned scratch directory | No dataset changes; this directory may be recreated by pytest |
| `README.md` | Modified / 3 | Current scope, command, confidence and fallback semantics | Documentation -> reproducible workflow | Real command exercised; all mappings still unreliable |
| `docs/IMPLEMENTATION_LOG.md` | Modified / 3 | Status, registry, flow, executed history and limitations | Evidence -> engineering record | This phase entry and prior history |
| `docs/phase3_artifacts.json` | Created / 3 | Exact generated-file path/hash registry | Actual diagnostic files -> 54 records | 25 current, 29 superseded/incomplete; earlier outputs retained for audit |

Generated diagnostics: under `outputs/diagnostics/registration/<case>/<image>/<run>/`.
Each complete run writes registration.json, before_unregistered.png,
after_hypothesis.png, structural_anchors.png, real_edges.png. All exact paths
are registered in phase3_artifacts.json. Older attempts are explicitly marked
superseded_or_incomplete. No original inputs appear in that generated registry.
Runtime logs created: `logs/validate_20261207T105758Z_eca041c099.log` (first failed run),
`logs/validate_20261207T105854Z_09de080b03.log` (initial edge fallback),
`logs/validate_20261207T110024Z_26ee22879a.log` (current fallback).
Pytest generates ignored .pytest_tmp, cache and bytecode files; no new environment
or weights were installed. Source datasets remain distinct from every artifact.

## Phase 3 additions to C: actual execution flow

```text
CLI register -> discover_cases -> export_registration
  load original CAD/mask/JSON -> Phase 2 reference boxes (all identities retained)
  each inspection:
    normalize -> preserved original color + derived resized BGR/CLAHE gray/alpha validity
    large CAD labels -> eroded surface feature mask + external-contour anchors
    SIFT -> ratio-filtered unique correspondences
    RANSAC similarity / affine / homography, when enough correspondences exist
      geometric coverage, inliers, residual, edge support, in-bounds fraction
      eight subset refits -> maximum boundary-probe drift
      choose simplest passing model
    otherwise long-edge coarse scale/translation search
      penalize unexpected interior edges, then refine translation locally
      FALLBACK_SEARCH remains explicitly unreliable
    no edge evidence -> FAILED, no matrix
    convert work-space matrix to original CAD -> original photo coordinates
    project reference boxes; clip search domains, preserve unclipped polygon
    write before/after hypothesis overlays, edges, anchors, registration.json
```

Models do not decide component presence. Every report and part prohibits absence
inference. Null reference geometry stays null. Global mapping cannot resolve
multi-plane parallax or hidden fasteners; even accepted synthetic mappings do not
permit final absent highlighting. Fallback search expands windows by 15% of the
photo maximum dimension; accepted structural mapping uses 4%. No photo is treated
as a verified clean reference, and no image-specific coordinates are hardcoded.

## Phase 3 additions to D: actions, results and fixes

Objective: defensible mapping or explicit failure/fallback for every real photo.
Stable structure is selected by relative label area (>=8% of rendered support),
not by names. Erosion excludes nearby hardware boundaries from CAD keypoints;
external contours ignore hardware holes. Three transform families are implemented
and evaluated synthetically. Actual CAD/photo descriptors yielded 0 retained
matches for Case1 and 1 for Case2, too few to fit any feature model safely.

Initial fallback optimized contour-to-long-edge distance only. Visual inspection
showed false placement on carpet/background despite high overlap. This was not
accepted as a reliable mapping. Fixed the fallback by preserving thin resized
template edges and adding a 40x interior-edge-density penalty. Final visual
inspection of all five before/after pairs shows hypotheses located on the actual
assembly. Residual viewpoint/scale error remains, especially Case2; these are
search seeds, not accepted registrations. No thresholds were relaxed to claim
reliable registration.

Other fixes: converted NumPy boolean projection fields to native bool for JSON;
enabled importlib pytest mode to avoid same-name unit/integration module collision;
used short project-local pytest temporary base to avoid Windows path-length error.
These are implementation/test-harness corrections, not changed input labels.

Current results (edge overlap within 3 working pixels against long-edge map):

| Photo | Retained feature matches | Edge overlap | Median edge distance, work px | Status |
|---|---:|---:|---:|---|
| TestCase1/BG_00.png | 0 | 0.8842 | 0.955 | FALLBACK_SEARCH |
| TestCase1/BG_00_TestImage.png | 0 | 0.8376 | 0.955 | FALLBACK_SEARCH |
| TestCase1/BG_00_TestImage2.png | 0 | 0.8682 | 0.955 | FALLBACK_SEARCH |
| TestCase1/BG_00_TestImage3.png | 0 | 0.8272 | 0.955 | FALLBACK_SEARCH |
| TestCase2/BG_00.png | 1 | 0.3427 | 8.054 | FALLBACK_SEARCH |

Edge overlap is not ground-truth registration accuracy or a confidence probability.
Every current hypothesis keeps all sampled anchor points in frame, but this is not
evidence that all physical parts are observable. No reliable real global matrix
was established. Phase gate PASS refers to honest evaluated fallback coverage,
tested safety behavior and inspected diagnostics, not to successful registration
on every real image. No Phase 4 work started.

## Phase 3 additions to E: executed tests and inspected outputs

Commands executed (from project root):
```powershell
$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD = '1'
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m cavi register --root .
```

Execution history:

1. Initial CLI failed with TypeError serializing NumPy bool; fixed project_box.
   Four diagnostic PNGs from that attempt remain marked incomplete.
2. First pytest collection failed: identical test_registration module names;
   fixed importlib test loading. No assertions ran in that attempt.
3. Next pytest: **1 failed, 50 passed in 38.65s**. Windows temporary path exceeded
   supported length. Fixed basetemp rather than skipping integration coverage.
4. After fallback and harness fixes: **51 passed in 45.20s**, exit 0.
5. Added explicit affine/homography recovery checks and output-root guard; final
   full regression: **53 passed in 46.04s**, exit 0, no reported warnings.
   All previous phase regressions included. An external pyreadline3 destructor
   error appeared in earlier failed runs; not in the final successful result.
6. Initial complete CLI: all five fallback results in 13.020s, visually rejected
   as poor search seeds. Retained as superseded diagnostics.
7. Current CLI: all five fallback results in **12.835s**, exit 0; complete output
   paths in phase3_artifacts.json. Time includes exports and reference extraction;
   it is an observed runtime, not a controlled inference benchmark.

Final current output directories:
```text
outputs/diagnostics/registration/TestCase1/BG_00/20261207T110030Z_c818f39665/
outputs/diagnostics/registration/TestCase1/BG_00_TestImage/20261207T110031Z_7bd57d6029/
outputs/diagnostics/registration/TestCase1/BG_00_TestImage2/20261207T110032Z_2e97a1b0bb/
outputs/diagnostics/registration/TestCase1/BG_00_TestImage3/20261207T110033Z_be2b79147c/
outputs/diagnostics/registration/TestCase2/BG_00/20261207T110036Z_34e150cdea/
```

Visuals: inspected all 10 current before/after images via an in-memory contact
sheet; also inspected the initial failed placement contact sheet, motivating the
interior penalty. Current Case1 silhouettes approximately follow the box boundary;
front/internal details retain residual offsets. Case2 outer panel is localized,
but cover alignment is approximate. These limitations support keeping all five
statuses as FALLBACK_SEARCH rather than upgrading them based on overlap alone.

Synthetic coverage includes: known similarity/affine/homography, inverse round
trip, outliers, clipped/out-of-view boxes, horizon rejection, alpha exclusion,
different image resolutions, empty/degenerate evidence, structural anchor
invariance under hardware removal, and accepted textured planar alignment before
and after removal. This does not establish CAD-to-photo generalization.

The real integration test checks all five images, 32 reference entries per image,
safe status/projection semantics, and exact original SHA-256/size/mtime_ns against
the Phase 1 baseline. **All 11 dataset files unchanged** in the final passing run.

## Phase 3 additions to F: limitations and technical debt

- SIFT matching is currently inadequate across the real CAD/photo domain gap.
  Feature-model acceptance is proven only on synthetic geometry/texture fixtures.
- Long-edge fallback searches scale and translation, not arbitrary rotation or
  projective viewpoint. It is intentionally uncertain and expands search windows.
- Fallback scoring assumes large structural interiors have less edge clutter than
  surrounding background. This assumption may fail on patterned assemblies.
- `coarse_distance_px` and `alternate_distance_gap_px` in fallback JSON contain
  the penalized distance objective (including interior density), not pure geometric
  residuals. Use quality.edge_median_px for the actual sampled edge distance.
- Inlier/coverage/stability gates are defaults, not learned/calibrated confidence.
  Source coverage is spatial distribution; it does not verify semantic matches.
- All per-part projections are hints, not certified expected locations. No mass
  absence follows registration failure; final highlighting is still Phase 8 work.
- No additional model/dependency or substantial architecture change was introduced.

Next planned phase: Phase 4 — OpenCV baseline. NOT STARTED.


## Phase 3.1 registration improvement, 2026-12-07

Status PARTIAL. The software and evaluation ran successfully. All five images retain FALLBACK_SEARCH and wide search windows. The four related Case1 variants contribute limited independent evidence.

Execution flow: register31 builds one pinned pretrained ViT-S/14 extractor, evaluates the original Phase 3 path, extracts spatial tokens in RGB, excludes nonstructural CAD patches and invalid photo patches, filters by reciprocal similarity and ambiguity margin, then evaluates RANSAC and subset stability. Bounded affine and projective corrections use structural contour distances. The exporter writes original-coordinate estimates, correspondence quality and residuals, regional support, elapsed registration time and overlays. An offline evaluator compares against visually identified landmarks after fitting.

| Image | SIFT / DINO matches | Median cosine | DINO inliers | Mean landmark error before / after (px) | Max final (px) | CPU seconds |
|---|---:|---:|---:|---:|---:|---:|
| TestCase1/BG_00.png | 0 / 23 | 0.885 | 14 (61%) | 116.3 / 18.3 | 55.7 | 1.70 |
| TestCase1/BG_00_TestImage.png | 0 / 25 | 0.872 | 17 (68%) | 116.0 / 18.3 | 55.7 | 1.40 |
| TestCase1/BG_00_TestImage2.png | 0 / 26 | 0.878 | 16 (62%) | 122.1 / 18.3 | 55.7 | 1.37 |
| TestCase1/BG_00_TestImage3.png | 0 / 23 | 0.884 | 14 (61%) | 113.4 / 18.3 | 55.7 | 1.40 |
| TestCase2/BG_00.png | 1 / 19 | 0.685 | 9 (47%) | 52.1 / 20.9 | 34.9 | 1.39 |

SIFT found too few matches on low-texture metal across the render/photo appearance gap for RANSAC. The previous scale/translation search could locate the assembly but retained offsets. Case1 DINO similarity fits agree on corresponding grid cells. Median fitted residual is effectively zero in original coordinates, yet the farthest annotated corner differs by about 56 px. Extra affine/projective refinement raised Case1 mean landmark error to about 26 px. Case2 DINO has nine similarity inliers, below the unchanged gate of ten. An affine correction to the structural search seed reduced mean landmark error. Its fitted keypoint reprojection error is inapplicable because the optimizer uses contour distances. Regional fits had only four and six inliers on the two Case2 surfaces. No independent improvement justified deploying regional transforms.

Visual audit: inspected before/after pairs for all five photographs. Case1 front wall and rim line up more closely, with residual rear-corner error. Case2 panel/cover align approximately. Evaluation uses six structural corners on Case1 and eight on Case2, manually read from 800x600 previews and mapped back to original coordinates. The four Case1 variants share the same corner annotations after visual inspection. Estimated reading uncertainty is about 15 px and 11 px respectively. The annotations are independent of fitting, but lack an independent annotator. No per-image answers enter the runtime pipeline.

### Phase 3.1 file registry

All entries below were created or modified in Phase 3.1. Previous registry entries remain historical.

| Path | Change, purpose, functions and flow | Dependencies and verification |
|---|---|---|
| src/cavi/features.py | Created. DinoFeatures.extract maps color pixels to spatial descriptors and original-coordinate patch centers. patch_selection and match_patches filter supports and return paired points and quality. | PyTorch, OpenCV, NumPy. Unit and real DINO integration tests. |
| src/cavi/registration_improved.py | Created. register_improved and assess combine Phase 3 estimates, DINO matches, fit stability, region support and geometry into a registration report. | Existing registration, features, refinement. Both-case integration. |
| src/cavi/structural_refinement.py | Created. refine_edges optimizes bounded corrections to a seed against image edges. | SciPy, OpenCV, NumPy. Known translation test and real-image ablation. |
| src/cavi/registration_evaluation.py | Created. landmark_error/evaluate compare saved transforms with evaluation-only landmarks and export comparison.json. | NumPy and existing projection function. Wrong-transform test and real CLI audit. |
| src/cavi/registration_diagnostics.py | Modified. export_registration accepts optional extractor and renders paired feature matches into separate Phase 3.1 runs. | Existing exporter, OpenCV. Five real exports visually reviewed. |
| src/cavi/cli.py | Modified. main dispatches register31 and reuses one extractor across cases. | Existing config and exporter. CLI smoke run. |
| pyproject.toml | Modified. registration extra specifies torch and scipy. | Existing installed runtimes used for tests. |
| tests/unit/test_features.py | Created. Synthetic descriptor ambiguity, mask coordinates, missing weights, wrong transforms and refinement checks. | pytest, NumPy, OpenCV, backend. |
| tests/integration/test_dino_registration.py | Created. Runs real pretrained model on both cases/all photos and checks descriptors, correspondence accounting and conservative statuses. | Model cache required. Included in regression and focused rerun. |
| docs/phase31_landmarks.json | Created. Evaluation-only named original-coordinate corner pairs and uncertainty. | Read only by offline evaluator. Visual grid review. |
| docs/phase31_artifacts.json | Created. Exact paths, hashes, sizes and superseded/final designation for generated outputs. | File audit after final run. |
| README.md and docs/IMPLEMENTATION_LOG.md | Modified. Reproduction commands, model provisioning, evidence, file map and limitations. | CLI/test outcomes below. |

Official code revision 7764ea0f912e53c92e82eb78a2a1631e92725fc8 and pretrained dinov2_vits14 weights are in ignored .cache/torch/. Each report records checkpoint hash, torch version, device and resolution. No training. GPU mode available in extractor but untested. Generated model files are upstream dependencies. Per-image diagnostic file paths and hashes are in phase31_artifacts.json. First experimental reports assigned ACCEPTED_STRUCTURAL to grid-locked fits. These are superseded. Final reports retain feature_gate_passed separately and mark their projections unreliable.

### Executed commands and evidence

From project root, with PYTEST_DISABLE_PLUGIN_AUTOLOAD=1:

- .venv/Scripts/python.exe -m pytest -q: 59 passed, three optional xFormers warnings in 62.11 s. Full Phase 1-3 regressions include SHA-256, sizes and mtime checks on all 11 inputs.
- After adding shape/dtype/channel order to descriptor cache identity, .venv/Scripts/python.exe -m pytest tests/unit/test_features.py tests/integration/test_dino_registration.py -q: six passed in 15.16 s, same three warnings. Inherited pyreadline3 emitted a destructor error after pytest completion.
- .venv/Scripts/python.exe -m cavi register31 --root .: completed five final CPU registrations. Runtime column excludes model initialization, file loading, reference inventory and export, and benefits from cached CAD features.
- .venv/Scripts/python.exe -m cavi.registration_evaluation --root .: generated comparison.json. Source landmarks never used to fit a transform.
- Logs: logs/phase31_tests.txt, logs/phase31_features_final.txt, logs/phase31_registration_final.txt, logs/validate_20261207T112503Z_b9b0708b31.log (prototype), logs/validate_20261207T112907Z_a9ed4fa2aa.log (interrupted concurrent run), logs/validate_20261207T113402Z_b2f57eeaa6.log (final). After orchestration timed out, ran tests and export sequentially to completion.

Phase 4 readiness is limited to broad candidate search. Evidence does not support precise projected absence highlighting. Phase 4 awaits authorization.

## Phase 3.2 codebase guide

The classical detector will consume the existing sanitized reference geometry. It can start from identity on a verified common grid or an original CAD-to-photo matrix from registration. Both are candidate search priors. Physical visibility requires separate evidence. A missing or fragmented reference gets a reason and remains in the inventory. Approximate and actual detected locations have separate meanings.

| Path | Change in Phase 3.2 | Responsibilities and flow |
|---|---|---|
| `src/cavi/reference_audit.py` | Created to compare cleaning and expose inventory evidence | Module CLI calls `discover_cases` and `audit_case`. The latter reuses `export_inventory`, `load_image` and `decode_mask`, then adds raw dispersion, proposed opening support, descriptive category and anchor metadata, and pixel-based photo comparisons. Writes JSON, CSV and overlays. `opening_support` is diagnostic only. |
| `config/reference_categories.json` | Created to make category hints and anchor area configurable | Read by the audit CLI. Names supply provisional categories. Supported geometry and relative rendered area identify anchor candidates. |
| `tests/unit/test_reference_audit.py` | Created to exercise blended stencils and audit metrics | Uses the existing parser and OpenCV synthetic stencil geometry. |
| `tests/integration/test_inventory.py` | Updated to check real washer retention | Calls the existing inventory exporter on both cases and tests the smallest visible front washer ring. |
| `docs/phase32_development_labels.json` | Created to preserve observable development labels and ambiguity | Manual CAD and photo review. Evaluation-only input for future scoring. |
| `docs/TEST_RESULTS.md` | Created to record audit evidence and execution outcomes | Documents verified dimensions, measurements, CLI checks and regression results separately from the guide. |
| `docs/IMPLEMENTATION_LOG.md` | Updated to document the actual reference audit flow and handoff | Project guide. Earlier numerical entries are historical. |

`python -m cavi.reference_audit --root .` writes under `outputs/diagnostics/reference32/<case>/<run>/`. `inventory.json` and existing raw/support masks, CAD crops and overlays come from the Phase 2 exporter. `reference_audit.json` adds coordinate and support metadata. `reference_table.csv` summarizes it. `opening_overlay.png` shows the alternative, without changing selected support. Existing commands and inference paths remain compatible. Evaluation labels are outside the call graph.

## Phase 4 codebase guide

The inspect command calls inspect_case for each discovered case. It reuses original
CAD support from extract_parts, selects identity for matching original grids,
computes each real edge distance map once, searches transformed mask contours,
deduplicates locations and assigns class-specific candidate slots using Hungarian
matching with dummy slots. Each assigned candidate receives luminance and texture
evidence from the transformed support mask and a surrounding ring excluding small
neighbor components. Large supporting plates remain valid ring context.
Class-specific rules produce provisional PRESENT or UNCERTAIN. Unsupported
reference entries receive NOT_VERIFIABLE and their reference reason. Current
finite search and visibility limits leave physical absence unresolved.

| Path | Phase 4 change and reason | Responsibilities, inputs/outputs, calls and dependencies |
|---|---|---|
| src/cavi/classical.py | Created for independent classical matching | candidates transforms CAD contours over real distance maps, deduplicate merges nearby same-part hypotheses, evidence measures mask/ring luminance and gradients, assign uses SciPy dummy matching, verdict applies config. Called by pipeline. OpenCV/NumPy/SciPy. |
| src/cavi/pipeline.py | Created to run all inspections and export initial visuals | inspect_case loads original inputs, uses parser/category helper/classical routines, writes all item statuses and candidate evidence with source hashes, config and coordinate reliability. OpenCV/CSV/JSON. |
| config/classical.json | Created for explicit baseline search and evidence defaults | Read by pipeline. Finite translation radii, orientation and scale variants, class-specific provisional rules. Development defaults require further measurement. |
| src/cavi/cli.py | Modified to expose inspect | Lazy backend import. Existing commands preserved. |
| pyproject.toml | Modified for baseline assignment dependency | SciPy required for CPU assignment. DINO initialization remains optional. |
| tests/unit/test_classical.py | Created for geometry and cue regressions | Synthetic translation/rotation, luminance, texture, invalid cue and assignment overlap checks. |
| tests/integration/test_classical_reports.py | Created for normal entry-point verification | Runs inspect in a subprocess across both cases, validates all per-part reports and output artifacts. |
| README.md | Modified for usage | Documents inspect and baseline limitations. |
| docs/TEST_RESULTS.md | Modified for executed evidence | Stores results, measured errors and remaining acceptance limitations. |
| docs/IMPLEMENTATION_LOG.md | Modified for actual call flow | This guide and registry. |

Generated outputs follow outputs/<case>/<image>/<run>/. report.json retains every
expected identity, source hashes, candidates, raw cues, invalid flags and reason.
report.csv summarizes decisions. cad.png colors sanitized support. real.png marks
candidate contour hypotheses for PRESENT and approximate CAD regions for unresolved
items. Source masks remain authoritative. No evaluation manifest enters inference.
## Final delivery file map

### Visual corrections

- `src/cavi/fastener.py` fits a local CAD-seeded ellipse and tests distributed
  lightness steps, excluding an independently assigned head and transparent
  pixels. The pipeline invokes it only for unresolved washers.
- `src/cavi/pipeline.py` verifies borderline local heads using photo edges,
  contrast and texture. It supplies confirmed head matches to the washer
  verifier and retains the existing assignment and absence logic.
- `src/cavi/classical.py` recognizes the secondary evidence and resets slot
  indices before each assignment pass. Primary class thresholds are unchanged.
- `src/cavi/structure.py` can trace open arcs for washer overlays.
- `src/cavi/annotations.py` draws separate washer arcs and head outlines,
  with leader lines and collision-free label lanes on original-size images.
- `docs/visual_correction_labels.json` supplies ten development observations
  and explicit preservation checks to the offline evaluator and integration
  test. `src/cavi/evaluate.py --visual-baseline` adds before/after review without
  entering the runtime path.
- `tests/unit/test_fastener_rim.py` tests a partial oblique rim and a head with
  no washer. `tests/integration/test_classical_reports.py` verifies the targeted
  observations and structural verdicts through the shipped CLI.

### Completion changes

- `src/cavi/structure.py` verifies directional boundary agreement across
  structural surfaces and retrieves photo-edge segments near fitted hardware
  contours. The shared pipeline calls both OpenCV routines.
- `src/cavi/pipeline.py` caches per-case geometry, preserves a local proposal,
  runs wider search on unresolved hardware, checks the assembly footprint and
  competing sites, and exports boundary-supported locations and absence contours.
- `src/cavi/classical.py` accepts an optional candidate-center mask in its
  distance-transform search. Earlier callers can use the original interface.
- `src/cavi/mask_parser.py` runs connected component analysis inside each raw
  stencil extent, restoring global boxes, centroids and contours at construction.
- `src/cavi/appearance.py` measures structural embeddings and prioritizes
  eligible proposals for optional hardware diagnostics.
- `src/cavi/evaluate.py` supports a distinct output path so reviewers can
  reproduce completion metrics while preserving the previous delivery.
- `tests/unit/test_completion.py` checks distributed structure support,
  unrelated single-edge rejection, displaced inverted retrieval and edge tracing.

CLI inspect and app.py both call pipeline.inspect_case. The pipeline loads
references with data_loader and mask_parser, gets candidate geometry from
decision, then calls classical for proposals and candidate measurements. The
same-grid prior uses structural boundary support. Hash-matched saved registration
can seed extra searches when identity has weak support. decision checks fixed
expected sites, with local offset verification for dark ambiguous openings.
Positive candidates compete in SciPy assignment. The pipeline reports all
expected items even when reference support is absent. Optional appearance calls
features and adds CAD and sibling diagnostics to candidates. CLI and app use
the same JSON, CSV, side-by-side and individual overlay writer.

| File | Responsibility and change |
|---|---|
| src/cavi/pipeline.py | Shared inspect_case orchestration, prior selection, verify_site, unique assignment, disposition and artifact export. Calls loader, parser, decision, classical, optional appearance, and inventory PNG writer. |
| src/cavi/classical.py | Existing chamfer and candidate cue routines. assign now accepts a positive-evidence gate and handles bolt/nut competition while preserving washer slots. |
| src/cavi/decision.py | Computes geometry, fixed footprint contrast/texture and absence patterns using OpenCV/NumPy. Called by pipeline. |
| src/cavi/appearance.py | Provisions optional extraction, pools mask-aware CAD and real candidate embeddings, and forms a bank of strongly supported real siblings. Calls features. |
| src/cavi/features.py | Existing pinned extractor now bounds its descriptor cache. |
| src/cavi/evaluate.py | Offline CLI joins reports to development observations and the archived baseline. Runtime inference never imports it. |
| docs/final_structural_labels.json | Separate visual annotations for six structural observations. Read only by the offline evaluator. |
| src/cavi/cli.py | Adds mode and optional device flags to the existing inspect interface. |
| app.py | Streamlit entry point. Discovers cases or stages explicit uploads in a temporary directory, calls inspect_case, renders and downloads its results. |
| config/classical.json | Adds expected-site evidence thresholds for transparency and reproducibility. |
| pyproject.toml | Adds the dashboard installation extra. |
| tests/unit/test_final_decision.py | Tests dark holes, bare plate, occlusion, competing head identities and optional model fallback. |
| tests/integration/test_dashboard.py | Exercises controls and shared inspection through Streamlit AppTest. |
| README.md, docs/TEST_RESULTS.md, docs/IMPLEMENTATION_LOG.md | Reviewer quick start, measured results, and this codebase guide. |

Run outputs are isolated by case, photo and unique run suffix. Prior run artifacts
remain available. Evaluation summaries are generated outside dataset.
