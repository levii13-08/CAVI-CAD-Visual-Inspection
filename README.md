# CAVI

See [installation and development](docs/INSTALLATION.md) for fresh-clone setup,
dependencies, repository contents and test prerequisites. The original dataset
is supplied separately; a fresh clone opens the dashboard in upload mode.

## Reviewer quick start

The [latest visual corrections](docs/TEST_RESULTS.md#final-visual-corrections)
cover the reviewed washer and fastener misses. Annotated images identify each
head and washer separately with leader lines.

The final pipeline verifies major surfaces from direction-compatible photo
boundaries, checks contested hardware with a wider search, and traces visible
hardware edge segments where supported. The dashboard and CLI share this engine.
See the completion section in [test results](docs/TEST_RESULTS.md) for the
before/after comparison, limits and exact artifact paths.

CAVI inspects visible assembly components against a CAD render and stencil
inventory. The classical path requires no model download, paid service or GPU.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e '.[dashboard,test]'
.\.venv\Scripts\python.exe -m cavi inspect --root .
.\.venv\Scripts\python.exe -m streamlit run app.py
```

Run from the project directory. The app offers supplied photos and four-input
upload, filters and per-component evidence, elapsed time and report downloads.
For new CLI cases, add a folder under dataset and explicit roles under
config/cases using either supplied manifest as an example. The loader validates
the stencil encoding, JSON schema and CAD/stencil dimensions.

```mermaid
flowchart LR
  A[CAD, stencil, mapping, photo] --> B[Validated mask inventory]
  B --> C[Identity and archived spatial hints]
  C --> D[Local and expanded contour search]
  D --> E[Classical candidate and expected-site evidence]
  E --> F[Unique assignment and verdicts]
  E --> G[Optional DINOv2 candidate and sibling scores]
  F --> H[CLI exports and Streamlit]
  G --> H
```

The checker compares candidate boundaries to Canny distance maps and measures
relative Lab lightness and texture on mask support versus a neighbor-excluding
ring. Association combines positive classical evidence with geometry and a soft
displacement cost. Empty sites are evaluated at an independent expected region.
Secondary offset sampling helps when a dark opening is slightly misaligned.
An absence applies to the observable site and searched region in that image.
Red and amber regions marked “approx” are original-coordinate search priors.
Green contours are fitted template hypotheses on observed candidates.

For optional AI evidence, install `.[registration]`, then run
`python -m cavi.features --download --root .` once. This downloads pinned Meta
DINOv2 code and weights into the ignored project cache. Consult the upstream
DINOv2 LICENSE and model card when redistributing. Subsequent inspection is
offline. Use `inspect --mode hybrid` for CAD and sibling evidence, `--mode cad`
or `--mode sibling` for each cue separately, and `--device cuda` with a compatible
CUDA PyTorch installation. Model setup failure falls back to classical and
records why. AI scores are diagnostic pending evidence of independent benefit.

Exports are under `outputs/<case>/<image>/<run>/` and include `comparison.png`,
`real.png`, `cad.png`, `report.json` and `report.csv`. The JSON carries original
coordinates, candidate and expected-site measurements, decision reasons and
source hashes. Use the [test and evaluation report](docs/TEST_RESULTS.md) for
measured results and limitations. Older implementation notes below describe
prior phases.

For the complete regression suite, install `.[dashboard,test,registration]`,
provision the DINOv2 cache as above, then run `python -m pytest -q`.

Run the classical CPU baseline with `python -m cavi inspect --root .`.
It reads config/classical.json and config/reference_categories.json and exports
real.png, cad.png, report.json and report.csv under outputs/<case>/<image>/<run>/.
This command requires no model initialization or weight cache. Identity is the
initial search hint on matching original grids. Different grids abstain pending
a validated prior. The present baseline uses conservative provisional presence
rules and abstains on absence where visibility and displaced-part coverage remain
unverified. Scores are raw geometric measurements. See docs/TEST_RESULTS.md for
development-label outcomes and known errors.

The historical phase notes below document earlier implementation stages.
The current code includes inspection, optional DINOv2 evidence, assignment and
the Streamlit UI described in the quick start above.

## Setup (Python 3.10+)

From the project root on Windows PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e '.[test]'
$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD = '1'
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m cavi validate --root .
```

Dependencies are specified only in `pyproject.toml`. The development environment
used here may inherit existing packages via `--system-site-packages` to avoid
duplicating large installed packages; a fresh environment uses the commands above.
Disabling pytest plugin autoload isolates this suite from unrelated global plugins;
the suite requires only pytest's built-in fixtures and plugins.
No GPU, weights, or network access is required at runtime in Phase 1.

## Inputs and manifests

Original `dataset/` contents are read-only inputs and ignored by Git to avoid
accidental inclusion. Back them up separately; ignore rules are not filesystem
write protection. No code writes inside dataset/.

`config/cases/<case-folder>.json` assigns each actual file explicitly. New case
folders require manifests; unidentified files fail discovery rather than being
silently skipped. Fields are version (1), case, cad, mask, mapping, inspections,
mapping_key, role_evidence, and optional mask_alias_reason. Paths are relative to
the case folder and must stay inside it. Every file must have exactly one role.
The two supplied manifests contain Phase 0 role evidence, not detection answers.
TestCase2 retains its original JSON key `0000_00.bmp` with an explicit association
to the supplied `Mask_00_00.bmp`; the mismatch produces a warning.

JSON mappings must contain one named list of entries with integer NodeId,
nonempty Name, and positive integer StencilValue. Stencil values must be unique;
names and NodeId may repeat. No part names or coordinates are encoded in the loader.

## Image guarantees and limits

Decoding uses contents, not filename extensions. Supported single-frame formats
are PNG, BMP, JPEG, TIFF, with supported uint8/uint16 grayscale, BGR or BGRA
decoded pixels. Unsupported palettes, one-bit, CMYK, grayscale-alpha and
multi-frame inputs fail explicitly. No EXIF rotation, scaling, compositing, or
grayscale conversion is applied. JPEG remains an inherently lossy source format.

Uncompressed 32-bit BMP storage is returned as BGRX, preserving its fourth byte
without interpreting it as alpha. Arrays are read-only. Metadata distinguishes
channel order, sample depth, source mode, dimensions and BMP storage depth.
CAD/mask dimensions must match; inspection dimensions may differ. Original source
files remain authoritative for ancillary metadata not carried by pixel arrays.

The masks have red-only stencil values and boundary contamination. Phase 2 decodes
the verified uint8 red-only convention, with opaque fourth byte, and rejects other
encodings pending verification. Visibility in real photographs is not inferred.
No photograph is designated a verified complete reference.

## Outputs and diagnostics

`python -m cavi validate` prints JSON metadata to stdout, diagnostics to stderr,
and a unique log under `logs/`. Exit 0 means valid Phase 1 inputs; exit 2 reports
an actionable input/I/O error. This is not an inspection/presence report.
Use `--log-level DEBUG|INFO|WARNING|ERROR` to control verbosity.
The source checkout is the default root; pass `--root` for other layouts or
non-editable installations. Images are loaded sequentially to bound memory.

See `docs/IMPLEMENTATION_LOG.md` for the actual call graph, file registry, and
executed validation results. Detection performance has not been evaluated.

## Phase 2 reference inventory

```powershell
.\.venv\Scripts\python.exe -m cavi inventory --root .
```

Outputs are under `outputs/diagnostics/<case>/<UTC+unique run>/`: `inventory.json`,
`raw_overlay.png`, `support_overlay.png`, one full-resolution exact binary raw mask
per JSON entry (including empty ones), and ROI-local support masks/CAD crops for
qualifying regions. Source hashes and policy values accompany each report.
Green boxes indicate supported diagnostic ROIs; amber indicates unresolved
multi-region support. Numbers are stencil values, not detection decisions.
Overlays visualize raw/support pixels separately. CAD crop rectangles include
context; paired support masks identify the actual labeled pixels within them.

IDs derive from case identifier and stencil value, not names or JSON ordering.
`instance_id` denotes an expected identity, not a confirmed physical count. All
disconnected regions remain grouped per label. Multiple substantial components
receive `AMBIGUOUS_MULTIREGION`; there is no automatic connected-component splitting.
Duplicate names are accepted; duplicate stencil assignments remain errors.

Policy defaults: 8-connected components of at least 64 pixels containing at least
9 pixels after a 3x3 erosion. These are conservative diagnostic defaults, not
calibrated truth. Change with `--min-component-area` and `--min-core-area`.
Qualifying components retain their original boundaries; erosion is only a support
test. Tiny/thin genuine objects can be rejected, so raw evidence is always saved.

`SUPPORTED_ROI` means one substantial region; `AMBIGUOUS_SUPPORT` means only
small/thin fragments; `NO_RENDERED_SUPPORT` means zero label pixels. None means
PRESENT/ABSENT in the physical assembly. Hidden versus omitted versus corrupt
exports cannot be resolved from a zero mask alone. Missing items remain in JSON.
Unmapped nonzero mask values are reported and displayed in the raw overlay.

Coordinates remain at original CAD resolution. Boxes are `(x0,y0,x1,y1)` with
exclusive upper bounds; centroids and contour points are global CAD coordinates.
Contour hierarchy preserves holes. Support masks and crops are local to the box.
CAD/mask dimension mismatches are rejected; no implicit resizing occurs.

## Phase 3 registration

```powershell
.\.venv\Scripts\python.exe -m cavi register --root .
```

Each photo gets `registration.json`, `before_unregistered.png`,
`after_hypothesis.png`, `structural_anchors.png`, and `real_edges.png` under
`outputs/diagnostics/registration/<case>/<image>/<run>/`. Display images use a
maximum side of 800 pixels; matrices and part polygons use original coordinates.
The before overlay uses image-size normalization only, not a registration.

Derived CLAHE grayscale is used for feature matching; original color pixels are
unchanged. Nonopaque photo pixels and their immediate neighborhoods are excluded.
CAD labels covering at least 8% of rendered support identify structural surfaces;
small-component boundaries are excluded from SIFT. External surface contours
provide anchors independent of fastener holes, without hardcoded part names.

RANSAC evaluates similarity, affine and homography in that order. The first model
passing inlier count/coverage, residual, edge overlap, projection geometry and
eight subset-refit stability checks is retained. These are documented defaults,
not calibrated probabilities. No model can establish 3D visibility or guarantee
that different depth planes share one transform.

When feature registration fails, coarse scale/translation search on long edges
penalizes unexpected interior edges, then refines translation locally. Its result
is always `FALLBACK_SEARCH`, never a reliable transform. The real dataset currently
uses this path for all five images. Broad per-part search windows add 15% of the
photo's maximum dimension around provisional projections (4% for an accepted
structural mapping). These windows are neither detections nor proof of absence.
`FAILED` indicates no usable hypothesis; no matrix or projection is fabricated.

All outputs set `presence_inference_allowed=false` and per-item
`projection_reliable_for_absence=false`. Confidence concerns geometric support
only. Case2's perspective mismatch remains visible, even though coarse outlines
locate the assembly. Never use fallback overlays as final absence highlights.

Tests use a short `.pytest_tmp/` base to avoid Windows path-length limits and
importlib mode to distinguish identically named unit/integration modules. This
directory is pytest-owned temporary output and is ignored by Git.

## Phase 3.1 structural search

Install the registration extra and provision the pinned official DINOv2 ViT-S/14 once. Subsequent registration runs load the project-local cache offline.

```powershell
.\.venv\Scripts\python.exe -m pip install -e '.[test,registration]'
.\.venv\Scripts\python.exe -m cavi.features --download --root .
.\.venv\Scripts\python.exe -m cavi register31 --root .
.\.venv\Scripts\python.exe -m cavi.registration_evaluation --root .
```

The full regression suite now includes a real pretrained-model integration test requiring this cache. The CLI uses CPU. Each final report under outputs/diagnostics/registration31 records model provenance, patch pairs, regional support and run time. comparison.json links the selected reports and original-coordinate landmark measurements. The original register command remains available for comparison.

All five images use FALLBACK_SEARCH. The DINO fit agrees closely at patch centers in TestCase1, but patch spacing limits geometric precision. TestCase2 uses a bounded affine refinement of the original search estimate. Use the broad search windows for later candidate matching. The outputs do not authorize absence highlighting.
