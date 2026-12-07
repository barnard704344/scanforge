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

## Automatic preparation on opening

Opening a scan from the library prepares a working copy on the host, then opens
that result. Reopening an unchanged original reuses its latest automatic working
copy, including manual edits and Undo state. An existing editing copy is prepared
only once. The original capture and raw recordings are preserved. Demo browsing
does not run preparation.

Preparation removes the confirmed support base and small detached point-cloud
fragments. It uses the capture's saved support plane. For a saved table-supported scan, it can also recognise a broad, nearly circular platform above that plane
when a smaller raised subject is clearly inside it. Unsupported or ambiguous
base guesses are left unchanged. Base removal follows measured surfaces rather than deleting everything in a
fixed height band. Elevated model surfaces seed a connected model region; colour
helps distinguish low flanges from the support when the colour evidence separates
them. Low material with conflicting evidence is retained. **Review uncertain base**
opens an area-by-area review. Only the selected uncertain area is highlighted
in pink; use **Previous**, **Next**, the area list, or **Focus area** to inspect it.
**Keep as model** resolves that area without changing geometry or exports.
**Remove as base** removes exactly the highlighted samples, filters the current
surface and retires outdated solid exports. The decision persists through mesh
rebuilds. **Keep all remaining areas** explicitly accepts all currently visible
pending areas without deleting anything. Each choice is saved with Undo/Redo,
and review advances to the next pending area. **Close review** returns to normal
editing; use the brush for a finer selection. Similar-coloured contact areas can
require manual review. Older height-cut working copies are upgraded on opening,
as one undoable edit. No smoothing or hole filling runs automatically. Larger detached pieces and long thin pieces remain for review.

The **Scan preparation** strip reports the result and provides **Show before**
(a read-only point-cloud comparison), **Undo cleanup**, and **Restore base**.
After undoing, **Run cleanup** explicitly prepares the current geometry again.
Undo cleanup keeps subsequent lasso regions and crop settings; regular Undo/Redo
also restores preparation and any previous mesh exports. Restoring geometry
requires a fresh mesh before mesh export. Reopening does not silently reapply
cleanup after Undo.

Small-fragment removal is retained as a spatial policy during point-cloud and
mesh rebuilds, including rough-mesh fallback. Existing surfaces are filtered
without resampling; outdated solid exports are retired when geometry changes.
Undo automatic cleanup before changing frame placement, optimising poses or
aligning scans, because those operations can move geometry relative to the saved
fragment policy. The preparation result and before view belong to the working
copy, so keep that folder together with its referenced recordings.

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
load its preview, then use **Auto align scans** or switch to **Manual** for
position/rotation and matching landmarks. Inspect the preview before saving a new
aligned session, then open its result to return to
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

See [alignment](alignment.md) for restrictions. Cleaned/tabletop sources are
supported and their cleanup policies are preserved through later fusion. Undo
automatic preparation before alignment. Saving requires full single-piece source
sessions with matching range and calibration; a bare PLY is insufficient.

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

Surface generation from raw recordings now preserves supported narrow features
and small repeatedly observed components. It rejects sparse/inconsistent depth
returns without eroding every edge. Review unwanted detached pieces with the
previewed island-removal tool. Existing meshes must be regenerated to benefit;
the change cannot restore detail from a point cloud that already lost it. See
[scan quality](scan-quality.md#narrow-feature-preservation-in-surface-generation).

**Generate surface** keeps measured open geometry; **Make solid** closes the
existing surface as a separate derived result. **Inspect / repair** offers defect
overlays, previewed small-hole repair and boundary-preserving simplification. See
[mesh finishing](mesh-cleanup.md#scanned-surface-printable-solid-and-meshlab-tools)
for limits and optional PyMeshLab installation.

**Optimise alignment** and the point-spacing buttons reprocess the saved geometry.
Detail uses 0.25 mm spacing and mesh voxels; Fine uses 0.5 mm, Medium 1 mm and
Coarse 2 mm. Tracking retains its existing grid. Smaller spacing costs memory and
processing and cannot recover features the sensor did not measure. Spacing is
not a dimensional-accuracy guarantee. Geometry changes may retire meshes;
generate them again before exporting. If reconstructing a closed solid crosses a
deleted lasso region, the cleaned surface is exported instead, with closure marked
false. Do not assume every STL is watertight or suitable for printing.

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

### Returning to a generated mesh

Generated surface meshes and printable exports stay on the saved editing copy.
Reopening an existing editing copy does not run initial preparation again. Opening
its library source reuses the matching editing copy when the source version still
matches; older copies are reused only when their preserved initial state verifies
the origin. A changed source or a copy in the Bin is not silently substituted.

The viewer opens an existing mesh by default and remembers explicit display and
colour choices per saved scan in browser storage. Choosing Point cloud remains
an explicit preference. If a remembered printable solid no longer exists, the
viewer falls back to the available mesh. Display preferences never change exports.
