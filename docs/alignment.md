# Aligning saved scans

Open a saved scan from **Files → Open Scan Library → Open scan**, then select the **Align** tab.
This is a saved-scan tool; it does not replace the live coverage pane or its paused camera.
You can use it without the scanner connected, with the scanning environment installed.

![Saved-scan alignment workspace with synthetic test geometry](images/web-alignment.png)

*Browser screenshot using synthetic sessions, not a physical scan.*

## First-release limits

Automatic and manual previews accept saved visible point clouds, including tabletop,
cropped and cleaned scans. Saving a combined session requires both scans' saved
session, keyframes, merged-frame data and scene data, with the same camera
calibration fingerprint and depth range. Join unfinished capture pieces first.
Keep referenced raw recordings for later meshing; a bare PLY cannot supply those frames.

## Automatic alignment

1. Open **Align**, choose the second scan, leave **Auto** selected and press
   **Auto align scans**. The blue reference stays fixed. No initial manual placement
   is required. Capture and other processing must be idle.
2. Thin parts with a clear outer rim and opening are checked for **opposite faces**
   first. The matcher tests flipped outlines and opposing surface relief, aligns
   the rim and opening, then uses the observed rim to locate the join in depth.
   It keeps the broad top/bottom surfaces separate. For other shared surfaces,
   Open3D FPFH/RANSAC and OpenGR Super4PCS supply global poses, followed by robust
   point-to-plane ICP. Scale stays fixed; scans must depict the same object.
3. Inspect the amber/blue overlay from several angles. Opposite-face proposals
   report outline and rim fit; **Other orientation** cycles similarly fitting
   directions when the outline repeats. Surface proposals report sampled
   surface distance and moving/reference overlap within the matching cutoff.
   Those are fit diagnostics, not dimensional accuracy measurements. **Undo**
   restores the prior preview; **Redo** reapplies the proposal.
4. Choose **Manual** to adjust the proposal with dragging, corresponding points,
   numeric nudges or local refinement. Switching modes preserves the placement.
   **Save aligned copy** creates the approved combined session.

Automatic matching options let you choose the shared-surface engine and expected overlap
(default 40%, range 20–95%). Automatic mode falls back to Open3D if OpenGR is
missing or fails. Explicit OpenGR surface search reports that failure. The
opposite-face detector runs before either shared-surface engine. For general
surface registration, weak overlap, unconstrained geometry and similarly scoring
distinct placements are rejected;
use distinctive matching points in Manual. Repeated/symmetric geometry can still
produce misleading fits, so inspect every proposal. Failure leaves placement unchanged.

Opposite-face detection samples up to 120,000 points per scan and uses labelled
outer/inner contours with a bounded rotation search. It requires corresponding
closed outlines, inverse relief and a consistent rim. It checks for face crossings;
it does not fill gaps or invent a mesh. Rim-based separation is an estimate: two
open faces alone do not establish true material thickness. Inspect the joint,
especially where the rim is incomplete. Flat featureless faces may still need
manual placement or another capture that includes the side wall.

The last successful Auto preview, including its scan pair, is restored after page
reload only when both saved source versions still match. Manual adjustments,
Undo and loading another pair clear the alternative-orientation selector.

For general surface registration, the worker samples up to 30,000 points per scan,
uses adaptive voxel spacing and
at most 6,000 points for global features. RANSAC uses two bounded 40,000-iteration
searches. Super4PCS samples 200 points, has a ten-second search budget and an
18-second external timeout. ICP runs in bounded batches. Sources are checked
before and after work; stale results are rejected. No source files are changed.

### Install OpenGR

The current checkout has OpenGR built. For a fresh installation with Git, CMake
and a C++ compiler, run `bash tools/build-opengr.sh`. The script pins upstream
revision `abfe0f4d222bc5905e2c7eb6d53363c981cfef39`, fetches its dependency
submodules and builds only Super4PCS under ignored `build/opengr/`.
Tribuutscan discovers that binary, a `Super4PCS` executable on PATH, or the executable
specified by `TRIBUUTSCAN_SUPER4PCS`. Open3D is already part of the scanning environment.

References: [Open3D global registration](https://www.open3d.org/docs/release/tutorial/pipelines/global_registration.html),
[OpenGR usage](https://storm-irit.github.io/OpenGR/a00012.html),
[OpenGR source and Apache-2.0 license](https://github.com/STORM-IRIT/OpenGR).
Open3D is MIT licensed. The adapter calls the upstream libraries/executable;
it does not vendor their implementation. Preserve upstream and dependency
license notices when redistributing a built executable.

## Align and inspect

1. The opened scan loads automatically as the blue **Reference**. Choose a
   second scan under **Add a second scan**; its amber preview loads automatically.
   **Reload previews** is available if a source changes or a load needs retrying. Preview downloads are limited to 200,000
   points per scan; saving uses the full saved frame data.
2. Choose **Manual**, then **Move scan** and drag the amber scan to reposition it across the
   current view. Choose **Rotate scan** and drag it to turn it around its centre.
   An amber outline identifies the moving scan. The blue reference stays fixed.
   Release to apply one undoable adjustment; **Escape** cancels the current drag.
   Mouse and one-finger touch dragging are supported.
3. **Orbit view** rotates the camera; right-drag pans and the wheel zooms. To move
   the scan along a different plane, orbit to another angle, then use Move scan.
   **Fit view** frames both scans. The **Preview** selector shows either scan alone.
4. For optional feature-based fitting, use **Pick reference** to select at least three distinctive, spread-out
   features. Select the same features in the same order with **Pick moving**.
   Only the selected scan is visible while picking. Click a pick button again
   to finish picking. Orbiting remains available; a drag does not select a point.
5. Press **Align point pairs** when using landmarks. Three to twelve pairs are supported. Collinear
   or coincident selections are rejected. The reported RMS error measures only
   the selected point pairs; it does not establish whole-surface accuracy.
6. Inspect the overlap from several angles. Use **Nudge position and rotation**
   for adjustments in millimetres and degrees. Rotation is around the moving
   scan's centre. Leaving a numeric field commits that adjustment and resets the
   field to zero for the next nudge. **Undo**, **Redo** and **Reset** affect the
   preview transform, not the saved originals. **Centre together** is a starting
   aid, not automatic surface registration.

Clear and repick landmarks if a point was selected incorrectly. Changing either
source selection reloads the relevant preview automatically and clears the old
alignment and landmark selections.

![Direct movement and rotation tools with the moving scan outlined](images/alignment-drag.png)

*Synthetic browser test: the outlined amber scan is adjustable; the blue reference is fixed.*

## Refine the overlapping surfaces

After rough placement with dragging or matching points, use **Refine alignment**
to propose a small surface adjustment. The blue reference stays fixed. This is a
local fit, so it needs the shared surfaces already close together.

1. Show **Both scans** and inspect the overlap. Optionally choose **Select overlap**
   and drag a box around useful shared geometry. Selected points retain their
   blue/amber colour; excluded points dim. Selection goes through the surface and
   stays in the selected world-space region when you orbit. **Use whole scans**
   clears it. A manual transform or completed refinement also clears the selection.
2. Set **Maximum matching distance** (1–50 mm; default 10 mm) to cover the remaining
   placement error. This is a correspondence cutoff, not a measurement tolerance.
   Only nearby surface matches influence the fit. Use a region with corners or
   varied shape, excluding supports, background and mismatched areas.
3. Press **Refine alignment**. A separate CPU worker on the host performs robust
   multi-scale point-to-plane registration. Capture/recording/processing must be
   idle. The browser remains responsive; the scan inputs are locked until it finishes.
4. Inspect the proposed overlay from several angles. The report compares sampled
   nearest-match RMS and the share of sampled moving points within the cutoff,
   plus the centre shift and rotation. These numbers do not measure dimensional
   accuracy or prove the correct pose. **Undo** restores the rough placement in
   one step; **Redo** restores the proposal. **Save aligned copy** saves the chosen
   transform using the full session data.

![Refinement preview on synthetic curved surfaces](images/alignment-refine.png)

Refinement uses up to 30,000 sampled points per selected scan, with a bounded
iteration budget. It rejects insufficient overlap, ambiguous/flat geometry,
large corrections or a worsened nearest-match RMS. A rejected job leaves the
previous placement unchanged. At least 100 selected points per scan and 20%
moving-point overlap are required; these are acceptance guards, not quality
certification. Similar or repeated shapes can still produce misleading fits.

Refinement uses the visible cleaned point clouds; saving has the full-session requirements above. Source
files and source versions are checked before and after processing. No source
scan is modified, and refinement does not run trajectory optimisation.

## Save and clean up

Press **Save aligned copy** after inspecting the alignment. Saving requires
capture, recording and other processing to be idle. A separate host job creates
a new `*-aligned-*-scan` directory. Both original sessions remain unchanged.
The saved result retains transformed frame poses, masks, keyframes and references
to source recordings, rather than exporting only the displayed point cloud.
An `alignment.json` file records the source names, transform and source versions.
Each source's crop, base and cleanup decisions are baked into the combined accepted
frame samples. An owned `alignment-policies.npz` snapshot also filters raw depth
before subsequent fusion, so remeshing cannot restore the discarded base or debris.
Further combinations retain these policies recursively. The combined session uses
free-object coordinates; each source's support/cleanup remains in its original frame.

Saving does not run pose optimisation: that could alter the alignment you just
approved. Combined sessions block trajectory optimisation, frame placement edits
and capture continuation; edit or capture a source, then add it through Align. It also does not claim that the scans overlap sufficiently. If a source
changed since loading, reload it before saving. A failed job does not publish a
partially written result.

Choose **Inspect result, crop & process** when saving finishes. The saved-result
workspace provides cleanup, mesh generation and exports. Choose **Mesh → Generate mesh**
when ready; source recordings and compatible calibration must still be available.

After alignment, use the [Cleanup tab](saved-workspace.md#cleanup) for lasso deletion
and crop cleanup on an editable copy. Existing source cleanup stays preserved;
combined-session base controls do not restore source geometry removed before alignment. Local surface refinement, brush/primitive selections,
local smoothing and previewed island removal are available; see
[local cleanup](local-cleanup.md). Automatic general mesh repair remains future work.

Validation includes synthetic sessions and an initial real head-scan trial on
23 November 2026. Controlled offsets on separate point subsets of a real fused
scan were recovered, and refinement/preview undo/redo were exercised with two
independent saved head captures. This is limited implementation evidence, not a
scanner-accuracy test; inspect each new alignment and see [build status](build-status.md).

Automatic registration validation covers synthetic large rotations/translations,
partial overlap with noise, planar rejection, OpenGR native PLY/matrix interoperability,
missing-engine fallback, worker authentication/stale/busy guards, preview Undo/Redo,
and cleaned tabletop plus nested-session preservation. UI handlers are exercised
with a simulated host and real Three.js transforms; these checks do not constitute
a physical scan accuracy test.

Opposite-face validation includes a synthetic curved shell with a keyed opening,
large capture rotation and known separation, plus same-face/flat/missing-rim/scale
rejection. On the latest real cleaned pair, the new rim path detected a near-180°
normal reversal and produced a preview (approximately 0.90 mm outline RMS and
0.42 mm rim RMS). These are fit diagnostics, not physical measurement accuracy.
The previous generic ICP path rejected that pair as planar; it is now handled by
the specialised rim path. Working copies and original scan files were fingerprinted
to verify the preview left them unchanged.
