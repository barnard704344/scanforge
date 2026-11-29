# Saved-scan workspace

Choose **Files → Open Scan Library → Open scan** in capture. The selected result opens
in a workspace with the same colours and tabbed controls as the capture UI.
**← Capture** returns to capture; opening a saved scan does not require the scanner
to be connected. Editing and processing require capture/recording to be idle.
Use **Scan Library** in the header to return to that card. Display names and
related versions are managed in the [library](scan-library.md); folder IDs and
recording links remain stable when a name changes.

![Saved-scan workspace showing synthetic test geometry](images/saved-control-panel.png)

*All screenshots here use synthetic sessions, not private scanner data.*

## View

Inspect the point cloud, generated mesh or printable solid. Drag to orbit,
right-drag to pan and scroll to zoom. **Fit view**, **Front**, **Right**
and **Top** provide useful starting views. Choose camera colour, grey, height or
observation colouring. Coverage reflects observed points, not unseen surfaces.

The side panel reports point count, spacing and accepted views. Blank live
capture/tracking fields are not presented as saved-scan status. A chosen display
mode stays selected when polling reloads generated artifacts.

## Frames

**Frames** inspects saved tracking statuses and keyframe contributions, excludes
or restores inclusive frame ranges, and manually realigns a selected section.
Rebuilds use an editing copy with persistent Undo/Redo and preserve the original
capture. Work on an uncropped free-object scan before lasso cleanup. Non-keyframes
can be pose-only; untracked frames cannot be recovered automatically here. See
[accepted frame editor](frame-editor.md).

## Align

![Alignment within the saved workspace](images/saved-alignment.png)

The **Align** tab hosts the existing two-scan alignment tools inside the workspace,
automatically loading the current result as reference. Choose a second scan to
load its preview automatically, then adjust position/rotation or optionally pick
matching landmarks. Save a new aligned session and open its result to return to
this workspace. Switching tabs preserves the loaded pair for the same opened scan.

For quick manual alignment, choose **Move scan** or **Rotate scan** and drag the
amber scan directly. The blue reference stays fixed. Use **Orbit view** to move
the camera. Each completed drag is one undo step; Escape cancels an active drag.

After rough positioning, **Refine alignment** fits the nearby overlapping surfaces
on the host. Optionally use **Select overlap** to restrict the fit to a boxed
shared region; excluded preview points dim. Inspect the proposed result and its
sampled fit report, then Undo/Redo or save it. Failed fits leave the placement
unchanged. See the [refinement walkthrough](alignment.md#refine-the-overlapping-surfaces)
for selection, cutoff settings and limits.

See [alignment](alignment.md) for restrictions. Align uncropped, single-piece
free-object scans with matching range and calibration **before** lasso cleanup.

## Editing copies and history

**Export → Save separate copy** creates a new `*-edit-*-scan` session. The first cleanup or
mesh/processing action on an original also creates this copy automatically.
Original files remain unchanged. Copies retain frame data and references to raw
recordings; they do not duplicate the raw recordings, so keep those sources.

Changes on the copy are saved on the host. **Undo** and **Redo** restore saved
geometry, cleanup policy and available mesh files, not just the camera. History
survives browser refreshes and host restarts, retaining six states (up to five
undo steps). A new edit after Undo discards that redo branch. History takes disk
space; the application checks for room before copying session data.

Operations run on a temporary sibling session before being published. A failed
processing operation leaves the working geometry at its previous revision.
Selections that changed in another browser or source versions that changed since
loading are rejected rather than applied to a different model.

**Continue latest saved scan** in capture skips editing copies and continues a
capture session. Use an original capture for further scanning, then edit its output.

## Cleanup

Use the [CAD-style control panel](saved-controls.md): choose a labelled icon tool,
adjust its properties, then use the fixed task actions at the bottom.

![Lasso cleanup preview on synthetic test geometry](images/saved-cleanup.png)

1. Orbit to an angle that separates the unwanted region from the wanted surface.
2. Choose **Cleanup → Lasso**. The view changes to points and camera movement
   pauses while selecting.
3. Draw around the unwanted points. Selected displayed points turn pink, with a
   count in the panel.
4. Choose **Delete** to save the cleanup, or **Clear**
   to release the camera without deleting anything.

Deletion immediately hides the selected points as a pending preview. Wait for the
host to save and reload the edited cloud; the completion message reports how many
points were removed and how many remain. If saving fails, the preview is restored.
Lasso deletion filters the saved point cloud directly instead of rebuilding every
captured frame. Frame archives, poses, colours, normals and observation counts are
retained, and the saved cleanup rule also applies to later mesh generation.

**Selection goes through all surfaces along the viewing direction**, not just the
frontmost surface. Check the highlighted region before deleting, and use Undo
if needed. Up to 32 deletion regions are retained per editing session. **Cleanup → Restore → Restore regions** restores deleted brush, lasso and primitive regions, while leaving crop settings.

Lasso regions are saved in world space and filter point-cloud output and regenerated
mesh surfaces. They do not destroy the raw depth recordings. Align and optimise
first: pose optimisation is refused while lasso regions exist, because moving the
geometry would change where those regions cut it. Clear or undo cleanup first.

**Cleanup → Crop / base** keeps the geometry inside its six adjustable faces. **Clear
crop** restores the pre-crop extent. **Remove base / Keep base** use the detected
support plane when the scan has one. These operations also use the editable copy
and persistent history. Rebuild a mesh after lasso or base cleanup.

Cropping and Clear crop use the full saved fused cloud without remerging captured
frames. Expanding/clearing a crop restores points outside the old box while
retaining lasso cleanup and base filtering. Cropping retires old mesh exports;
use **Mesh → Generate mesh** when ready, rather than waiting for an automatic
remesh during the crop. Older sessions without a fused-state file use the slower
frame-restore fallback once. The completion message waits for updated points to
reload in the viewport.

### Brush, primitive cuts, named regions and smoothing

**Paint selection** adds depth-local spherical regions; Shift-drag erases selection.
Finish painting to orbit. Expand the primitive controls for plane, box and cylinder
cuts, or save a named region for reuse. All use the shared pink selection and
editing-copy history. **Local surface smoothing** applies only to the generated
mesh and preserves selection rims, open boundaries and sharp edges. Rebuilding a
mesh replaces smoothing. See [local cleanup](local-cleanup.md) for controls,
units, persistence, export behaviour and limitations.

## Floating mesh islands

**Cleanup → Remove floating mesh islands** previews small disconnected surface
components in pink before removal. The largest component is always kept. Apply
uses an editing copy and Undo/Redo; source points and recordings stay unchanged.
This is mesh-only cleanup and rebuilding the mesh replaces it. See
[floating mesh islands](mesh-cleanup.md) for export behaviour and safeguards.

## Mesh

**Generate mesh** fuses recorded depth when the recordings and matching calibration
are available. A rough point-cloud mesh may be generated instead if those sources
cannot be used. The status message distinguishes the fallback.

**Optimise alignment** and the point-spacing buttons reprocess the saved geometry.
Spacing is not a dimensional-accuracy guarantee. Geometry changes may retire meshes;
generate them again before exporting. If reconstructing a closed solid crosses a
deleted lasso region, the cleaned surface is exported instead, with closure marked
false. Do not assume every STL is watertight or suitable for printing.

### Fit smooth CAD surfaces

**Cleanup → Fit CAD surface to selection** carries a brush/lasso region into
**Mesh → Fit CAD surface**. Fit a plane or cubic B-spline, inspect held-out height
errors and optionally thicken the fitted skin into a smooth 5 mm CAD cutting body.
Save STEP, reload its settings and use Undo/Redo. See
[surface fitting](surface-fitting.md) for convex-boundary, error-metric and
single-patch limitations.

### Thicken surface for CAD

**Mesh → Thicken surface** previews a closed shell with a 5 mm default thickness,
normal/reverse/both-side directions and optional CAD detail reduction. Save an
editing copy, then export the separate cutting-shell STL or optional FreeCAD STEP.
Undo/Redo restores the shell and exports. See [cutting shells](cutting-shell.md)
for accuracy, topology, CAD subtraction and invalidation limits.

## Export

Download the point cloud, surface mesh, available STL or coloured solid, or save
the current camera view as PNG. Unavailable artifacts are disabled. PLY coordinates
are metres; STL coordinates are millimetres. Check scale and orientation in CAD or
the slicer. Saving a PNG does not save the processing session or raw recordings.

If no saved printable STL exists, **Surface mesh · STL (mm)** exports the current
surface directly. It keeps any holes in that surface. See [STL export](cad-handoff.md).

This release includes brush/lasso selections, primitive cuts, named regions, local
smoothing, crop cleanup, previewed mesh-island removal, integrated alignment and
surface STL export. Hole-repair brushes, measurement/section
tools and CAD deviation maps
and multi-patch/whole-part reverse engineering remain future work; see the [proposed roadmap](roadmap.md).
Synthetic automated and browser checks
do not replace validation on real scans.
