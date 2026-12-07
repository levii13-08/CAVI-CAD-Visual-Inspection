# Phase 3.2 dataset audit and validation

## Final visual corrections

The earlier completion table below remains the comparison baseline. The user
confirmed ten additional visible components during visual review. These labels
are stored in `docs/visual_correction_labels.json` for offline evaluation and
integration tests. The detector does not load them.

| Confirmed observations | Before | Corrected |
|---|---:|---:|
| Lower-left and lower-right washers in the three edited Case1 photos | 0/6 PRESENT, 6 UNCERTAIN | 6/6 PRESENT |
| Upper-left washer and head in TestImage and TestImage2 | 0/4 PRESENT, 4 UNCERTAIN | 4/4 PRESENT |

A partial washer stencil includes an occlusion seam where the CAD head
overlaps it. Fitting the entire visible contour could therefore fail even when
the photo shows a clear outer rim. The secondary verifier excludes the matched
head before testing a bounded ellipse against lightness changes on its inner
and outer sides. Support must cover multiple sectors in three quadrants. A
controlled negative with a bright head and an unrelated straight edge remains
unverified, while a partially visible elliptical rim is recovered.

The upper-left head in the first two edits narrowly missed the original
chamfer cutoff. A separate near-site verification checks edge support across
quadrants, positive local contrast and texture. It applies only to close
geometry matches without contradictory expected-site evidence. The altered
TestImage3 head remains UNCERTAIN and its washer remains PRESENT.

| Supplied image | Present | Absent | Uncertain | Not verifiable |
|---|---:|---:|---:|---:|
| TestCase1/BG_00.png | 12 | 0 | 2 | 18 |
| TestCase1/BG_00_TestImage.png | 10 | 2 | 2 | 18 |
| TestCase1/BG_00_TestImage2.png | 12 | 0 | 2 | 18 |
| TestCase1/BG_00_TestImage3.png | 11 | 0 | 3 | 18 |
| TestCase2/BG_00.png | 5 | 2 | 1 | 24 |

The additional four promoted results are on the related Case1 base photograph
and outside the ten newly confirmed observations. These counts are descriptive,
with no independent generalization claim. No global matching threshold changed.

The latest JSON reports are indexed by `outputs/visual_corrections_evaluation.json`.
Each report directory also contains `report.csv` and all three overlays.
The final five-image gallery is `outputs/visual_corrections_gallery.jpg`.
The two annotation lanes distinguish head and washer verdicts using separate
outlines and leader lines. Uncertain and absent locations still carry the
approximate marker where applicable.

- Ran `$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD='1'` followed by
  `.\.venv\Scripts\python.exe -m pytest -q`. **73 passed** in 128.69 s,
  with three optional xFormers warnings (`logs/visual_corrections_tests.txt`).
- Ran `python -m cavi inspect --root . --mode classical` and repeated with
  `--mode hybrid`. All five images exported in each mode. Both runs agreed on
  all verdicts and overlay pixels. Each JSON report and CSV contains 32 rows.
  All 36 previously present and four previously absent verdicts were retained,
  as were all six previously verified structural statuses.
- Reproduced the before/after comparison with `python -m cavi.evaluate
  --visual-baseline outputs/completion_evaluation.json --output
  outputs/visual_corrections_evaluation.json logs/visual_corrections_classical.json
  logs/visual_corrections_hybrid.json`.
- Visually inspected the five real/CAD pairs and checked original-coordinate
  bounds. All 11 dataset hashes and modification times match the Phase 1
  snapshot.

## Completion verification

The assignment workflow passed verification on the supplied inputs. The
previous delivery metrics below are historical.

| Image | Present | Absent | Uncertain | Not verifiable |
|---|---:|---:|---:|---:|
| TestCase1/BG_00.png | 8 | 0 | 6 | 18 |
| TestCase1/BG_00_TestImage.png | 6 | 2 | 6 | 18 |
| TestCase1/BG_00_TestImage2.png | 8 | 0 | 6 | 18 |
| TestCase1/BG_00_TestImage3.png | 9 | 0 | 5 | 18 |
| TestCase2/BG_00.png | 5 | 2 | 1 | 24 |

The seven historical hardware verdicts remain 4/4 present and 3/3 absent.
All six structural observations changed from uncertain to present. The combined
development set has 10 correct presences and 3 correct absences out of 13.
These are observations from two related case assemblies, including four edited
views of one scene. Generalization has not been quantified.

Of the previous 33 uncertain rows, 13 became present and 20 remained uncertain.
Four previous present calls became uncertain where prior matches picked a
neighboring hex face for the threaded-shaft region. Remaining hardware issues
include distorted washer boundaries, narrow or occluded geometry and ambiguous
identity. TestImage3 shows an identifiable washer with a locally altered head
region. Head identity remains uncertain. The fourth absence refers to the
visible head region on the edited-out Case1 stack. Visual comparison confirms
that region is bare in the edited photo. Exact underlying hardware identity
remains unverified and this observation stays outside the scored hardware set.

Boundary verification uses direction-compatible photo edges with bounded
translation and independent support checks across four sides. Median matched
structural boundary distances were 3.5–4.6 original pixels. These are fit
residuals. They do not measure independent localization accuracy. Hardware
outlines now use observed edge segments near the fitted contour when enough
support exists. Absence marks trace approximate expected CAD contours. A
controlled end-to-end sample displaced an asymmetric template and rotated it
180 degrees. The pipeline reported PRESENT, 180 degrees, and center (158,135)
against planted center (158.5,136). The supplied edited washer remains present
under orientation change. The views cannot establish physical inversion
ground truth for that edit.

Hybrid ran on all five supplied photos and produced the same verdicts and
overlay pixels. Structural DINOv2 cosine was .442–.841. The score varied
across render/photo pairs that already had corroborating boundary evidence.
DINOv2 remains diagnostic on structural and hard hardware candidates because
these data do not show a reliable additional decision benefit.

Final CPU wall time was 39.71 s classical and 50.71 s hybrid across all photos,
versus prior observed runs of 72.45 s and 94.26 s. Process loads differed, so
these are runtime observations rather than controlled speedups. A clean CPU
profile of a staged Case2 inspection took about 4.35 s, including 1.27 s in
reference extraction and 0.44 s in candidate search. Cropping connected
component analysis to each raw stencil extent avoids most full-frame work
while keeping original coordinates. The profile is in logs/completion_profile.txt.

- Ran the existing `cavi inspect --root .` and hybrid mode for all five real
  inputs. Verified all 160 entries, PNG decoding, CSV row counts and original
  coordinate bounds. Inspected all final overlays and changed hardware crops.
- Full regression `python -m pytest -q` passed **72 tests** with three
  optional xFormers warnings. This includes the Streamlit interaction and
  downloads check, structural positive/single-edge negative fixtures, and the
  inverted template fixture. The HTTP dashboard health endpoint returned
  `ok`. The same pipeline passed the staged custom-input run in the previously
  verified clean Windows venv without PyTorch.
- All 11 original file hashes and modification times matched.
- Reproduce offline review with `python -m cavi.evaluate --output outputs/completion_evaluation.json logs/completion_classical.json logs/completion_hybrid.json`.
  That artifact links exact run folders. Visual reviews are retained in
  outputs/completion_gallery.jpg and outputs/completion_changed_crops.jpg.

See **Final delivery evaluation** at the end for current results.

**PASS.** Both reference inventories preserve all expected IDs and report uncertainty explicitly. The existing component-plus-core cleaner remains selected.

| Case | Original grid | Listed IDs | Supported | Ambiguous fragments | Zero pixels | Raw connected components |
|---|---:|---:|---:|---:|---:|---:|
| TestCase1 | 4032 × 3024 | 32 | 14 | 15 | 3 | 4143 |
| TestCase2 | 2902 × 2176 | 32 | 8 | 14 | 10 | 1805 |

Each case uses original-resolution 8-bit BGRA PNGs and an uncompressed 32-bit BMP decoded as BGRX, with stencil values in red, zero blue/green and a stored fourth byte of 255. JSON maps a single mask key to entries with NodeId, Name and StencilValue. Case2's key is `0000_00.bmp` and the explicit alias resolves it to `Mask_00_00.bmp`. No unmapped nonzero values occurred. CAD and mask dimensions match in each case. Mismatches are rejected. Boxes are upper-exclusive in original CAD coordinates. Contours and centroids are global, and support masks are local to their boxes.

The alternate elliptical opening used 7 px and 5 px kernels and minimum areas of 305 and 158 px respectively. It retained the same IDs. Inspection of all raw, selected and alternate overlays confirmed that both retain coherent regions. Opening removed additional boundary pixels with no resolved IDs. The smallest visible front washer ring in Case1 retained 12,537 pixels under the existing method versus 12,450 after opening. The narrow Case2 side bolt retained 4,079 versus 4,074. Keeping the existing selection preserves those pixels. Raw masks and per-ID area, components, bounds, fill and RMS dispersion remain auditable. For example, TestCase1 small-washer IDs 4 and 5 have RMS dispersions of roughly 650 and 571 px despite sparse support. The two small-washer-named labels in Case2 are also dispersed. Nonzero fragments are consistent with interpolation but cannot always be distinguished from genuinely thin support. Zero pixels also leave occlusion versus export omission unresolved.

All five real images are inspection inputs. In TestCase1 the base and three variants share exact pixel values outside each edit's bounding rectangle. Whole-image pixel agreement including alpha was 99.15%, 98.74%, and 99.69%, respectively. Visual crops show upper-right removal and orientation/appearance edits in the first two variants and a noisy upper-left head in the third. The base photograph is unverified as a complete real reference. TestCase2 shows two observable lower bolt heads and exposed upper cover holes. Development annotations were made by visually comparing photo crops and CAD stencil locations without detector predictions. They exclude ambiguous head identities and hidden hardware. These data provide smoke tests, with no independent detection accuracy estimate.

The previous registration reports map original CAD xy to original photo xy via inverse real working scale, fitted working transform and CAD working scale. DINO patch centers are mapped from the resized patch grid to original coordinates. Comparing the saved Phase 3.1 hypothesis to identity on the same original grids and the existing manually marked landmarks gave 18.35 px for both on each related Case1 image and 20.18 px for identity versus 20.93 px for Phase 3.1 on Case2. The Case2 difference is smaller than annotation uncertainty. Use both as provisional priors. The masks do not establish physical visibility and the global estimates cannot certify absence projections.

## Executed checks

- `python -m cavi.reference_audit --root .` in the project venv passed for both cases and compared all five photos. Reviewed the six overlays and close-ups of the thin washer and side hardware.
- `python -m cavi validate --root .` in the project venv passed on all assets. Output is in `logs/phase32_validate.json`.
- `$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD='1'` followed by `.\.venv\Scripts\python.exe -m pytest -q` passed 61 tests in 62.82 s. Three warnings reported optional xFormers unavailable. Covered blended intermediate labels, washer retention, encoding, mismatched dimensions, grouped disconnected support, all inventory entries, both cases and earlier DINO/registration regressions.
- PowerShell `Get-FileHash -Algorithm SHA256` snapshots taken before the audit and after the smoke checks matched for all 11 original files.

Output folders are `outputs/diagnostics/reference32/TestCase1/20261207T120117Z_a7ee480b70/` and `outputs/diagnostics/reference32/TestCase2/20261207T120127Z_8c91e0f475/`. Each contains the report, table and cleaning diagnostics.

## Phase 4 classical baseline

Status PARTIAL. The CPU-only inspect CLI processes all five photos and exports
all 160 expected-item records with JSON/CSV and real/CAD overlays. The current
verdict policy abstains on absence because search coverage and physical visibility
are unverified. There are no ABSENT outputs. Reliable absence decisions and their
expected-location highlighting remain outstanding acceptance work.

Identity was selected as the initial same-grid prior based on Phase 3.2 evidence.
Existing registration was preserved. The baseline supports rotation by -15/0/15
degrees, scales .9/1/1.1, translation radii .45 and 1.5 equivalent diameters, and
four deduplicated candidates. Expanded search runs for every eligible component.
Large surfaces exceeding one-quarter image maximum dimension abstain pending
visibility confirmation. This cap and finite radii are implementation choices.
Different image grids receive explicit non-verifiability pending a usable prior.

The ring initially excluded plate pixels, which incorrectly invalidated many
luminance/texture cues. Fixed the exclusion to small neighboring labels. No
thresholds were changed after comparing the development outcomes.

| Image | PRESENT | ABSENT | UNCERTAIN | NOT_VERIFIABLE |
|---|---:|---:|---:|---:|
| Case1 BG_00 | 7 | 0 | 7 | 18 |
| Case1 TestImage | 6 | 0 | 8 | 18 |
| Case1 TestImage2 | 7 | 0 | 7 | 18 |
| Case1 TestImage3 | 8 | 0 | 6 | 18 |
| Case2 BG_00 | 3 | 0 | 5 | 24 |

Seven development labels were checked after prediction. Four of four known
present observations were PRESENT. Three of three known absence observations
were UNCERTAIN. There were zero incorrect presences and zero incorrect absences
within these seven annotations, with determinate coverage 4/7. All other outputs
are unscored. Related edited photos and limited annotations prevent generalization
claims. The noisy Case1 head is unscored and can produce a provisional presence.
The same physical head may be claimed by neighboring nut/bolt categories because
the initial assignment treats categories separately. This requires improvement.

Verified present examples had normalized chamfer .0167-.0342, relative L
difference +5 to +12, and L 10th-to-90th percentile range 76-97. Known absence
examples had chamfer .0525-.0686, relative L difference -8 to -1, and texture
range 22-118. The missing washer can match a textured neighboring region during
expanded search, showing why texture alone is insufficient. Full measurements
are preserved in outputs/phase4_evaluation.json. Rules are provisional thresholds,
with no probability calibration.

Execution used the project virtual environment:

- `python -m cavi inspect --root .` completed all five images. Initial stdout
  is in logs/phase4_smoke.json. The integration test repeated the command after
  the cue correction and wrote the final image-specific run outputs.
- `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python -m pytest -q` completed
  **65 passed, three optional xFormers warnings in 92.57 s**. Full output is
  logs/phase4_tests_final.txt. Tests cover transformed edge matches, ring cue
  validity, dark/bright and flat surfaces, tiny/invalid support, dummy assignment,
  duplicate same-category candidates, washer/bolt overlap, and all real exports.
  Existing registration failures, dimensions and integrity regressions also ran.
- Verified all original SHA-256 and exact modification times against the Phase 1
  baseline after output inspection.

Visually reviewed all ten real/CAD images via a contact sheet. Supported masks
and candidate contours appear at plausible fastener positions. Some contour
matches include nearby hardware or surrounding edges. Amber expected boxes
remain approximate and may overlap green detections of different mapped parts.
Gray identities with no reference location are available in the report and
legend without fabricated coordinates. Current visuals need improved expected
versus detected labeling and confidence handling before final demonstration.

Remaining work includes robust absence evidence, full visibility reasoning,
broader displacement coverage, geometric candidate validation, matching across
ambiguous category names, observation-derived boundaries, and fine expected
localization. The baseline is saved for ablation. Phase 5 requires authorization.

## Final delivery evaluation

**PARTIAL.** The classical path and the optional DINOv2 evidence path process the
supplied assemblies and report all 160 expected records. Broad spatial priors,
unverified component identities and limited independent data constrain the scope.

### Failure analysis and corrections

- The edited-out Case1 washer had an excellent-looking local alternative on
  patterned background. The top saved Phase 4 candidate was centered at
  (3056,1266) versus the expected box [2658,879,2935,1134]. The original search
  confused background and independent site evidence was missing. The fixed-site
  measurement now sees a flat interior and plate context. A boundary-supported
  silhouette excludes expanded candidates in the background.
- The Case2 top holes produced chamfer alternatives on their rims. At the
  expected site the cores are dark relative to the surrounding plate across
  multiple angles. One core sample crossed the hole rim. Rechecks at bounded
  offsets resolve the disagreement while the reported expected region stays
  tied to the CAD prior. No inferred physical absence outside the observable
  search region is claimed.
- Candidate visibility and brightness/texture validity now gate assignment.
  Bolt and nut labels compete for a shared head category and washers retain a
  separate slot. A soft location cost and ambiguity margin leave unresolved
  ownership uncertain. The silhouette gate is only used when supported by
  assembly boundary evidence. It can limit recovery of parts outside the
  assembly outline.
- The Phase 3.2 mask comparison remains applicable. Conservative cleaning
  preserved thin visible rings and narrow hardware. Missing stencil support
  and ambiguous fragments remain unverified. No new morphology was applied.

### Actual per-image verdicts (classical)

| Supplied image | Present | Absent | Uncertain | Not verifiable |
|---|---:|---:|---:|---:|
| TestCase1/BG_00.png | 6 | 0 | 8 | 18 |
| TestCase1/BG_00_TestImage.png | 5 | 2 | 7 | 18 |
| TestCase1/BG_00_TestImage2.png | 6 | 0 | 8 | 18 |
| TestCase1/BG_00_TestImage3.png | 7 | 0 | 7 | 18 |
| TestCase2/BG_00.png | 3 | 2 | 3 | 24 |

These 160 report entries include unscored hypotheses. Four absence outputs
include the three historical verified observations and a separate head-region
verdict at the same edited Case1 site. The exact hardware identity of that
additional head is unverified. All ten final real/CAD panels were visually
reviewed in the saved gallery. The red indications correspond to expected
regions rather than fitted candidate outlines. Fine localization error remains
unmeasured due to the lack of verified per-component coordinates. Phase 3.1
structural landmark errors are historical and do not measure final detections.

| Historical hardware development subset | Known present → present | Known absent → absent | Known absent → uncertain | Decisive coverage |
|---|---:|---:|---:|---:|
| Phase 4 | 4/4 | 0/3 | 3/3 | 4/7 |
| Improved classical | 4/4 | 3/3 | 0/3 | 7/7 |
| CAD DINOv2 evidence only | 4/4 | 3/3 | 0/3 | 7/7 |
| Sibling DINOv2 evidence only | 4/4 | 3/3 | 0/3 | 7/7 |
| Classical + DINOv2 evidence | 4/4 | 3/3 | 0/3 | 7/7 |

There were zero false present/false absent results and present precision was
4/4 within this development subset. Its six supplemental structural observations
all remained uncertain. On the combined 13 observations, present recall was
4/10, absent recall 3/3, and decisive coverage 7/13. Related photo edits, two
assemblies, and dataset-guided rule development preclude independent accuracy
or generalization claims. See outputs/final_evaluation.json for per-category
confusion and report paths.

Best candidate CAD cosine was approximately .537–.582 on verified present
and .291–.414 on known absence. Where valid same-image sibling exemplars
existed, similarities were approximately .741 for two present examples and
.525–.559 for two absent examples. The small dataset and missing Case1 sibling
support prevent testing a trustworthy AI decision threshold. AI scores are
retained for review and have no effect on verdicts. The scorer uses one crop
context around each of up to two classical scale/orientation hypotheses, so
systematic multi-resolution feature matching remains unfinished.

The measured classical run took 72.45 s total, median 9.88 s per image.
Hybrid took 94.26 s total, median 10.30 s per image. These wall times include
export and vary with concurrent work. Per-image timers omit reference inventory
and model setup. CAD-only and sibling-only evidence runs took 54.53 s and 49.74 s
total under different process loads. The clean CPU run took 50.11 s. These are
observed timings without a controlled speed comparison. CUDA was unavailable
in the tested build.

### Verification

- Full pytest initially revealed a dashboard selection-state bug. Switched
  widget choices to stable strings and reran. The suite then passed **69 tests**,
  including Streamlit AppTest clicking Run on TestCase2 and verifying summaries,
  evidence controls and downloads. Three optional xFormers warnings.
- Focused final decision suite passed **4 tests**, including the added displaced
  hardware case with blur and JPEG compression. The other checks cover bare
  plate, a dark hole, opaque/invalid pixels, unique head assignment and optional
  model fallback. Earlier tests cover rotation/scale, masks, registration and
  full CLI exports.
- Final full run used `$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD='1'` followed by
  `python -m pytest -q`. **70 passed, three optional xFormers warnings**.
  See logs/delivery_tests.txt.
- Launched Streamlit on localhost port 8765 and verified its HTTP health
  endpoint returned `ok`.
- The isolated Windows venv installed `-e '.[dashboard]'`. See
  logs/final_install.txt for dependency resolution. pip check passed. All five
  inspections passed with the same verdict counts and no PyTorch installed.
  Optional model initialization returned an explicit fallback reason. A staged
  custom input run used the same four file roles as the dashboard uploader and
  exported all 32 rows in hybrid-requested mode with the classical fallback.
- Ran `python -m cavi inspect --root . --mode <mode>` for classical, cad, sibling
  and hybrid. `python -m cavi.evaluate logs/delivery_classical.json logs/delivery_hybrid.json logs/delivery_cad.json logs/delivery_sibling.json`
  reproduced the comparison. The image outputs decoded successfully, each CSV
  contained 32 component rows, and expected and observed boxes were within the
  original photo bounds. All four modes produced identical overlay pixels.
- All 11 dataset SHA-256 values and exact modification times match the original
  Phase 1 snapshot.
