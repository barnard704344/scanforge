# Fit scan regions into smooth CAD

Use **Mesh → Fit CAD** to fit one selected region as an analytic plane or
smooth cubic B-spline surface, inspect its residual error and export STEP. An
optional 5 mm offset creates a smooth CAD cutting body. Fitting reads the saved
point cloud; it does not require a generated triangle mesh or change the scan.
Mesh-only smoothing does not modify these source points.

The [control panel](saved-controls.md) keeps fitting properties in one inspector
and Preview/Save fit/Cancel in the fixed bottom action bar.

## Select, fit and inspect

1. Open a saved scan. In **Cleanup**, paint a region with the 3D brush or draw a
   lasso. Finish painting so the camera can orbit.
2. Choose **Fit CAD**. This carries the selection into
   **Mesh → Fit CAD**. Alternatively, choose a saved named region or
   **Whole scan** in the fitting panel.
3. Choose **Plane** or **Cubic B-spline**. Plane uses an orthogonal least-squares
   plane. B-spline fits a height field over the patch's local principal plane.
4. For B-splines, set **Controls per side** (4–10, default 6) and **Smoothness**
   (0–1, default 0.01). More controls can follow smaller features; more smoothing
   suppresses variation and can flatten real curvature. Inspect rather than
   assuming the default is appropriate for every scan.
5. Set **Error colour range ± mm** (default 0.1 mm), then **Preview**.
   The host builds and validates the CAD face and returns an orbitable preview.
6. Switch **Preview display** between surface, error points or their overlay.
   Read the held-out RMS, 95th percentile, maximum and percentage within the chosen
   range. Cancel or change settings before saving if the fit loses useful detail.
7. **Save fit** creates an editing copy automatically. Existing editing
   copies use the same six-snapshot Undo/Redo history as cleanup and alignment.

![Fit residuals shown on synthetic selected scan samples](images/surface-fit-error.png)

The boundary is the **convex envelope of selected samples in the fitting plane**.
It can bridge concave rims, gaps and holes: these areas are inferred geometry,
not recovered scan data. Very complex outlines are limited to 96 boundary corners.
The overlay helps identify a fitted face extending across a gap. No automatic
hole detection or exact trimming to an arbitrary brush/lasso boundary is claimed.

## Error colours and held-out validation

Blue means the scan sample is below the fitted height; red above; green near the
fit. The selected range controls the colour ramp and the percentage figure. The
reported errors are **signed height residuals along the patch's principal-plane
normal**, not exact shortest distance to the CAD surface, scan-to-part accuracy,
a certified geometric tolerance or a Hausdorff bound.

Samples are selected deterministically: up to 50,000 source points, with every
fifth sampled point held out of height fitting. Principal-plane orientation and
origin use training points. At most 20,000 training points form the bounded spline
solve; at most 10,000 held-out points contribute to validation. Training and
held-out statistics are both stored. A four-pass robust weighted solve reduces
outlier influence on B-splines, with second-difference regularisation on the
control heights. Plane fitting is ordinary orthogonal least squares.

A low residual cannot establish accuracy beyond the source scan, correct design
intent or adequate support in unscanned areas. Every selected region must have
at least 40 points, enough additional points for its requested net, at least a
1 mm span on both local axes, and appreciable width. Select a broader patch or
fewer controls when a small brush region has insufficient samples.

## Smooth cutting bodies

Enable **Thicken fitted surface**, set thickness (0.1–20 mm, default 5 mm) and
choose behind/in front. Preview again. FreeCAD offsets the smooth CAD face and
constructs its boundary walls into a solid. It checks validity, closure and
positive volume, exports STEP, then reimports it to check validity and volume.
The tessellated preview is also checked for watertightness/self-intersection.

This body contains the fitted B-spline/analytic CAD geometry and offset walls.
It is separate from **Thicken surface**, which offsets the scanned triangle mesh
and provides a faceted STEP. The fitting itself changes the contact skin by the
reported approximation; thickening retains that fitted skin at its position.
Offset directions follow the fitted face's normal, aligned with source normals
when available. Inspect orientation before using it as a cutting tool.

Tight bends or offsets can fail in the CAD kernel. Try the other direction, less
thickness, a smaller patch or stronger smoothing. A failed requested body does
not save a partial replacement: uncheck thickening to save just the surface.

## Export and edit

In **Export**, the available fitted artifacts appear:

- **Fitted surface · STEP (mm)**: one analytic plane or a trimmed cubic B-spline
  face, as a surface body.
- **Smooth cutting body · STEP (mm)**: the optional closed CAD solid for operations
  such as subtraction in FreeCAD/Fusion.
- **Smooth cutting body · STL (mm)**: a tessellation of that solid for mesh tools.

STEP holds actual smooth surfaces; display/STL triangles approximate them at a
0.02 mm requested tessellation deflection. The separate source mesh exports keep
their previous meaning. CAD subtraction was tested with FreeCAD; no claim is made
that every fitted body will complete every downstream application's Boolean.

**Inspect** loads its surface/body in the main viewport. **Edit settings** restores the selected region, type, controls, smoothing, colour
range and optional thickness for another preview. Saving replaces the current
fit on the editing copy; Undo restores the preceding fit and exports. This is
one fitted patch per saved scan, not a multi-patch CAD feature history.

## Storage, dependencies and safeguards

FreeCAD Python libraries on the host are required. CAD work runs headlessly in
an isolated worker; phones and browsers need no CAD installation. The HTTP
process does not load FreeCAD or Open3D. No ScanRuler installation or runtime is
used by this independently implemented fitting workflow.

Saved output comprises `fitted.step`, its display `fitted.ply`, error samples in
`fitted-error.ply`, optional `fitted-body.step`/`.ply`/`.stl`, and `fitted.json`.
The JSON retains the control net in millimetres, knots, boundary, settings, source
hash and validation report. Source points, normals, frame archives, poses and
recordings remain unchanged. Geometry-changing operations retire derived fits
through the existing export retirement path; Undo can restore them.

Pairing, idle processing/capture guards, selected-model versions and source cloud
hash/version checks protect preview, save and download. Temporary preview files
remain outside the scan library and are cleaned when the host closes. Changing
settings or the source invalidates the preview.

## Current limits and validation

Fit a patch which can be represented as one height field. Regions wrapping around
an object, opposing surfaces, steep folds and long narrow strips need smaller
selections. Source normals identify some ambiguous selections; missing/noisy
normals can defeat that check. High residuals remain visible, rather than being
hidden by an automatic success threshold.

Multiple joined patches, tangent continuity between patches, automatic patch
layout, cylinders/cones and sketch/extrude/revolve reconstruction remain future
work. This tool does not automatically reconstruct a whole head, housing or
original parametric model.

Regression checks cover basis partition/linear reproduction, convex boundaries,
held-out residuals, noisy/degenerate/opposing data, actual analytic/B-spline STEP
round-trips, smooth offset solids, a real FreeCAD Boolean subtraction, unchanged
sources, history and paired/stale/busy guards. Synthetic browser checks cover the
brush-to-fit handoff, error/overlay views, thickness, automatic copy, saved-setting
reload, STEP/STL downloads and laptop/phone layouts. Real-scanner fitting quality
still needs validation.
