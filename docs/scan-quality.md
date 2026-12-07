# Scan quality: current priority

As of 8 December 2026, retaining measured detail and establishing capture quality
take priority over additional workspace features. A dense, smooth or watertight
mesh is not evidence that small features were measured correctly.

## What OpenScan demonstrates

[OpenScan's gallery](https://openscan.eu/pages/scan-gallery) includes photogrammetry
captures from an OpenScan Mini, DSLR cameras and phones. Several examples use
focus stacking, and the gallery supplies mesh views as well as textured views.
Its fine geometry should not be dismissed as texture alone.

This differs from the Ferret Pro's infrared depth stream. ScanForge currently
fuses the Ferret's measured depth; it does not reconstruct a dense surface from
high-resolution photographs. OpenScan's [quality guide](https://openscan-org.github.io/OpenScan-Doc/photogrammetry/quality/)
compares 8 MP and 16 MP cameras and explains reference scaling. Its
[surface-preparation guide](https://openscan-org.github.io/OpenScan-Doc/photogrammetry/basics/)
emphasises sharp, feature-rich, matte images and demonstrates why plastic and
metal can need preparation. Those capture lessons are useful here; placing a
polarising filter on a Ferret has not been validated by this investigation.

[OpenScan Cloud](https://openscan.eu/pages/openscancloud) reconstructs photographs.
Its site states that the reconstruction backend is not open source. Its public
API is not a replacement Ferret driver or a way to recover missing detail from an
already exported STL. No private scan data was uploaded during this investigation.

## Separate the limits

| Stage | What limits detail | How to distinguish it |
| --- | --- | --- |
| Sensor/capture | Pixel footprint, depth noise, surface return, distance, occlusion and motion | Compare individual raw views and a measured reference under controlled conditions |
| Pose estimation | Alignment errors can spread a sharp edge across multiple positions | Inspect repeated edge profiles and frame residuals; compare stationary capture |
| Fusion | Voxel spacing, accepted-view selection and volume capacity | Rebuild the same recording with controlled settings and inspect untextured geometry |
| Mesh editing | Reduction, smoothing, closing and manual rebuilding can change features | Compare the measured surface before finishing; retain originals |

Creality specifies 0.16 mm minimum point spacing and up to 0.1 mm accuracy for the
Ferret Pro. These are different quantities and do not guarantee every 0.16 mm
feature will resolve. Its [usage guidance](https://store.creality.com/blogs/all/how-to-use-ferret-pro)
recommends stable capture at the indicated distance and warns about thin parts,
narrow gaps and difficult surfaces. A finer output grid cannot by itself improve
the sensor's optical sampling or the accuracy of the poses.

## Confirmed inherited GPU capacity loss

The [upstream GPU implementation](https://github.com/gegirti/tribuutscan/blob/main/tribuutscan/gpu.py)
sets a portable 65,536-brick pool. Each brick contains 8³ voxels. At 0.25 mm spacing
that covers a 2 mm cube; reducing spacing consumes more bricks for the same
surface. Background/support geometry can consume capacity before final crop and
cleanup are applied. This is a software resource limit, not an optical limit.

An audited Detail recording exhausted this pool and reported 32,154 refused block
allocations. A separate CPU rebuild at the same spacing grew to 97,743 blocks.
On the cleaned surface it recovered about 1.2% more triangles; most soft detail
remained. Capacity loss therefore matters, but did not explain most of the
softness in that case. CPU/GPU interpolation differences also affect the meshes;
triangle counts are not a dimensional-accuracy result.

Offline fusion now checks the volume report before extracting a mesh. If the GPU
pool exhausted, it discards that volume and replays the recording into the
dynamically growing CPU volume at the **same** voxel spacing. The log explains
the slower retry; `mesh.json` records the original volume counters under
`fusion_fallback`. A failed retry does not return the partial GPU geometry.
The live tracker retains its bounded volume. Existing incomplete meshes must be
regenerated; changing the code does not alter saved scan artifacts.

## Narrow-feature preservation in surface generation

Offline fusion now uses a separate surface filter on both CPU and WebGPU. It
retains measured depth values without smoothing, filling missing pixels or
eroding every boundary. Each retained pixel needs at least five samples within
its 3×3 neighbourhood at a consistent depth (within the larger of 1 mm and 0.5%
of its distance). This preserves supported two-pixel strips while removing
single pixels and isolated 2×2 speckles. Intermediate depth returns between
opposing near/far surfaces are rejected. Grazing-angle rejection uses neighbours
on the same surface, so a background edge does not supply a false surface normal.

The normal fusion threshold of four frame observations remains in place. Tests
check that a repeated narrow surface produces a mesh and isolated returns seen
in only one frame do not. This cannot certify that every persistent return is
correct; sensor bias and pose errors still need measured-reference validation.

Extraction retains components meeting the observation threshold and the saved
crop/base/cleanup policies, discarding disconnected fragments smaller in area than
one voxel cell (0.0625 mm² at 0.25 mm spacing). This is an absolute resolution-scale
floor, not a percentage of the largest object. Its counts and cutoff are recorded
in `mesh.json`. The old automatic 1%-of-largest cutoff is not applied. Use the existing previewed **Remove floating
mesh islands** tool to decide which disconnected pieces to remove. Smaller
visible islands can be real details or noise; neither their size nor their repeated
observations alone establish which.

Live tracking and point-cloud merging retain their original cleanup. Rebuild a
surface from its saved raw recordings to benefit; an already filtered PLY cannot
recover discarded samples. `mesh.json` identifies `surface-support-v1` depth cleanup
and `voxel-area-v1`. Printable closing remains a separate
reconstruction of missing geometry.

## Investigation and remaining quality work

### Confidence and pose experiments — 8 December 2026

The same 186 saved merged frames were replayed with fixed 0.25 mm spacing,
0.75 mm truncation and four supporting observations. Confidence experiments
kept poses fixed; pose refinement kept fusion rules fixed. These CPU diagnostics
have not established a reliable overall quality fix or changed app defaults.

| Experiment | Median rim width, 12 sectors (mm) | Median crest height (mm) | Noncentral openings |
| --- | ---: | ---: | ---: |
| Baseline | 2.58 | 1.53 | 2 |
| 45° angle rejection, uncertain edge normals retained | 2.54 | 1.54 | 2 |
| 60° angle rejection, uncertain normals removed | 2.69 | 1.57 | 16 |
| Bounded pose refinement | 2.56 | 1.55 | 5 |
| Confidence-weighted fusion | 2.60 | 1.57 | 2 |
| Reference-guided 0.25 mm residual rejection | 2.54 | 1.56 | 3 |

Opening counts come from the same top-view pixel mask, excluding the central
opening and tiny contours. They include legitimate openings and are a relative
coverage diagnostic, not an automatic defect classification. Width/height are
output-profile measurements, not true dimensions or scanner accuracy.

Angle estimation used supported 5×5 depth-plane fits without changing measured
depth values. Conservative rejection retained unknown edge normals. Removing
unknown normals added missing surface, so that aggressive variant is unsuitable
for retaining detail. A separate experimental sparse TSDF used cosine-squared
confidence with a lower weight for unknown normals, keeping observation count
separate from confidence sum. Its uniform-weight control reproduced native rim
width within 0.0002 mm; weighting did not sharpen this result. Synthetic checks
confirmed that one highly weighted frame cannot satisfy four observations.
The prototype is not a production implementation or a GPU validation result.

Pose proposals fitted one half of the part against the 24-frame surface and were
checked on the other half. The 24 reference poses stayed fixed. Of the other
162 frames, 47 passed overlap, observability, one-degree/one-millimetre bounds
and held-out improvement checks. Accepted corrections had median centre shift
0.408 mm and rotation 0.370°. The final rim improvement was small and coverage
changed; successful local registration did not establish an overall scan fix.

Reference-guided rejection recovered sharper profiles locally: in the four
previously matched sectors, width/height changed from 2.42/1.46 to 2.16/1.67 mm.
Across all twelve sectors the width gain was small. This diagnostic retains the
24 reference inputs and rejects some inconsistent observations from other views,
so it favours a selected reconstruction and cannot independently establish a
truer edge. Model-relative residuals were larger at the rim than on the face;
pose error, occlusion and view-dependent depth bias remain confounded. Private
plots, per-frame decisions, geometry and reproducibility sources remain local.

#### Next capture: a known stationary interval

Enable **Keep raw frames**, use the same part/preset/range, and make a short
normal scan so there is a valid saved session. Near the end, rest or mount the
scanner at a clear nearly front-facing view. Keep both scanner and part
physically still for 15 seconds, then Stop and Save with tracking established
and markers visible. A hand-held pause is not a known-zero-motion reference.
Keep the measured result before smoothing or closing.

Replay all accepted frames in that interval, not only merged keyframes. Compare
individual depth profiles, reconstruction at recorded poses and reconstruction
at one fixed pose during the known stationary interval. This separates tracking
drift during stillness from temporal depth variation. It does not by itself
certify dimensions or resolve bias between different viewing angles.

### Controlled frame-count and fusion-band experiment

A saved capture was replayed at 0.25 mm spacing with unchanged poses, labels and
cleanup. Nested temporal neighbourhoods around the most front-facing saved view
contained 1, 8, 24, 64 and 186 merged frames. The single-frame mesh needs minimum
weight 1; multi-frame comparisons also used the production minimum 4. The full
baseline reproduced the previous mesh's 407,235 vertices and 789,204 triangles,
with maximum nearest-vertex deviation below 0.0001 mm after export conversion.

Four rim sectors had sufficient measurements in every primary stage. Their
median apparent widths were 1.80, 2.19, 2.11, 2.14 and 2.42 mm respectively; the
raw cleaned starting frame measured 1.86 mm. Thus broadening is not monotonic,
but the full result is broader than the short reconstructions. Over the eight
sectors shared by the raw starting view and full result, widths were 2.02 and
2.50 mm. Single views have incomplete coverage; these are profile measurements,
not true dimensions or evidence that one frame is a complete scan.

Lowering the observation threshold produced floating surfaces in longer
reconstructions and invalidated some apparent width measurements. A separate
control changed only the TSDF truncation distance on all 186 frames: 0.75, 0.50
and 0.375 mm gave median widths 2.58, 2.65 and 2.66 mm over twelve sectors, while
crest height and projected coverage decreased. Neither a lower observation
threshold nor a narrower fusion band is supported as a quality fix here.

The subsequent experiments above separated view confidence/inconsistent-depth
rejection with fixed poses from bounded rigid pose refinement with fixed fusion rules.
Compare matching sectors, height, dimensions, holes and floating components;
retain thin observed features. Any confidence weighting must keep the count of
distinct supporting frames separate from accumulated weight. The current evidence
does not isolate pose error, view-dependent depth bias and fusion behaviour.
Private plots, exact frame indices and reproducibility scripts remain local.

### Manufacturer reference

A subsequent Creality Android project provides a same-part, user-confirmed High
Quality comparison. The raised front surface shows more distinct tabs and a
sharper rim despite a coarser exported mesh. Rigidly aligned front-surface copies
were compared at the same scale and lighting, excluding the support and scene.
No private scan images or geometry are published here.

In 12 rim sectors away from the tabs, median output crest width at half height
was about 2.55 mm in ScanForge and 2.11 mm in Creality. Crest heights and local
flat-patch output variation were similar. This is evidence of edge broadening in
this pair of outputs, not a measurement of physical accuracy or the scanner's
minimum feature size. Approximate twofold symmetry also limits exact tab matching.
Different capture paths, observation counts and possible post-processing remain
confounders; the manufacturer's proprietary raw payloads have not been replayed
through ScanForge.

The next controlled priority is therefore pose consistency and how edges broaden
as views are fused. Evaluate confidence/view-angle handling on the same saved
frames and retain dimensions and feature height. More triangles or stronger
general smoothing alone are not supported as the solution by this comparison.

The inherited [depth cleanup](https://github.com/gegirti/tribuutscan/blob/main/tribuutscan/prep.py)
previously limited meshed thin features: discontinuity rejection was followed by an additional
one-pixel erosion and a 7×7 support window requiring half its pixels to be valid.
A synthetic, front-facing, 250 mm depth strip first survived at six pixels
against missing depth and eight against a farther valid background. With the
audited camera intrinsics, those widths are about 1.56 and 2.08 mm. This is a
filter test, not a measurement of the scanner's minimum physical feature size.
Tracking still uses this legacy policy on subsampled inputs, so the full-resolution test does not quantify
every live-tracking case.

Earlier meshing also removed disconnected components smaller than 1% of the largest
component's area. That suppressed noise, but could remove a genuine small feature
whose connection was not captured. These policies need feature-preservation tests
and measured-reference comparisons. The new surface filter replaces the earlier
gentler experiment; production capture and tracking defaults remain unchanged.

1. Preserve measured surfaces and stop silent capacity loss. Retain original
   recordings, report rejected allocations, and compare surface exports before
   closing or smoothing.
2. Use the same recording to compare 0.25 mm, experimental 0.16 mm, all accepted
   frame poses and a gentler meshing-only cleanup profile. Review thin-feature and
   component retention as well as noise. More triangles alone do not establish a
   sharper, truer feature.
3. Capture a controlled reference with known ribs, gaps, thickness and diameters.
   Use a stable scanner, slow overlapping views, adequate support separation and
   thin matte surface preparation where appropriate. Capture side walls and
   undercuts rather than relying on automatic closing to invent them.
4. Compare the same scanner/part in ScanForge and Creality Scan, with comparable
   distance, surface treatment and processing. This separates remaining fork
   limitations from hardware/capture limitations. Until this exists, do not claim
   parity with the manufacturer's processing or OpenScan's finest examples.
5. If required features still fall below the measured Ferret capability, evaluate
   a separate high-resolution photogrammetry capture with sharp photographs,
   controlled lighting, surface preparation and a scale reference. Validate it
   against physical dimensions before choosing a hardware or workflow change.

Experimental finer/all-frame results are separate local artifacts. They do not
change the default preset or certify scanner accuracy. Private scan images and
meshes are excluded from Git.

For reproducible offline experiments, first create a separate editing copy in the
workspace. Run the following only on that copy, from the checkout, with capture
idle and the original recordings still available:

```sh
# Retain an open measured surface instead of automatically closing missing geometry.
.venv/bin/python -m tribuutscan.fusion captures/EXPERIMENT-edit-scan --voxel 0.25 --open
# Experimental finer grid; this is output spacing, not a new optical measurement.
.venv/bin/python -m tribuutscan.fusion captures/EXPERIMENT-edit-scan --voxel 0.16 --open
# Include all saved accepted frame poses, rather than only merged keyframes.
.venv/bin/python -m tribuutscan.fusion captures/EXPERIMENT-edit-scan --voxel 0.25 --all --open
```

These commands replace mesh outputs on the specified copy and do not add browser
Undo revisions. Use a different copy per setting to retain every result. Do not
run them on the original capture or a manually finished surface you want to keep.
