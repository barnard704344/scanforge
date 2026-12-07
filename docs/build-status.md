# Build status

Documentation checkpoint: 8 December 2026. This describes implementation and
known validation gaps, not a hardware certification or release guarantee.

## Confidence and pose diagnostics — 8 December 2026

Same-input CPU experiments tested angle rejection, confidence-weighted TSDF,
bounded pose refinement and reference-guided depth rejection. The observation
threshold stayed at four, independent of confidence sum. Synthetic analytic
planes checked normal estimation; synthetic integration checked observation
count separation. A uniform-weight control reproduced native full-scan rim width
within 0.0002 mm. Saved-scan file size/mtime preservation checks passed, and the
comparison plots were rendered and visually inspected.

Neither conservative angle rejection, confidence weighting nor the 47 accepted
held-out pose corrections produced a useful overall detail improvement.
Aggressive rejection added missing surface. Reference-guided rejection sharpened
four sectors but its all-twelve-sector gain was small and its reference introduces
bias. No experimental algorithm was adopted; there is no new NVIDIA or CPU/GPU
parity claim. Private inputs, geometry, metrics and analysis sources remain local.

The next discriminating input is a known stationary interval, to compare recorded
poses against a fixed-pose replay. Capture instructions and experiment details
are in [scan quality](scan-quality.md). Resolution remains the first priority.

## Controlled reconstruction baseline — 7 December 2026

Read-only saved-input diagnostics now compare measured depth, 1/8/24/64/186-frame
reconstructions, observation thresholds, and three TSDF truncation distances.
Poses and cleanup policies were held fixed. Full reconstruction reproduced the
previous 789,204-triangle surface within 0.0001 mm nearest-vertex deviation.
Original saved-scan file sizes and mtimes were verified unchanged. A known-width
synthetic ridge checked the profile routine; plots were visually inspected.

Matching the four rim sectors observable in every stage gives widths
1.80/2.19/2.11/2.14/2.42 mm. The full result broadens relative to short sequences,
with non-monotonic intermediate behaviour. Narrower TSDF bands did not recover
detail; lower observation thresholds introduced floating geometry. These findings
support controlled confidence and pose experiments, not an adopted algorithm fix
or dimensional accuracy claim. Single-view coverage is incomplete and the cause
has not been isolated. See [scan quality](scan-quality.md) for the method and
limitations. Private captures, plots and analysis scripts remain outside Git.

## Same-part manufacturer comparison — 7 December 2026

A supplied Creality Android project was inspected read-only. The user confirmed
the same part/side and High Quality mode. Its standard fused export includes the
support and surrounding scene; the comparison used an explicitly cropped raised
front surface and the ScanForge main surface, with rigid alignment only, no scale
change and identical untextured lighting. Private images, project records and
cropped geometry remain local.

The analysed Creality front contains 128,355 triangles versus ScanForge's 768,716,
with median edges about 0.622 versus 0.254 mm, yet shows better-defined raised tabs
and rim. Across 12 rim sectors away from the tabs, the median crest width at half
residual height is 2.11 mm versus 2.55 mm. Heights and small face-patch output
variation were similar. This identifies a feature-broadening problem rather than
evidence that more mesh density is needed. These output metrics do not establish
absolute accuracy, and different captures/observation counts and unverified
post-processing prevent attributing the difference solely to one algorithm.

The project contains 1,058 saved depth records; their 640×400 headers include
focal lengths and principal points matching the ScanForge factory model at half
scale. Stored record size is not proof of physical acquisition resolution. The
proprietary raw payload/configuration were not fully decoded or replayed in
ScanForge. Twofold geometric symmetry limits exact individual-tab correspondence.

Quality work remains first, now focused on pose consistency and controlled
edge-spread measurements during fusion. See [scan quality](scan-quality.md).

## Narrow-feature meshing with noise rejection — 7 December 2026

Offline surface generation now uses `surface-support-v1` depth cleanup on CPU and
WebGPU. It preserves raw depths at supported discontinuities, requires five
same-depth samples in a 3×3 neighbourhood, rejects intermediate flying pixels
between opposite near/far neighbours, and estimates grazing angle only within a
consistent surface. The blanket boundary erosion and 7×7 density test remain
exclusive to the original tracking/point-cloud cleanup. Tracking is unchanged.

The usual four-frame fusion threshold remains. Measured-surface extraction replaces
the 1%-of-largest component cutoff with `voxel-area-v1`: a disconnected component
must cover at least one voxel cell in area. The limit is 0.0625 mm² at Detail
spacing, independent of part size. Counts and cutoff are recorded in `mesh.json`.
Larger observed components remain available for explicit previewed island removal;
their repeated observation does not by itself certify that they are real details.

Synthetic checks retain a two-pixel strip both against invalid depth and against
a farther valid background. They retain shallow ribs without averaging depths,
reject intermediate flying returns, single pixels, 2×2 speckles, out-of-range and
non-finite depth, and grazing surfaces. Actual TSDF integration at 0.25 and 0.125 mm
retains the repeated strip and rejects isolated blobs seen in just one frame.
A small separate component under the old 1% threshold survives, while a sub-cell
fragment is removed; explicit cleanup masks still cut the result. Native WebGPU
preparation matches CPU output with label masks and distorted-camera remapping,
and the legacy preparation path remains covered.

A separate rebuild of the latest saved take used the same 186 poses, 0.25 mm
voxels, 0.75 mm truncation and four-frame threshold. The previous complete CPU
surface had 714,637 triangles; the new result has 789,204. The final component
pass removed 1,988 sub-cell fragments (4,978 triangles), preserving 659 observed
components for review. This is increased retention, not an accuracy improvement
established against a physical reference. The before/after images, PLY and open
surface STL remain private in Downloads; original scans and finished meshes are
unchanged. New raw-frame surface builds use the new profile automatically.

Validation: the full suite passed 435 checks across 55 modules. After refining
the sub-cell component cutoff, all 33 targeted mesh-detail, fusion and automatic
cleanup checks passed. CPU/GPU parity used the available native WebGPU software
adapter; no fresh NVIDIA or physical dimensional-accuracy acceptance is claimed.
Documentation file links and `git diff --check` passed.

## Scan quality priority and inherited capacity fix — 7 December 2026

Measured detail and resolution now take priority over additional workspace
features. The [scan-quality investigation](scan-quality.md) compares the Ferret
pipeline with OpenScan photogrammetry and records the controlled work still needed.
No private scan images, recordings or meshes are published with this documentation.

The upstream 65,536-brick GPU pool can fill during fine meshing. A saved Detail
take had 32,154 refused allocations, yet exported a surface without a capacity
retry. Offline fusion now discards an exhausted GPU volume and replays on the
dynamically growing CPU volume at the same voxel spacing. Logs explain the retry;
`mesh.json` records the first engine's counters under `fusion_fallback`. A failed
retry does not return the incomplete GPU surface. Live tracking is unchanged.

Read-only reconstructions of the saved take were written to separate local
outputs, preserving original scan file sizes and modification times:

| Reconstruction | Frames | Spacing | Blocks | Surface triangles |
| --- | ---: | ---: | ---: | ---: |
| Existing capacity-limited GPU output | 186 | 0.25 mm | 65,536 | 705,986 |
| Complete CPU reconstruction | 186 | 0.25 mm | 97,743 | 714,637 |
| Finer CPU grid | 186 | 0.16 mm | 221,256 | 1,767,181 |
| All accepted poses, current cleanup | 425 | 0.25 mm | 126,793 | 753,509 |
| All accepted poses, experimental gentler cleanup | 425 | 0.25 mm | 157,618 | 813,642 |

The capacity fix recovered missing edge coverage but did not explain most soft
detail. The finer grid mainly increased density and visible surface variation.
Its three-voxel truncation band also changed from 0.75 to 0.48 mm; this experiment
does not isolate optical resolution or establish a universally better spacing.
Cloud-to-surface distances are internal consistency checks, not accuracy against
the physical part. Additional accepted views and gentler filtering are not
automatically better geometry; the experimental filter is not enabled in production.

An inherited-filter synthetic test found that front-facing depth strips at
250 mm first survived the current full-resolution cleanup at widths of six or
eight pixels (missing or farther valid background), about 1.56–2.08 mm with the
audited intrinsics. A meshing-only experiment without additional erosion and with
a 3×3 support window retained narrower strips, while potentially admitting more
noise. Tracking defaults remain unchanged. Measured-reference and manufacturer
A/B captures are needed before establishing the remaining hardware ceiling or
promoting a new default profile.

Validation: 23 checks passed across fusion, capacity fallback, optimisation, mesh
exports, mesh tools and alignment masks. The capacity module was rerun after
adding source-policy retention assertions: two checks passed. Its native test
used a deliberately tiny WebGPU pool, verified overflow, identical-spacing CPU
replay and preserved source masking; no NVIDIA validation is claimed. The failure
test confirms that a failed retry cannot return the partial GPU result.

## ScanForge rename — 7 December 2026

The fork and application are now ScanForge (`barnard704344/scanforge`). Browser
titles, desktop viewer/calibration dialogs, exported-image/STL labels, package
metadata and launch shortcuts use the new name. `scanforge.sh` launches the local
source checkout; installing the package also provides the `scanforge` command.
The shortcut installer replaces this checkout's old desktop/menu launchers.

The `tribuutscan` Python package, existing launcher, environment-variable names,
device rule, protocol/cookie identifiers, browser display keys and capture layout
remain compatible with existing installations. Repeat-launch detection recognises
both current and earlier server names. Upstream attribution, licences and archived
history are retained. Existing clones should update their Git remote and rerun
the shortcut installer as described in the user guide; the folder need not move.

Validation: 55 Python checks across viewer CLI, web host, model pane, test block
and calibration passed, including both launchers and current/legacy repeat-launch
compatibility. All 12 JavaScript suites passed. All five HTML workspace titles use
ScanForge. The dependency lock passed `uv lock --check`; installed desktop/menu
entries passed `desktop-file-validate`. Documentation file links and diff checks
passed. `uv sync --locked --all-extras` installed ScanForge and aligned the local
environment to the committed dependencies; a subsequent dry run needed no changes.
The full suite then passed again: 428 checks across all 53 Python modules, with
bounded native CPU pools. Portable shortcut migration was checked from a separate
checkout path containing spaces, including repeat installation and preservation
of unrelated shortcuts. This branding change does not introduce a new
scanner-accuracy claim.

## Source and documentation audit — 7 December 2026

The audit found the active `main` checkout at `7f01b22` matching GitHub, with
65 pending source, test, dependency, licence and documentation paths. Other named
Tribuutscan checkouts were older and clean. The pending implementation includes:

- Automatic global registration and opposite-face rim/profile alignment, preview
  alternatives and reload restoration; owned recursive source cleanup masks keep
  cropped/base/region decisions intact when aligned raw frames are fused again.
- Automatic working-copy preparation on library opening, reusable copies tied to
  source versions, measured support/platform removal, small-fragment filtering,
  before/restore controls and area-by-area uncertain-base review. Preparation is
  retained through rebuilds and editing history without altering source recordings.
- Separate measured-surface generation and printable closing, plus optional
  PyMeshLab defect inspection, bounded hole repair, boundary-preserving reduction,
  source-bound previews, stale-result guards and exact-preview apply/Undo/Redo.
- Saved display restoration, base/crop persistence fixes and source-policy guards
  on combined-session optimisation, frame placement and capture continuation.
- Removal of the former analytic/B-spline surface-fitting modules, UI, API and
  exports. Its earlier implementation remains recorded below and in Git history;
  faceted cutting-shell STEP support remains available.
- Pinned optional PyMeshLab dependencies, its licence notices and a reproducible
  pinned OpenGR build script. Generated builds and environments remain local.

The audit updates the user/developer guides, source map, saved controls, output-file
reference and roadmap to match those changes. Detail 0.25 mm output was already
recorded in the 29 November checkpoint and user guide; it is point/voxel spacing,
not a sensor-accuracy claim.

`tools/install-shortcuts.py` installs this checkout's executable desktop and menu
entries on each Linux host. It starts the full local application, not a remote
scanner redirect. The update guide records `git pull --ff-only`, dependency sync
and shortcut installation on each machine. No scans, credentials, local launcher
paths or generated binaries are included in the source commit.

Validation on the audited source: `.venv/bin/python tests/run_checks.py` passed
428 checks across all 53 Python modules; all 12 `tests/*.mjs` suites passed.
The suite exercised native mesh processing and FreeCAD STEP generation as well
as fusion/tracking paths, subject to the adapter-dependent skips described in the
development guide. Both worker and shell-launcher `--help` checks passed. The
desktop/menu entries passed `desktop-file-validate`; a second temporary checkout
with spaces in its path passed repeated/menu-only shortcut installation. Local
documentation file links and `git diff --check` passed. The declared optional
mesh dependency agrees with the lockfile. The `uv` executable was unavailable in
the audit shell, so a fresh locked environment sync was not performed. No fresh
physical scanner or dimensional-accuracy acceptance is claimed by this audit.

### Open3D hybrid RGB-D motion assistance — 1 December 2026

Still-scene GPU capture now supplements motion prediction with Open3D's hybrid
colour-and-depth odometry on a quarter-resolution image pyramid. Registered raw
brightness and calibrated depth jointly estimate motion from the last trusted
frame before subject selection; existing ORB seeding remains available and the
volume tracker still refines and validates poses. This is motion assistance,
not a replacement for the volume tracker or a weaker recovery rule. Preparation
runs in the reader alongside tracking, and prepared arrays are not sent to the
merge process. The existing Open3D dependency supplies the MIT implementation;
no new package, learned model or additional GPU volume is needed.

Matching NVIDIA GPU replays used the same code and complete recorded inputs,
with only dense assistance toggled using `--no-hybrid`:

| Take | Dense assistance | Lost frames | Merged views | Mean feed time | Replay wall time |
| --- | --- | ---: | ---: | ---: | ---: |
| 1,415-frame duplicate-handle take | Off | 571 | 98 | 36.03 ms | 68.638 s |
| Same take | On | 509 | 106 | 37.86 ms | 75.582 s |
| 2,658-frame longer mug take | Off | 1,296 | 167 | 42.67 ms | 145.965 s |
| Same take | On | 384 | 277 | 45.44 ms | 155.145 s |

These individual replays report about 11% and 70% fewer lost frames respectively,
with roughly 5–7% higher mean feed time. Wall time also increases and includes
frame preparation, warm-up and final merge draining. These are offline replay
comparisons against the currently deployed continuous-ORB build, not against
the original physical takes, and are not a claim of sustained capture FPS.
The longer take retains 205,189 output points versus 133,708 in the control.
Exported-cloud inspection shows one handle in the shorter assisted replay and
greater coverage in the longer replay; some edge/layering errors remain. A low
doubled-surface metric alone is still insufficient evidence of correct geometry.

Dense references advance only after trusted tracking and reset for a new piece
or invalid/repeated/backwards timestamps. Dense motion is skipped during loss,
input gaps, recovery confirmation and object rotation. Unsupported distorted
depth calibration, insufficient depth or a failed solve falls back to the
existing tracker. Pose proposals must pass the normal motion, volume and marker
checks before fusion. Fresh physical acceptance remains necessary for tracking
quality, layered edges and responsiveness.

Reports and optional `xyz_mm` NPZ clouds remain private under ignored
`captures/bench/`, with labels `integrated-hybrid`,
`integrated-no-hybrid-control`, `long-mug-hybrid` and
`long-mug-no-hybrid-control`. The earlier standalone experimental harness was
not used for the matching comparisons above.

The seven-module hybrid/cloud/recovery/live-worker/viewer/host/runtime suite
passed 191 checks. The final hybrid/live-worker rerun passed 29 checks, including
real dense recovery of a textured plane's known translation, transform units,
valid-depth overlap, invalid timestamps, recovery isolation and frame/control
ordering. These checks do not replace the fresh physical scanner trial.

### Live capture isolation investigation — 1 December 2026

The next take, `20261201-132118-live-scan`, visibly duplicated the mug handle.
It was preserved from its paused state with its 1,415 frames and raw source.
Reconstructing merged object samples in three frame ranges establishes that
frames 0–199 put the handle on one side and frames 200–606 put it on the other
side in the same world coordinates. The first reported loss is frame 607;
the one confirmed recovery is at frame 1,064. The duplicate therefore starts
during uninterrupted tracking, before recovery. Post-save optimisation only
corrected the object by at most 0.72 mm / 0.85 degrees and did not repair it.

This exposes a limitation of the existing recovery guard: uninterrupted poses
can still be accepted from severely underconstrained shape fits. In tracked
frames 200–399 the median shape degeneracy is 0.000259, well below the 0.005
recovery constraint threshold. Experiments rejecting extremely weak continuous
fits, adding a colour-verified retry, or holding their fusion did not establish
a safe fix. On the same first 1,200 recorded frames, they reported respectively
771, 779 and 569 lost frames versus 463 for the current code. None was deployed.
The doubled-surface metric was zero even on the baseline that reproduces this
take's failure; it must not be treated as proof that a mug has one handle.
Inspect geometry and its contributing frame ranges as well as counters.

Continuous depth-verified colour-motion seeding was then tested on all 1,415
frames. Its output cloud showed one handle rather than the opposing handles in
the original take. This uses the existing frame-by-frame ORB path for still-mode
GPU tracking instead of waiting for a failed fit. Feature extraction is prepared
in the live reader; the pose solve consumes the matching frame's features. A
second replay with that preparation retained the same 837 tracked statuses,
571 lost frames, 98 merged views and output-point count as the inline trial.
The prepared replay measured 38.66 ms mean feed time and 28.21 ms median; this
excludes waiting for the reader and is not an end-to-end FPS claim. The original
physical take reported 533 lost frames, so this validates the observed geometry
improvement on one recording, not a reduction in losses or physical acceptance.
Whole-scene prepared features are ignored for object-only tracking. No weaker
recovery acceptance or synthetic geometry is introduced. A fresh physical trial
remains necessary, especially for responsiveness and plain/blurred views.
The final recovery/live-worker checks passed 41 tests, including prepared-feature
reuse without a second depth decode, object-only masking and frame/control order.
The cloud, viewer, web-host and runtime checks also passed during this change.

The subsequently saved 2,658-frame mug recording was used to investigate the
actual capture process. The physical take reported 2,234 tracked frames, 424
lost frames, 273 merged views and three confirmed recoveries. Its mean tracking
time was 30.4 ms at 26.9 processed frames/second. Nearby keys and a detached strip
of table also entered the saved object, and the live region expanded to about
240 mm radius. Those are capture-selection and tracking issues, not a reason to
silently edit the saved result.

Two experimental changes anchored object selection to previously accepted
8 mm surface cells. A fixed-pose segmentation experiment reduced observations
outside a 120 mm object radius by about 95%, retaining about 96% of observations
inside the mug's bounding box. That experiment did not test tracking. Full
NVIDIA GPU tracking replays exposed regressions:

| Replay, same 2,658 recorded frames | Lost frames | Mean feed time | Doubled-surface metric |
| --- | ---: | ---: | ---: |
| Current capture code | 674 | 30.74 ms | 0.0001 |
| Surface-anchored tracking selection | 885 | 28.93 ms | 0.0009 |
| Broad tracking source, surface-filtered fusion | 1,245 | 30.22 ms | 0.0002 |

Both experiments were rejected and reverted. A cleaner selection alone is not
an improvement when it removes support needed by the tracker. The baseline
tracked its first 1,980 frames consecutively; the first experiment lost tracking
at frame 1,529. These are individual replays, with asynchronous merging and
different recovery histories; they are not a physical before/after comparison
or proof that the baseline reproduces every loss in the original take.

No new capture algorithm was deployed from this investigation. Future changes
need to preserve tracking support while rejecting clutter from captured object
geometry, and must be checked with full pose-estimation replays rather than
fixed-pose selection scores alone. The saved scan and raw recording are intact.
Local benchmark reports use labels `live-isolation-baseline`,
`live-isolation-surface` and `live-fusion-isolation` under ignored
`captures/bench/`; captured imagery is not committed.

### Off-centre automatic startup — 1 December 2026

A newly preserved 125-frame mug take reproduced immediate loss: only its first
frame tracked, leaving an 847-point sliver of the handle. Processing was keeping
up at about 30 FPS. The initial central search saw the handle but missed the much
larger mug body just outside that circle. It therefore built a fragile first
model despite substantial depth elsewhere in the image.

Automatic selection now checks a bounded area beside the measured central
component for a body with over four times the depth support at a comparable
distance. Explicit picks are unchanged; without a substantial central anchor it
does not jump elsewhere in the view. On the first recorded frame, automatic
selection changes from 288 handle samples to 3,050 body samples, and the cleaned
initial merge increases from 847 to 9,706 points. The off-centre regression first
failed on the earlier selector and passed after the fix.

Two NVIDIA GPU replays used the same 125 recorded frames/timestamps, with only
the startup target changed to the pixel selected by the corrected algorithm:

| Startup target | Tracked frames | Lost frames | Merged views | Saved-quality points |
| --- | ---: | ---: | ---: | ---: |
| Original handle | 1 | 124 | 1 | 0 (only one observation) |
| Corrected body | 87 | 38 | 9 | 26,935 |

The corrected replay tracks frames 0–86 consecutively. Its first loss is frame
87, where the mug has left the usable depth image; later frames show the camera
moving away with motion blur. No pose jumps were detected, and the doubled-surface
metric was zero. These replay results validate this startup failure; a fresh
physical take remains necessary for acceptance. The cloud, viewer, recovery and
live-worker suites passed 144 checks, including explicit-target and distant
background selection guards.

### Live CPU scheduling and loss diagnostics — 1 December 2026

Repeated poor scanning prompted a profile of a preserved 300-frame recording on
the NVIDIA RTX 500 Ada laptop GPU. Unbounded OpenCV used 22 threads per process;
OpenMP and BLAS had no explicit limits. Bounding OpenCV to one thread, OpenMP to
two and BLAS to one reduced mean tracking time from 122.60 to 84.88 ms and median
time from 92.87 to 63.44 ms. Frames over 100 ms fell from 125 to 48. Both runs had
seven lost frames, 52 merged frames, nine confirmed recoveries and the same 0.0018
doubled-surface metric. These are comparisons on this saved input, not a claim of
30 FPS, complete recovery or a successful new physical scan.

A clean replay using the code's automatic defaults subsequently measured 87.70
ms mean, 63.92 ms median and 51 frames over 100 ms, again with seven lost frames
and a 0.0017 doubled-surface metric. A separate 134.42 ms run overlapped the CPU
regression suite and is excluded from the speed comparison. The seven-module
runtime/recovery/capture/viewer/host checks passed 133 tests, and the scanner
JavaScript suite passed. These runs leave the remaining tracking-loss problem
open; the recent cancelled takes were deleted, so a new paused recording is
needed to reproduce their failures.

The host and benchmark now apply these defaults before numerical libraries load
in spawned workers, preserving explicit user overrides. Benchmark output records
the tracker, device and native-thread settings. Pause and Cancel log compact
frame/loss/recovery/timing summaries, so deleting raw cancelled takes no longer
removes all operational evidence. The summaries contain no captured imagery and
cannot replace the raw recording needed to reproduce a failure.

### Cancelled-take storage — 1 December 2026

Confirmed cancellation now permanently deletes the worker-owned current take,
including its raw recordings, after closing the writer and releasing scan
resources. It no longer moves discarded recordings into `.cancelled/`. The web
confirmation explicitly describes deletion and its lack of Undo. Earlier saved
scans and a continued scan's source remain intact; Stop & Save is unchanged.
An explicit deletion acknowledgement is required by the host, so a browser still
showing the older recovery-file warning must refresh before it can cancel a take.

Deletion refuses a replacement symlink or completed saved scan. Shutdown or
filesystem errors report the remaining location rather than claiming deletion
succeeded. Existing `.cancelled/` folders from older versions are not silently
purged by this change.

Regression coverage includes active and paused cancellation, deleting nested raw
recordings, preserving the continued source, ignoring stale take names, starting
the next scan, refusing symlinks/saved scans, and reporting filesystem or resource
shutdown failures without saving or meshing the cancelled take.
The frames, live-worker, viewer and web-host suites passed 111 checks, along with
the scanner JavaScript suite. The resource-shutdown failure case also passed a
focused worker lifecycle run. The final web-host suite passed 35 checks including
the deletion-acknowledgement check for older clients.

### Ambiguous mug recovery and capture visibility — 1 December 2026

A live mug take produced a duplicated handle after tracking loss. Local
relocking and ordinary post-loss tracking previously accepted excellent overlap
on weakly constrained geometry; two similar follow-up views could confirm the
wrong alignment. Recovery now requires constrained shape or three fitted markers,
including confirmation frames and the GPU local ICP fallback. A weak hypothesis
is rolled back before fusion. Uninterrupted tracking is unchanged.

New regressions first failed on the old code for ambiguous initial recovery,
weak confirmation and local ICP relocking. The fixed recovery/cloud/live-worker
checks passed, including 17 recovery regressions with the added input-gap case.
The viewer, web-host and CLI suites passed another 82 checks; the scanner's
JavaScript interaction suite passed. Preview changes were visually checked on a
recorded mug image and synthetic coverage with an explicit missing-data region.
On the NVIDIA GPU, all 1,002 recorded mug frames were replayed: the earlier replay
accepted a local relock at frame 749; the guarded replay accepted no recovery
and preserved the pre-loss model (102 merged frames, 81,900 output points).
Live replay scheduling differs from the original take, so these figures do not
certify complete reproduction of its trajectory or dimensional accuracy. A new
physical scan is still required to validate loss and return with the fix.

Colour previews now lift midtones and lightly sharpen detail. Coverage uses
brighter classification colours and sharp sample footprints, retaining blank
unknown/sensor-only cells. Raw colour, depth and exported textures are unchanged.
Existing preview-delivery improvements are included: independent refreshes,
unchanged-frame responses and optional JPEG encoding.

### Small-object acquisition — 24 November 2026

Automatic selection now compares substantial nearby components at similar depth,
instead of accepting a rim fragment or a larger distant background. New support
plane guesses cannot erase the selected face. Start uses an actual depth pixel
on the fresh preview outline, including automatic outlines; missing outlines
block a new take. Explicit picks remain bounded to nearby depth.

A complete 570-frame failed recording was replayed through the NVIDIA GPU live
path, including packed-depth decoding, background merging, original timestamps
and coverage rendering. It produced 57 merged frames and 61,681 points, with 50
rejected frames including the final view away from the object. This replaces the
observed first-frame-only capture on that take; new physical acceptance remains
necessary. Synthetic foreground/background selection and GPU turntable recovery
checks passed after correcting a background-selection regression.

The wider GPU suite exposed a save/mesh lifecycle timeout in WebGPU profiling
query readback. On 29 November, production fusion was changed to disable optional
per-pass GPU timestamp queries, as live tracking already does. The synthetic GPU
stop/save/optimise/mesh lifecycle check then passed. Profiling-query support is
still driver-dependent and is separate from normal capture/export.

Coverage publication was subsequently decoupled from raw-depth pairing and the
depth-preview callback. Full-volume classification now runs after fusion at up
to four updates per second, preserving the tracking reference. An 879-frame
hardware recording replay produced 179 coverage snapshots with 178 distinct
images; observed-enough cells progressed from zero to a maximum of 55,191.
Seventy-five web-host/controller checks and the live GPU colour-progression and
coverage-reference checks passed. These results validate replay publication;
the updated host still needs a fresh physical trial.

### GPU solve and frame overlap — 30 November 2026

The same take and replay as the 29 November entry below. The GPU solve had been about
33 ms a frame. Profiling it on the scanner's laptop GPU showed four costs:

- **Ray cast:** 7–9 ms of real GPU time at first, growing to about 13 ms as the
  volume filled (24k to 75k bricks touched). Rays stepped through empty space one
  4 mm brick at a time.
- **ICP passes:** about 0.45 ms of GPU time each, nine a frame. The reduction's
  shared memory was laid out thread-major, so every write landed in one bank.
- **Marker depth:** locating markers read the whole 4 MB depth image back from the
  GPU each frame (about 3 ms).
- **Coverage:** a whole-view ray cast every 0.25 s, about 30 ms with the CPU waiting
  throughout.

Changes:

- **Empty-space skipping:** the allocation kernel marks 16 mm cells (4³ bricks)
  as touched, and the ray cast jumps over untouched cells in one step. On real
  volumes it gives identical hits, with depth differences under 0.001 mm. The ray
  cast takes 4–5 ms instead of 7.5–9.5 ms, and the whole-view cast 14–18 ms
  instead of 32–36 ms.
- **ICP reduction:** the reduction is now value-major, so writes no longer collide.
  The summation order is unchanged, so the sums are bit-identical. A kernel now
  takes about 0.2 ms.
- **ICP readback:** partial sums are read through one persistent mappable buffer
  that is copied in the ICP's own submission.
- **Early ray cast:** the tracking ray cast is submitted right after the frame's
  maps (`Tracker.prefetch`), so marker location runs on the CPU while the GPU
  casts. `solve` reuses that cast only when its arguments match and nothing has
  been fused since.
- **Marker depth:** markers are located from patches decoded straight out of the
  packed frame bytes (`depth.PackedWindows`, equal to the full decode).
- **Coverage:** coverage is collected on the next frame, so that frame's CPU work
  overlaps the GPU's whole-view cast. The live view is one frame late; the first
  coverage of a piece is still waited for.
- **Exact save and restore:** the live cloud is built from the float32 points that
  are saved, as the merge process's cloud is. A reopened scan now remerges to
  exactly the same cloud; before, about 330 points moved by about 1 µm and the
  point count could change by one.

| Replay of the same take | 29 Nov (two runs) | Now (two runs) |
| --- | --- | --- |
| Median ms/frame | 66–69 | 48.6–49.9 |
| Mean ms/frame | 83–85 | 62–64 |
| p90 ms/frame | 153–160 | 115–124 |
| p99 ms/frame | 299–352 | 242–257 |
| Frames over 100 ms | 336–385 | 187–195 |
| GPU solve, ms/frame | 33 | 20 |
| Lost frames | 365–371 | 385–391 |
| Doubled-surface ratio | 0.0212–0.0219 | 0.0178–0.0191 |

Tracked frames early in the take take 24–50 ms. The median frame is now at the
50 ms end of the target and the mean is not. Frames during a loss still run
recovery searches of 100–300 ms.

Lost frames read a little higher than before (seven runs of the new code: 359–401).
These replays run near the take's own frame rate, so the merge process answers
fewer frames ahead than it did when replays were slower. With merging in-process,
which removes that timing, a full replay lost 365 frames against the old code's 427
and doubled less (0.021 against 0.21), one run each. Even in-process, repeat runs of
the same code diverge after about 200 frames, because a few decisions, such as
deferring coverage, depend on wall-clock frame time.

The remaining time in a tracked frame is the ray cast (about 5–13 ms, growing with
the volume), about nine ICP round trips of 0.4–0.7 ms, object isolation (4–5 ms)
and marker location (about 5 ms). Larger steps through unseen voxels were measured
and rejected: at two voxels the ray cast was 22% faster but changed 0.4% of hits,
some by more than 1 mm. Ray casting only near the frame's piece would skip only
12% of the window.

#### Next steps for live tracking

In order of priority, following the tracking review of 29 November:

1. **Validate live.** Record a fresh physical take of the same kind and compare
   with the 21:18 take. Report processed-frame gaps from capture timestamps, lost
   frames and doubling. A replay feeds every frame regardless of speed, so only a
   live take shows the benefit of shorter frames: less motion between processed
   frames.
2. **Keep the background out consistently** (review item 3). The tracking volume,
   the point cloud and recovery should all leave out the same base and background,
   decided once per frame. Doubling and lost frames are now the main quality gap,
   and background leaking into the model is a likely cause of both. Measure with
   `trackbench` (lost frames, doubled-surface ratio) and an in-process replay.
3. **Score surface confidence** (review item 4). Give each surface region a score
   from its observation count, viewing angle and agreement between frames. Show
   the score in the live coverage view and use it to weight fusion, so weak,
   single-view or disagreeing surfaces neither pass as finished nor double.
4. **Cut the remaining frame time.** The mean is about 63 ms against the 50 ms
   target. Candidates:
   - Bound recovery searches to a time budget per frame, or move them off the
     tracking thread.
   - Keep the ray cast from growing with the volume.
   - Fewer ICP round trips, for example by solving levels with no markers on the
     GPU.
5. **Check registration with a target.** The edge method bounds colour-to-depth
   error at about 2 px. A printed target would give a sub-pixel figure before
   marker positions are relied on below 1 mm.

### Tracking stalls and marker seeding — 29 November 2026

Benchmark: the 1,358-frame automatic-aim take of 29 November 21:18 (dark marked
object, long range), replayed with `python -m tribuutscan.trackbench` on the NVIDIA
RTX 500 Ada laptop GPU. Its own capture timestamps show 98 ms mean between
processed frames live (median 67 ms, 208 gaps over 150 ms).

Causes found: a coverage ray cast of about 55 ms at 4 Hz; relock and shape models
rebuilt inside the first lost frame (118 ms to fetch the cloud, 40 ms per Open3D
level set, 45 ms of FPFH); and a marker map of 142 markers for about 25 stickers,
63 of them seen once. Global marker matching took a median 49 ms, up to 0.77 s,
and succeeded on 11% of calls.

Changes: coverage is skipped on clearly expensive frames and reuses its own ray
cast while the pose and volume are unchanged. Live recovery models are built in
the merge process ahead of a loss. Live marker detection runs in the frame reader.
Global marker seeding uses only reliable markers (two sightings or more, 1.5 mm
scatter, 24 most seen), with a vectorised search that matched the exhaustive one
on random tests. A seed must agree with the stored pattern (1.5 mm RMS) and
spread across the view (15 mm triangle height) before the GPU model check.

| Replay of the same take | Before | After (two runs) |
| --- | --- | --- |
| Mean ms/frame | 107 | 83–85 |
| p99 ms/frame | 810 | 299–352 |
| Slowest frame | 1,959 ms | 573–694 ms |
| Frames over 100 ms | 401 | 336–385 |
| Lost frames | 358 | 365–371 |
| Doubled-surface ratio | 0.0202 | 0.0212–0.0219 |

Global marker verification fell from 101 to 5 ms a call and marker-pattern recovery
from 120 to 9 ms. Reliable markers' sightings agree to a median 0.7 mm. Lost frames
and doubling are unchanged within the spread between repeat runs; merge-process
timing makes replays vary (lost frames ranged 365–398 across four runs of the new
code). A replay cannot show the live benefit of shorter frames.

The 33–50 ms target is not met. The GPU solve itself now dominates (about 33 ms a
frame: ray cast plus nine ICP passes, each waiting on a readback), followed by
coverage (about 13 ms a frame at the full 4 Hz) and locating markers in depth (8 ms).
Colour-to-depth registration measured with `python -m tribuutscan.registration`
came out at about 2 px (0.7–0.9 mm at 31 cm). The method's own view-dependent bias
is about 2 px, so this bounds the error but does not certify sub-pixel registration;
a target-based check is still needed. A fresh physical take is needed to confirm
live behaviour.

### Capture detail and marker improvements — 29 November 2026

- Added optional Detail 0.25 mm point merging and saved-mesh voxels. GPU tracking
  remains on its previous grid; detail output costs additional memory/processing.
- Marker candidates are found cheaply, then refined at full sensor resolution.
  Live YUYV and RGB detection share a white-marker check with moderate white-balance
  tolerance. Coherent dot depth can replace an invalid curved outer-ring plane;
  depth-discontinuous dots remain rejected. Pose acceptance gates are unchanged.
- Coverage groups rays by output cell and stops at its first non-base hit. It
  preserves full-resolution coverage classifications, including thin features and
  base boundaries, while leaving tracking raycasts unchanged.
- Distance guidance checks depth spread near range limits, and recovery guidance
  distinguishes visible marker dots from markers with usable 3D depth.

On a 180-frame recorded long-range take, baseline mean processing after warm-up
was 74.09 ms/frame; the final implementation measured 54.85 ms/frame (about 26%
less time). Tracking rejections fell from 7 to 4. This is a bounded offline replay
on the NVIDIA RTX 500 Ada laptop GPU, not a promised live frame rate. Synthetic
GPU tests verify identical coverage classifications and restoration of full
tracking maps; identical raw frames also produce more retained Detail points.

Failed close-range recordings contain genuine depth loss: one sampled frame
dropped from approximately 425,000 valid pixels to 2,600. Finer output cannot
reconstruct measurements the sensor did not return. Fresh physical acceptance
on the dark marked object remains necessary.

## Implemented in this fork

- Browser workspace and LAN pairing, including locally generated phone QR codes;
  capture and processing remain on the host.
- Coverage, Colour and IR on the left; Depth and distance guidance in the centre;
  tools grouped into Scan, Camera, Files and Host tabs on the right, with persistent
  scan actions. Desktop layout targets 1920×1080 and adapts to smaller screens.
- Subject selection for heads/free objects versus tabletop scans, with persistence.
- Classified coverage from the GPU volume, including paused host-rendered camera
  rotation/zoom and restoration of the live layout on resume.
- Saved-scan inspection, processing/downloads, continuation and safe idle host restart.
- Saved-result workspace with View, Frames, Align, Cleanup, Mesh and Export tabs, automatic
  editing copies, lasso-through deletion, crop/base tools and persistent edit undo/redo.
- Integrated alignment loads the opened scan as reference and a selected second
  scan automatically. Mouse/touch move and rotate tools adjust the moving scan
  directly, with preview undo/redo, optional landmark fitting and full-session save.
- Local surface refinement after rough positioning, with optional overlap-box
  selection, sampled fit statistics and one-step preview undo. A separate CPU
  worker preserves UI responsiveness and shares the idle-processing guards.
- Retained upstream calibration, tracking/recovery, optimisation, GPU fusion/meshing,
  CPU fallback and output pipeline. See [technical reference](technical-reference.md).

These are present in source. Their presence does not imply every lifecycle path,
scene or GPU has passed a fresh physical acceptance trial at this checkpoint.

### Scan Library verification — 23 November 2026

The full-page Scan Library adds cached thumbnails, display names, search and
filters, related-version groups, storage details and reversible Bin. Folder IDs
and recording paths remain unchanged. Bin retains files and does not free space;
portable project packaging remains future work. Empty Bin permanently removes unused
scan folders after confirmation, while preserving dependencies of retained scans.

Sixty-seven Python checks across the library, web host, alignment, edit-session,
viewer and mesh-export modules passed. JavaScript checks covered library actions,
stale edits, capture controls and saved lasso behaviour. Browser checks covered
Files → Library → saved workspace → Align → Library, safe display names,
bin/restore with a usable dependent copy, thumbnails and desktop/laptop/phone
layouts. Documentation screenshots use synthetic geometry. A read-only catalogue
of the current 28-entry host library completed in about 0.09 seconds; this is a
local observation, not a large-library performance guarantee.

Empty Bin subsequently passed eight library/backend checks, the library JavaScript
checks and a browser trial using synthetic sessions. These covered dependency and
undo-history protection, complete-family deletion, stale confirmation rejection,
busy-host and pairing guards, and retention of shared raw recordings. The web-host
module's 32 checks also passed. User-facing language uses **Bin**.

### Saved-result workspace verification — 23 November 2026

Synthetic session checks covered editable copying, projection/axis conversion,
cleanup persistence, undo/redo, redo-branch replacement, failed-operation safety,
original-file preservation and source-recording links. Mesh checks verified that
deleted regions are excluded and that solid reconstruction crossing a deleted
region is not reported as a closed result. Capture continuation skips editing copies.

Browser checks covered all five tabs, embedded alignment, lasso selection/deletion,
automatic copy creation, undo/redo, mesh loading, display-mode persistence, disabled
unavailable exports, and desktop/laptop/phone widths. Reviewed screenshots use
synthetic geometry. Real scanner trials and broad GPU/large-session validation
remain outstanding; no dimensional-accuracy or throughput claim follows from this UI work.

### Web UI verification — 23 November 2026

The tabbed layout, QR pairing and UI cleanup passed 34 web-host/launcher checks
and the JavaScript UI checks, including tab keyboard navigation, persistent scan
actions, coverage pane swapping and QR rendering/cleanup. Browser layout checks
covered 1920×1080, 1366×768 and 390-pixel phone width, including paused desktop
layout. A rendered pairing QR was independently decoded to its intended link.

The [web UI tour](web-ui.md) includes reviewed screenshots from an isolated demo
session. This validates presentation and navigation, not a new hardware scan,
dimensional accuracy or sustained processing throughput.

## Alignment verification and remaining trial

Alignment accepts uncropped, single-piece free-object sessions with matching
calibration and range. Align before lasso cleanup, which is already implemented
in the saved workspace. Brush tools and automatic surface refinement remain future
work. See [alignment](alignment.md) for the full input restrictions.

Recorded checks across the alignment changes covered rigid transforms, landmark
fitting, frame/source-link preservation, unchanged originals and failed saves.
Browser checks exercised automatic source loading, point picking, numeric nudges,
direct mouse movement/rotation, one undo step per completed drag, Escape and touch
cancellation, saving and reopening the result. Tab switching preserved the pair.
Desktop, laptop and phone layouts were checked using synthetic sessions. The
initial real-data trial below extends that evidence; broader real-scene alignment
quality and large-session coverage still need further validation.

Surface-refinement checks cover known rigid offsets, noise/partial overlap,
outliers, world-space selection, ambiguous planar patches, invalid input,
unchanged sources, stale versions and asynchronous authenticated job results.
Browser checks exercised rejected empty selection, mouse/touch overlap selection,
touch cancellation, a successful proposal, single-step undo/redo and saving the
recovered transform to a new full session. The 54 targeted Python checks and
capture JavaScript checks passed; desktop/laptop/phone layouts were checked.
The synthetic trial reduced sampled nearest-match RMS from about 1.99 mm to
0.03 mm and recovered its known 2° offset. This does not establish scanner accuracy
or real-scene registration quality.

### Initial real-data refinement trial — 23 November 2026

A newly captured head scan (918,612 points after optimisation) was used for
controlled-offset tests. Separate random point subsets were given known 2° and
5° rigid offsets. Refinement recovered the geometry to within about 0.04 mm at
the 95th percentile. Both subsets come from the same fused surface, so this
checks transform recovery on real geometry, not scanner dimensional accuracy or
independent-capture agreement.

The browser/host workflow also refined two independent saved head captures
(approximately 0.92 million and 2.29 million points) after rough positioning.
Sampled nearest-match RMS fell from 12.22 mm to 5.37 mm, and moving-point overlap
within a 20 mm cutoff increased from 59% to 81%. Preview Undo/Redo passed; original
sessions were unchanged and no combined output was published. A separate
face-region check at a 10 mm cutoff refined 2.12 mm RMS to 2.06 mm. These checks
illustrate why the shared region matters: hair, neck/shoulders, pose and capture
coverage can differ between sessions. Residuals still require inspection.

Tests used the existing CPU worker's 30,000-point sampling cap per scan. A poor
initial placement was refused by the large-correction guard. Real-data UI checks
were completed in an isolated host to avoid interfering with concurrent editing.
Private scan images and recordings are not included in documentation or Git.

### Lasso responsiveness fix — 23 November 2026

Each deletion previously restored/remerged the entire session before saving. In
a private browser trial on a 916,018-point session with 380 saved views, the old
model remained visible after two minutes. Deletion now filters the saved PLY
records directly, retaining point attributes, poses and source archives. The
saved policy continues to filter later regenerated meshes.

The same 253,038-point selection was removed in roughly 3–7 seconds in local
repeat checks, including automatic copy creation and updated geometry display.
Undo restored 916,018 points and Redo restored the 662,980-point cleaned result.
Original captures were unchanged. These timings describe those local trials,
not a general latency guarantee. Pending deletion now hides selected points
immediately, restores them if saving fails, and retains the operation's status
until the saved geometry reloads. Pointer cancellation is handled explicitly.

The 55 targeted Python checks and the capture/lasso JavaScript checks passed,
including preserved PLY attributes and archives, empty-selection rejection,
preview rollback and waiting for the rendered saved result.

### Crop responsiveness fix — 23 November 2026

Crop/clear on current editing copies now re-filter the saved fused cloud instead
of rebuilding every source view. Expanding or clearing a box can recover hidden
points while retaining lasso/base policy. Old exports are retired; generating a
replacement mesh is a separate action. Older sessions without fused state retain
a one-time frame-restore fallback, also without automatic meshing.

A private copy of the reported real scan reproduced the exact 807,546-point crop
in about 13 seconds. Clear crop restored 914,614 points in about 14 seconds while
retaining both lasso regions. Browser Undo/Redo restored both counts. Timings
include saving/history and viewport reload on that host; original scans were
unchanged. The UI waits for updated geometry and Clear crop removes active preview
clipping as well. The 61 targeted Python checks and capture/saved-workspace
JavaScript checks passed, including rotated axes, crop expansion/clear, archive
preservation, mesh retirement, invalid bounds and legacy fallback.

This checkpoint updates the tools, workflow documentation and screenshots; it does
not add a fresh hardware or performance acceptance result. Proposed inspection
and cleanup additions are tracked separately in the [roadmap](roadmap.md).

## Export UI simplification — 24 November 2026

Removed the ScanRuler promotion/link section from Export and its download status
message. The shared STL action remains: use the existing printable STL or convert
the current surface to millimetres. Current guides and the Export screenshot now
reflect this layout; earlier handoff checkpoints below describe historical work.

## Frame loading correction — 24 November 2026

A real saved scan exposed six-decimal pose rounding that exceeded the strict
manual-transform validator. The saved-pose reader now accepts only the small
rotation error implied by that file precision, preserving the recorded values;
manual transforms keep strict rigid validation. Frame data errors are visible
above the timeline, and an unloaded backend displays restart guidance instead
of an empty embedded workspace. The current scan's 1,848 statuses, 1,692 accepted
poses and 231 keyframes were read without modifying scan files. Seven frame-editor
checks cover the rounded-rotation regression alongside prior selection/history
behaviour; browser verification uses the private scan without publishing its image.

## Accepted-frame editor — 23 November 2026

The saved workspace now has Frames: accepted-pose/status inspection, sampled
keyframe visibility, inclusive range exclusion/restoration, rebuilds from retained
contributions and manual rigid section correction through the existing alignment
controls. Editing copies, a preserved baseline archive and persistent Undo/Redo
protect originals. Future meshing consumes only retained corrected poses. Nested
recording links are rebased when copying sessions. See [frame editor](frame-editor.md).

Seventy-three checks passed across frame editing, editing history, alignment,
refinement, web host, islands, handoff and library. The browser flow exercised
exclusion, automatic copying, Undo, section-alignment handoff, mouse move/rotate
drags with preview undo, a numerical 10 mm
correction check and desktop/laptop/phone widths, including the embedded editor.
Screenshots use synthetic sessions. Raw image playback, re-tracking unposed
frames and live GPU rewind remain outside this implementation; real interrupted
scans and large-session performance need validation.

## Floating mesh islands — 23 November 2026

Cleanup now previews small edge-connected surface components in pink and removes
only the previewed size class, always retaining the largest component. Applying
uses an editable copy and persistent Undo/Redo. Source points/recordings are left
unchanged; stale printable/solid exports are retired. Rebuilding a mesh replaces
this mesh-only cleanup. See [mesh cleanup](mesh-cleanup.md).

Fifty-seven checks passed across islands, edit-session, webapp, mesh exports,
handoff and alignment refinement. A follow-up 41-check run covered the one-time
preview-result route and compact regular status payloads. JavaScript checks
covered preview rendering/cancellation/apply and stale selection, with lasso and
handoff regressions. The browser flow checked preview/cancel, automatic copying,
removal, a fresh component count, Undo/Redo and desktop/laptop/phone widths using
synthetic geometry. Very large-mesh performance and thresholds on real objects
remain to be validated.

## Desktop CAD handoff — 23 November 2026

A desktop-only ScanRuler section under Export uses the existing STL download
and a separate-tab link. When no saved STL exists, the same button exports the
current surface in millimetres. No additional CAD tab is needed. This is a manual file
handoff, with no agent installation, direct scan URL sharing or automatic CAD
project import. Source geometry is unchanged; rough/open surface exports are supported. ScanRuler remains a separate application.

The handoff, webapp and mesh-export modules passed 37 checks. JavaScript checks
covered handoff controls and saved lasso regressions. A browser trial downloaded
and parsed a synthetic surface STL and checked the panel, missing-mesh guard,
1920/1366-pixel desktop layouts and phone exclusion. A follow-up browser check
verified the shared STL button and the five-tab layout after consolidating Export. The screenshot uses synthetic
geometry. CAD reconstruction quality and third-party application behaviour are
not certified by these handoff checks. See [CAD handoff](cad-handoff.md).

## Tracking recovery update — 23 November 2026

Recovery now confirms local, wide and saved-continuation candidates before fusion,
rolls back interrupted candidates, excludes provisional saved poses, paces wider
searches and retains a more varied bounded feature-reference bank. Live telemetry
and the recovered indicator distinguish provisional matches from confirmation.
See [tracking recovery](tracking-recovery.md) for the state transitions, diagnostics
and physical scanner trial. These changes do not establish a measured recovery
success-rate improvement or sustained FPS target on hardware.

The recovery, cloud, livescan, track, gputrack and webapp modules passed 123
automated checks. New checks cover search pacing/fairness, reference diversity,
provisional GPU/CPU pose handling, rollback on loss/timestamp interruption/stop,
saved-pose exclusion and recovery status. A real CPU solve on generated depth
reacquired a repeated view after injected depth loss and resumed merging after
confirmation. This controlled repeated-view trial is not a physical motion,
symmetry or dimensional-accuracy acceptance result; adapter-dependent tests can
return without exercising unavailable adapters.

## Meter and hardware recovery validation still open

Commit `906c7c8` added a rolling performance meter and a short recovered-tracking
indicator. The meter exposes processing FPS, average time and stage timing data;
the UI currently shows FPS and milliseconds. Stage timings are wall-clock samples,
not pure GPU timestamps. The recovery indicator reports a transition in existing
tracking; that earlier indicator alone did not introduce a new recovery algorithm.
The confirmation and search/reference changes described above are subsequent work.

Validate counters across start, pause, resume, loss/recovery and stop. Check the
indicator against actual accepted geometry rather than trusting its label alone.
These additions remain experimental until those checks are recorded.

## Performance target still open

The goal is sustained 20–30 processed fps with reliable tracking and growing
geometry. Camera delivery or preview at 28–30 fps does not establish this. A local
observation of roughly 22 processed fps was not a controlled acceptance benchmark.

A standalone NVIDIA benchmark attempt stalled in GPU timestamp readback. The
software-adapter run did not establish NVIDIA throughput. There is no completed
cross-vendor comparison or demonstrated sustained 30 processed fps result from
those attempts. Do not copy old upstream measurements into fork performance claims.

## Work required before claiming completion

1. Validate meter/recovery transitions with a real scan and retained diagnostics.
2. Obtain a repeatable hardware benchmark without the timestamp-readback stall,
   then compare changes using the same input and settings.
3. Demonstrate sustained live throughput alongside tracking acceptance and geometry
   growth on a representative head/object scan, including recovery and pause/resume.
4. Check saved output quality and dimensions against measured references.
5. Test additional GPU vendors/drivers before making broad compatibility claims.

Coverage cannot measure unseen surfaces. The host capture implementation remains
Linux-specific, and vendor-neutral GPU code does not make the whole application
a tested Windows/macOS port.

For operational problems use [troubleshooting](troubleshooting.md). Older audit and
upstream development notes are [archived](archive/README.md) as historical evidence.


## Local cleanup tools — 24 November 2026

The Cleanup tab now shares world-space selection rules between a spherical 3D
brush with Shift erasing, lasso, axis-aligned plane/box/cylinder cuts and named
regions. Deletion rules persist into cloud rebuilds and mesh extraction. Named
regions have their own persisted definitions and editing history. Local mesh
smoothing anchors boundaries, sharp edges and selection rims, caps displacement,
retains colours/topology, and retires stale STL/solid exports. Original capture
data remains unchanged; all saved changes use editing copies and Undo/Redo.

Validation: 107 checks passed across `test_region_edit`, `test_edit_session`,
`test_islands`, `test_handoff`, `test_alignment`, `test_frame_editor`, `test_webapp`,
`test_viewer` and `test_model_pane`. Separate optimisation/fusion checks also
passed. JavaScript handler checks cover mask parity, depth-local brush selection
and erasing, primitive inversion, named-region reload, smoothing dispatch, stale
selection guards and existing lasso/island/export/frame behaviour. A real headless
browser exercised painting, automatic copying, saved-region reuse, smoothing,
cutting, Undo/Redo and 1366×768/390×844 layouts using synthetic geometry.

These results validate the workflow, not real-scanner dimensional accuracy or
large-mesh throughput. Live background masking before fusion, exact solid
Booleans, hole filling and NURBS/STEP fitting are not implemented by this change.
See [local cleanup](local-cleanup.md).


## Closed cutting shells and faceted CAD STEP — 24 November 2026

**Mesh → Thicken surface** adds normal/reverse/symmetric thickness with a 5 mm
default, optional reference reduction, sampled deviation, host-generated preview
and editing-copy save/Undo/Redo. Open boundaries get walls; manifoldness,
self-intersections and float32 export precision are checked. The source cloud and
surface remain unchanged. Derived shells retire when source geometry changes.

Closed STL export is independent of the existing surface/printable STL. Optional
host FreeCAD libraries produce a faceted CAD STEP solid, checked for validity,
closure and volume before and after export/reimport. The installed FreeCAD 1.0.0
backend passed an actual Boolean subtraction test against a known test block.
This is a triangulated CAD tool, not fitted NURBS reconstruction.

115 targeted Python checks passed across thickness, local cleanup, editing history,
islands, surface STL, alignment, frames, web host, viewer, model pane and mesh
exports. Browser checks exercised a curved shell, cancellation, direction changes,
automatic copy, saved rendering, STEP/STL downloads, Undo/Redo and laptop/phone
layouts. A deliberately noisy surface triggered offset-fold rejection. No generated
surface was available on the currently selected real scan, so real-scan shell
quality remains unvalidated. See [cutting shells](cutting-shell.md) for topology,
detail, fitting-error and CAD-kernel limits.



## Single-patch smooth CAD fitting — historical, retired 6 December 2026

This section records the former implementation; its modules, browser controls,
API and exports have since been removed. Existing fitted files are not served by
the current UI; legacy artifact names remain in export retirement for cleanup.

Brush/lasso and named regions previously supported analytic plane or cubic B-spline
fitting of saved point-cloud data. A bounded regularised robust solve, held-out
height residuals and blue/green/red sample colours support inspection before
saving. The convex selection envelope trims the CAD face. Optional normal offset
thickening builds a smooth cutting solid; exported STEP faces remain analytic or
B-spline. Saved settings can be reloaded, and editing-copy Undo/Redo restores fits.

The local FreeCAD backend produced/reimported actual `Plane`/`BSplineSurface`
STEP faces and valid smooth offset solids. A Boolean cut against a test block
passed. 120 targeted Python checks passed across surface fitting, thickness,
cleanup, editing history, islands, exports, alignment, frame editing, web host,
viewer and model pane. Synthetic browser tests passed brush-to-fit transfer,
error/surface/overlay display, 5 mm thickening, automatic copy, saved-setting
reload, STEP/STL downloads, Undo/Redo and laptop/phone layouts.

This is independently implemented single-patch reconstruction. Height residuals
are not shortest CAD distance or scanner accuracy, and a convex boundary can
bridge unscanned gaps. Multi-patch networks, automatic layout and whole-part
reconstruction remain open. Real-scanner fit quality is unvalidated. See
the implementation at the preceding Git revision.


## CAD-style saved control panel — 24 November 2026

The saved workspace now has labelled SVG tool palettes, one active property
inspector and a fixed task-action dock. The stacked disclosures have been removed.
Brush/lasso, cut, crop/base, smoothing, islands, named regions and restore are
individual Cleanup tools; mesh generation, thickness and reprocessing
are individual Mesh tools. Available exports are grouped by output type, with
separate-copy creation moved into Export. The original command elements/handlers
remain in use; no geometry or capture algorithm was changed for this redesign.

Synthetic browser checks passed all 14 inspectors, pressed/active state, persistent
footer actions, selection retention and orbit after painting, cut/delete/Undo,
Frames/Align embedding, export filtering and 1920×1080 / 1366×768 / 390×844 layouts.
The thickened-shell save/export/Undo/Redo flows also passed in
the redesigned panel. Seven existing JavaScript handler suites passed. The 35
web-host/model-pane checks passed; CAD geometry validation remains as recorded
above. Screenshots contain synthetic geometry only. See the
[control panel guide](saved-controls.md).


## Saved-control layout validation

The CAD-style panel passed 35 web-host/model-pane checks and seven existing
JavaScript tool-handler suites. Headless browser checks exercised every one of
its 14 inspectors, shared action-button relocation, brush-to-smoothing selection
retention and orbit, cut and crop apply/Undo and cutting-shell
preview/save/export/Undo, available-file filtering, and Frames/Align overlays.
1920×1080, 1366×768 and 390×844 layouts were inspected. Documentation screenshots
use synthetic geometry. The new assets are served by the running paired host.

## Automatic saved-scan alignment · 6 December 2026

Align now defaults to Auto, with Manual available for dragging, landmarks, nudges
and local refinement. Open3D FPFH/RANSAC and the locally built OpenGR Super4PCS
provide global candidates, followed by robust ICP. Results are undoable previews;
Save aligned copy remains explicit. Cleaned tabletop sessions are accepted, with
owned per-source cleanup policies applied to accepted points and raw depth on
subsequent fusion. Combined sessions retain those policies through nested alignment.

Validation: 20 alignment/registration/policy checks, 72 wider optimise/frame/API/
cleanup checks and five targeted fusion checks passed. Simulated-host UI checks
exercise Auto/Manual switching, preview Undo/Redo, failed jobs and stale results.
OpenGR's actual native executable is included in adapter testing. A read-only
known-transform trial on two subsets of the latest cleaned part scan detected
similarly scoring orientations and correctly requested manual landmarks; no scan
files were changed. This does not establish physical alignment accuracy, and
repeated/symmetric shapes still require inspection and sometimes manual input.
See [alignment](alignment.md) for workflow, build instructions and limitations.

### Opposite-face alignment correction

Thin-part Auto alignment now tests the outer rim, inner opening and opposing relief
before general surface matching. It flips the moving face and estimates the seam
from measured rim samples, preserving the separation between the broad faces.
Repeated outline directions are offered through Other orientation instead of
rejecting the entire opposite-face preview. Page reload restores the last Auto
preview only while its source versions match.

Three new geometry checks cover a known-pose curved shell, same-face/flat/scale
rejection and missing-rim rejection. Alignment/profile regression checks and
simulated-host preview/alternative/restore/Undo checks pass. The latest actual
cleaned pair now produces an opposite-face proposal with roughly 0.90 mm outline
RMS and 0.42 mm rim RMS, without changing either saved working copy or original.
The seam is a geometry-based estimate; inspect it before saving.

## MeshLab finishing tools

Surface generation and printable closing now have separate saved-workspace actions.
The latter uses the existing surface instead of replaying depth frames. Inspect /
repair adds a topology overlay, physically bounded hole-repair proposals and
boundary-preserving reduction with sampled deviation rejection. Preview commits
are source-bound, transactional and undoable; original points remain intact.
The optional PyMeshLab backend and its licence notices are included.

Validation includes actual native MeshLab processing, protected large/small openings,
measured-vertex preservation, prior-repair tagging, stale/invalid proposals, API
pairing/busy guards, exact-preview commit/Undo/Redo, separate solid generation and
simulated-host 3D viewer previews with stale-response/disposal checks. On a temporary
copy of the earlier 1.32-million-triangle part surface, bounded repair filled 107
small loops with 335 triangles while preserving the measured vertices and larger
boundaries. No actual scan was repaired or simplified during implementation.
