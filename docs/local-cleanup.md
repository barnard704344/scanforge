# Local selection and cleanup

Open a saved scan and choose **Cleanup**. Tools use the
[icon palette and fixed task action bar](saved-controls.md). Brush, lasso and primitive selections
share the same pink highlighting and **Delete** action. Edits
create an editable copy automatically and use the existing disk-backed Undo/Redo
history (up to six snapshots). The original capture stays unchanged.

## 3D brush

Choose the **Brush** icon, then set **Radius · mm**. Left-drag on the
scan to add spherical regions centred on picked surface samples. Hold **Shift**
while dragging to erase from the selection. **Finish painting** releases the
camera so you can orbit and inspect before saving an edit. **Clear**
or Escape discards the selection without changing geometry.

![A spherical brush selection on a synthetic curved surface](images/local-brush-selection.png)

The brush has a physical radius, rather than selecting everything behind a screen
circle. Surfaces within the sphere are included, including the other side of a
thin wall. Use a smaller radius for nearby surfaces. Each selection supports up to
96 stamps; apply or save it before starting another pass. The lasso remains useful
for selecting through the whole scan from one viewing direction.

## Plane, box and cylinder cuts

Choose the **Cut** icon. Enter model coordinates in millimetres,
or use **Pick centre on scan**. The axes are the saved viewer axes: X left/right,
Y vertical and Z front/back. These are axis-aligned cutting tools.

- A **Plane** selects the side below the chosen axis coordinate. For a horizontal
  table cut choose Y, pick a point on the table, then adjust its Y coordinate.
- A **Box** uses a centre and X/Y/Z dimensions.
- A **Cylinder** uses a centre, axis, radius and length.

**Selected side** reverses the selection to above/outside. Choose **Preview**, orbit and inspect the pink points, then **Delete**.
The green wireframe locates the primitive; pink points show the selected side.
These are geometric sample cuts, not CAD solid Booleans: they do not cap openings
or construct triangle intersections along an exact cutting boundary.

Deletion filters saved points directly, preserves their attributes, retires old
mesh exports and saves a geometric rule in `cleanup.json`. All deletion rules
also filter subsequent point-cloud rebuilds and mesh extraction. Raw recordings,
poses and fused source samples are retained. A cut removing every saved point is
rejected. Up to 32 deletion rules are allowed. **Restore → Restore regions**
restores the removed regions while retaining crop/base settings; Undo can restore
one previous edit instead. Align, edit frames and optimise before deleting regions.

These cuts operate on saved output. They do not mask camera depth before live
tracking/fusion. Live background/table masking remains separate work.

## Named regions

Select geometry, choose **Regions**, enter a name and choose **Store**. Choose
the saved entry and **Select** to use it again for
cleanup. Up to 16 names are stored per scan; saving the same name replaces that
selection. **Remove** removes its definition, not geometry. Saving,
replacement and removal are undoable.

Names store geometric volumes in the scan's coordinate system, not immutable
lists of vertex IDs. Rebuilding a mesh can change the samples inside them. Brush
erase stamps retain their order. Lasso regions retain their original projection.
The definitions are stored in `regions.json`; they are foundations for later
surface-fitting tools, not fitted CAD features or independently movable groups.

## Local surface smoothing

Generate a mesh, select a region, then choose **Smooth**.
**Preview** highlights selected vertices so you can check the
region against the actual surface. Set the number of passes, strength and maximum
movement, then choose **Apply**. Smoothing runs on the host.

The implementation uses paired Laplacian passes to reduce shrinkage. It anchors
open/non-manifold boundaries, sharp edges over 35 degrees, degenerate faces and
the selection rim. Unselected vertices stay fixed. A per-vertex displacement cap
limits movement from the initial surface. Small regions without a movable interior
are rejected; enlarge the selection. The preview shows the region, not a predicted
deformation. Inspect the saved result and Undo if it removes useful detail.

Only the generated mesh changes. Vertex colours and scalar attributes, vertex
count and triangle connectivity are retained; stored normals are recalculated.
The cloud, source frames and recordings stay unchanged. Previous printable STL
and coloured-solid exports are retired. Export the edited surface as PLY or
**Surface mesh · STL (mm)**. This does not close holes, guarantee freedom from
self-intersections or create NURBS/STEP geometry. Regenerating the mesh replaces
manual smoothing and island cleanup. Undo restores the previous mesh and exports.

Smoothing accepts 1–20 passes, strength 0.05–0.5 and movement limits 0.01–5 mm;
surfaces above three million triangles must first be reduced externally. These
limits bound processing, not measurement accuracy.

## Safeguards and validation

Paired access, idle-capture guards and selected-model versions apply to all edits.
Smoothing also checks the mesh version. Changing the scan invalidates the local
selection. Changes publish through staged history snapshots; a failed edit leaves
the saved geometry unchanged.

Regression checks cover region coordinates and viewer/fusion axis conversion,
ordered brush erasing, primitive inversion, persisted cuts, named-region history,
noise reduction, fixed boundaries/creases, displacement caps, unchanged originals,
export retirement, stale/busy guards and real subprocess execution. Synthetic
browser checks exercise brush gestures, save/reload, smoothing, cuts and history.
Real-scanner quality and very large mesh throughput still need validation.
