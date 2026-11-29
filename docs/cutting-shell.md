# Thicken a scan for CAD subtraction

Use **Mesh → Thicken** to turn an open scanned surface into a closed
cutting shell. The default thickness is **5 mm**. This is useful for making a
mating face, mould insert, clearance tool or scanned surface to subtract from a
CAD body. The original point cloud and surface mesh stay unchanged.

![Five-millimetre cutting-shell preview on a synthetic curved surface](images/thickness-preview.png)

For a smooth fitted CAD skin instead of a faceted reference, use
[Fit CAD surface](surface-fitting.md). It fits selected point-cloud regions and
can offset the fitted face directly into smooth STEP.

The [control panel](saved-controls.md) keeps thickness properties together, with
Preview/Save shell/Cancel fixed below them.

## Prepare and preview

1. Open a saved scan and generate its surface in **Mesh**.
2. Clean the intended patch. This first implementation needs one connected,
   orientable, manifold **open** surface. Remove floating islands, smooth noisy
   areas or crop the scan before thickening.
3. Set **Thickness · mm** (0.1–20 mm; default 5 mm).
4. Choose **Behind surface**, **In front**, or **Both sides**. Directions follow
   the triangle normals, which may face differently between scans. Both sides
   means half the requested thickness on each side, not twice the thickness.
5. Choose the detail level and press **Preview**. Orbit the preview to
   inspect both skins and the stitched boundary walls. No scan files change.
6. Enable **Also create CAD STEP** if wanted, then choose **Save shell**.
   The first save creates an editing copy automatically. Use **Export** to download
   the cutting-shell STL or CAD STEP. **Inspect shell**, or
   **View → Display → Cutting shell**, returns to the saved result.

Changing thickness, direction or detail discards the old preview. Cancel leaves
the scan untouched. Changing the selected scan or source mesh invalidates previews.

One-sided operations retain one reference skin at its existing position and offset
the other along averaged vertex normals. With **Full source detail**, the retained
skin matches the source geometry after exact duplicate/unused vertex cleanup.
**Both sides** moves both skins and therefore changes the contact surface.

All open boundary edges get connecting walls, including hole boundaries. The
operation gives the surface a backing skin; it does not fill the whole space
behind the object or fill holes in the measured skin. It does not scale the scan.
Normal offsets are nominal vertex displacements: thickness measured along other
directions or through a sharp bend can differ from the requested value.

## CAD detail and dimensional accuracy

Dense scans can make CAD solids unwieldy. The default **CAD** option reduces the
reference to up to 5,000 source triangles before thickening. Fine CAD uses up to
10,000; Coarse CAD up to 1,000. **Full source detail** skips reduction.

Reduction approximates the scanned skin. The preview reports the 95th percentile
and maximum distance from deterministic, bidirectional vertex sampling between
the original and reduced surfaces, using at most 20,000 vertices per direction.
This is a sampled deviation report, not a certified Hausdorff bound or a scanner
accuracy claim; it can miss small/interior features. Choose enough detail and
check critical dimensions against the original scan.

The shell uses two copies of the reference surface plus its boundary walls.
Consequently its triangle count exceeds twice the reference count. Full-detail
processing is limited to 500,000 reference triangles; source reduction accepts up
to three million source triangles. STEP conversion is limited to 30,000 resulting
shell triangles. Choose a CAD detail level for larger scans.

## STEP and STL

**Cutting solid · STEP (mm)** uses optional FreeCAD Python libraries on the host.
This machine has them installed. The export constructs a faceted BRep, checks
closure, validity and positive volume, exports STEP, then reimports it to check
that the solid and volume survived. FreeCAD runs headlessly in a separate worker;
the browser and phone do not need a CAD installation. Without those libraries,
the closed STL workflow remains available. A failed requested STEP conversion
fails the save transaction; the existing scan/shell remains unchanged.

The STEP has planar faces following the shell triangles. It is a CAD cutting
solid, not fitted smooth NURBS geometry or recovered parametric design history.
In Fusion, import the STEP, position it against your designed body, then use
**Solid → Modify → Combine → Cut** with the imported shell as the tool body.
Enable **Keep Tools** when you want to retain it. See Autodesk's
[Combine solid bodies](https://help.autodesk.com/cloudhelp/ENU/Fusion-Model/files/SLD-COMBINE.htm).
Complex faceted solids may still make downstream CAD Booleans slow or fail.

**Cutting shell · STL (mm)** is a closed triangle mesh in millimetres, on every
host with the scanning dependencies. Fusion needs conversion to a solid before
using it in solid-body Combine, or a separate mesh-body Boolean workflow; see
[Convert Mesh](https://help.autodesk.com/cloudhelp/ENU/Fusion-Mesh/files/MESH-CONVERT-TO-SOLID.htm).
FreeCAD also supports [mesh-to-shape conversion](https://github.com/FreeCAD/FreeCAD-documentation/blob/main/wiki/Part_ShapeFromMesh.md).
The regular surface/printable STL downloads remain separate from the cutting shell.

## History and invalidation

Saving writes `thickened.ply` (metres), `thickened.stl` (millimetres), optional
`thickened.step` (millimetres), and `thickened.json` with settings, source hash,
closure/volume, detail/deviation and CAD validation results. It also records the
report in session metadata. Saving again replaces that derived shell on the
editing copy. **Undo/Redo** restores its geometry and exports alongside other edits.

Changing source geometry—such as deletion, smoothing, island removal, frame
rebuilds or mesh regeneration—retires the derived shell. Regenerate/repreview it
from the changed surface. Downloads verify both selected scan and shell identity,
and reject an export whose source surface has changed. Naming regions does not
change geometry or retire the shell.

## Failure cases and validation

The tool rejects disconnected/non-manifold/closed source surfaces, degenerate
triangles and self-intersections. Tight concavities, small radii and noisy normals
can make even a 5 mm offset fold into itself. Try the other direction, lower
thickness, lower CAD detail or clean/crop the patch. The tool also validates the
float32 geometry that will actually be exported. It rejects a known-invalid
result rather than saving it as a closed cutting tool.

A closed scan already encloses a volume; crop an open patch for this shell tool.
Multiple isolated patches and hollowing an already closed object are not handled
in this first implementation. No clearance/fit allowance is added beyond the
chosen thickness operation.

Checks cover known thickness/volume and both-sided placement, boundary walls,
invalid offsets, originals and source preservation, export retirement, stale/busy
and paired-access guards, Undo/Redo, actual STEP round-trip and a FreeCAD Boolean
cut against a test block. Synthetic browser tests cover curved-surface preview,
cancellation/settings changes, automatic copy, saved inspection, downloads and
laptop/phone layouts. These do not establish dimensional accuracy or CAD Boolean
success for every real scan.
