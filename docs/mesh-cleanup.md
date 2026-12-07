# Floating mesh islands

Surface generation retains small observed components rather than automatically
discarding everything below 1% of the largest surface. This keeps detached tabs
and other possible details available for review. Fragments smaller than one voxel
cell in area are rejected and counted in the mesh report; the cutoff does not grow
with the part. Use Preview below to remove
pieces deliberately; small size alone does not identify noise.

Open a saved scan and generate its surface in **Mesh**. In **Cleanup → Islands**, enter a minimum component size in triangles, then press
**Preview**. The default is 1,000 triangles.

![Preview of two small floating islands beside a synthetic sphere](images/mesh-islands-preview.png)

Components smaller than the threshold are marked pink; the largest component is
always retained, even below that threshold. Components are connected through
shared triangle edges. Surfaces that merely lie close together are not joined by
this operation. The reported counts describe topology, not a judgement of which
part is the intended subject.

## Preview, inspect and apply

Orbit the mesh and inspect the pink regions. Detached components can be intentional
parts, thin features or incomplete surfaces. Increase/decrease the threshold and
preview again to change the selection. A new threshold cancels the old preview.

**Cancel** restores the original local display without saving anything.
Leaving Cleanup, changing the scan/mesh, drawing a lasso or starting another edit
also clears the preview. A preview with no selected triangles cannot be applied.

**Remove** saves the removal. An original scan first gets an automatic
editing copy; subsequent mesh edits use that copy's existing history. **Undo**
restores the previous surface and exports, and **Redo** reapplies the edit. The
usual editing-history limit applies. Source scans remain unchanged.

## What changes

Only the saved surface mesh is filtered. Vertex colour and other saved vertex
attributes are preserved; unused vertices are removed and face indices remapped.
The point cloud, fused point sums, source recordings, poses and lasso/crop rules
remain unchanged. Session metadata records the mesh cleanup summary.

Previous printable STL and coloured-solid exports are retired because they can
still contain the removed islands. **Export → Surface mesh · STL (mm)** downloads
the cleaned surface directly. This does not close holes or create a printable
solid. Regenerating a mesh from the source points/recordings replaces the manual
mesh cleanup and may bring islands back. Undo is the way to recover the previous
mesh and its exports.

## Processing and safeguards

Analysis runs in a separate host process, with a preview mask fetched once rather
than included in regular status polling. Applying rechecks the mesh content hash
and rejects a changed surface. Capture/recording/processing must be idle, and the
normal paired-browser and stale-selection guards apply. Standalone inspection
without the host's editing service does not offer these operations.

Automated and synthetic browser checks cover disconnected components, largest-part
protection, preview cancellation, automatic copying, colour/source preservation,
stale/busy guards and persistent Undo/Redo. They do not establish the right
threshold for every real scan or a performance guarantee on very large meshes.

## Scanned surface, printable solid and MeshLab tools

**Mesh → Build mesh → Generate surface** fuses the recorded depth into the measured
surface without automatically closing missing geometry. Its STL remains open where
capture is missing. **Make solid** runs closing on the existing surface; it does not
repeat raw-frame fusion and does not overwrite the scanned surface. The resulting
solid is displayed separately and the printable STL is updated. Closing remains a
reconstruction of missing geometry, not recovered measurements.

If an offline GPU volume fills, surface generation now replays on the CPU at the
same spacing before exporting. This can take longer and use more system memory;
the log and `mesh.json` record the retry. Regenerate older capacity-limited meshes
to benefit. See [scan quality](scan-quality.md) for the current investigation and
the difference between voxel spacing, captured detail and accuracy.

**Mesh → Inspect / repair** provides three source-bound operations:

- **Inspect boundaries and defects:** orange open edges and red non-manifold
  connections, plus component and defect counts. Magenta identifies prior repair
  triangles while their provenance still matches the surface. This is a topology
  inspection; it does not certify self-intersection freedom or measurement accuracy.
- **Repair small holes:** choose a maximum hole size in millimetres. Only closed
  boundary loops under the conservative size limit qualify; the largest boundary
  stays protected. Measured vertices and original faces stay fixed. Previewed new
  triangles are marked magenta. Intentional small holes may qualify, so inspect
  before Apply. Incomplete/branched boundaries are skipped. This does not recreate
  a missing circular wall or sharpen an unobserved lip.
- **Simplify:** choose target triangles and maximum sampled deviation in millimetres.
  Boundary, normal and topology preservation are enabled. The proposal is rejected
  if sampled distance exceeds the limit or the original boundaries move beyond
  numerical tolerance. Checks include vertices and face centroids in both directions,
  plus all original boundary vertices. Sampling is not a guarantee for every point.

Preview is read-only. Apply creates/reuses the editing copy and commits the exact
preview, with Undo/Redo. A changed source, replaced preview or mismatched job is
rejected. Repair/reduction retire dependent printable/shell exports; they create a
surface STL, and Make solid can build a new printable result. Source points and
recordings are unchanged. Leaving the inspector or changing its settings clears
its preview. The quality display always refers to the scanned surface.

Install with `pip install -e '.[scan,gpu,mesh-tools]'` or `uv sync --all-extras`.
PyMeshLab 2025.7.post1 is pinned and loaded in workers; the scanner remains usable
without the optional dependency, and missing-backend errors are reported. See
[third-party notices](../third_party/NOTICES.txt) for the GPL-licensed dependency.
RIMLS reconstruction is still an experiment and is not a production option.
