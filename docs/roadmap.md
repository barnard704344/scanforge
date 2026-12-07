# Saved-workspace roadmap

Priorities updated 7 December 2026. Items are proposed unless marked implemented;
this is not a release schedule. Current behaviour is documented in the
[saved-workspace guide](saved-workspace.md) and [build status](build-status.md).

**Current priority: measured scan detail and resolution.** Complete the capture,
fusion-capacity and reference comparisons in [scan quality](scan-quality.md)
before adding further workspace features. The existing Detail preset alone does
not establish adequate quality.

The same-part manufacturer comparison now points specifically to edge broadening:
prioritise consistent frame poses and measured view/confidence handling in fusion,
using identical saved input for each change. The existing retention fix is not a
claim of parity with the manufacturer's edge definition.

The saved-input frame-count baseline confirms broader full-scan rim profiles than
short reconstructions. Narrowing the TSDF band failed to recover detail; lowering
observation count added floating surfaces. Fixed-pose confidence experiments and
bounded pose-only refinement have now run, without a useful overall improvement.
Reference-guided rejection sharpened selected sectors but remains biased toward
its chosen model. Next compare recorded poses against fixed poses over a known
stationary capture interval, before adopting more fusion changes. Continue
matching-sector, feature-height, dimensional and coverage checks. Confidence
weight must not replace the count of distinct supporting frame observations.

The existing path is capture → open → align → clean up → mesh → export.
Keep these tools in the saved workspace, working on the currently opened session,
with processing on the host so a paired phone can use the same tools.

## Live tracking: next steps

Faster tracking and marker seeding (29–30 November 2026) are implemented; a replay
of the benchmark take now has a median frame of about 49 ms. In order, next:

1. Validate on a fresh live take.
2. Keep the background out of tracking, the cloud and recovery consistently.
3. Score surface confidence in the live view and in fusion.
4. Cut the remaining frame time (recovery searches, ray cast growth).
5. Check colour-to-depth registration with a target.

Details, measurements and how to test each step:
[build status](build-status.md#next-steps-for-live-tracking).

## Accepted-frame recovery: implemented, awaiting real-scan validation

The [frame editor](frame-editor.md) now supports accepted-frame visibility, range
exclusion/restoration, safe rebuilds, manual rigid section alignment and persistent
Undo/Redo. Next validate real interruptions and larger recordings; raw image
playback, re-tracking unposed frames and live GPU rewind remain future work.

## 1. Inspect and measure

Start with a movable section plane and two-point distance measurement in
millimetres. Let users inspect hidden surfaces and check a known dimension before
export. Make section viewing reversible without modifying the scan. Distinguish
displayed measurement precision from validated scanner accuracy.

Later, fit planes, circles and cylinders for useful engineering dimensions, with
fit residuals and clear indication of which points support each fit.

## 2. Finish cleanup

Brush selection with erasing, plane/box/cylinder sample cuts, reusable named
regions and local mesh smoothing are implemented with editing-copy Undo/Redo;
see [local cleanup](local-cleanup.md). Previewed floating-island removal is also
available. Automatic working-copy preparation, uncertain-base review, bounded
small-hole repair and boundary-preserving reduction with sampled deviation checks
are also implemented; see [saved workspace](saved-workspace.md) and
[mesh cleanup](mesh-cleanup.md). Next: live background masking
before tracking/fusion, true solid Boolean cuts and repair of larger missing surfaces. Preserve original sessions,
editing-copy history and the distinction between measured and reconstructed
surfaces. Mesh reduction should report geometric deviation, not just triangle count.

## 3. Alignment refinement: implemented, awaiting real-scan validation

Local surface refinement is now available after direct move/rotate or landmark
alignment, with an optional overlap box, sampled fit report and one-step undo.
See the [alignment guide](alignment.md#refine-the-overlapping-surfaces) for its
limits. Automatic global registration and opposite-face rim alignment are also
implemented, with source cleanup policies retained through combined-session fusion.
Next, validate partial real scans, estimated seam thickness and difficult/repeated
surfaces against measured references.

## 4. Compare with a reference

Add a reference model and signed deviation colours, pinned readings and an
exportable report. Establish alignment, units and usable scan quality before
presenting tolerances. Wall-thickness analysis can follow once mesh orientation
and open-surface limitations are handled explicitly.

## 5. Portable inspection projects

The Scan Library now provides thumbnails, display names, search/filtering,
related versions, owned storage details and reversible Bin. See the
[library guide](scan-library.md). Next, save annotations, measurements and view
state with the session, and provide portable project packaging that accounts for
raw-recording dependencies.
[Surface STL export](cad-handoff.md) supports external CAD workflows. Importing
CAD projects/STEP into the library and multi-patch/whole-part reverse engineering remain later work.
Closed thickened cutting shells with STL and optional FreeCAD faceted STEP export
are now available; see [cutting shells](cutting-shell.md).
