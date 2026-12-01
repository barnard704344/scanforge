# Tracking recovery

If tracking loses the subject, the app keeps the existing scan and tries to find
its place again. Return to a previously scanned area with clear depth, overlap,
texture, an edge or the same markers. Unseen surfaces cannot establish a match to
the saved model, and smooth/symmetric views can remain ambiguous.

## What happens automatically

- Still-scene GPU capture also uses Open3D hybrid RGB-D motion: a small image
  pyramid jointly fits registered brightness and measured depth against the last
  trusted frame, before projecting the subject region into the new view. Existing
  sparse colour matches can still supply the subsequent pose seed. The normal
  volume fit, marker agreement and motion checks decide whether anything is added.
  Dense motion is not a recovery method: it is skipped after loss, across an input
  gap, during provisional recovery, for an explicit new piece and when the object
  turns. Only trusted frames advance its reference. Missing depth/colour, a failed
  solve or non-rectified depth calibration leaves the existing tracker in charge.
  This assists continuous tracking; it does not guarantee an unambiguous pose on
  a plain or reflective surface.
- Still-object capture uses depth-verified colour motion on every frame to seed
  GPU pose estimation, before tracking fails. This helps preserve camera rotation
  around a smooth mug, where shape alone can slide while still reporting Locked.
  The live reader prepares whole-scene colour features beside tracking. If the
  object is found to be turning, features are restricted to the object instead;
  prepared whole-scene features are ignored. GPU free-object capture retains
  keyframe/retry extraction. Missing colour matches retain the existing motion
  prediction and shape checks, so plain or blurred views can still drift or lose
  tracking. Recovery acceptance and confirmation are unchanged.
- Automatic selection checks immediately beside a substantial central component
  for a body with more than four times its depth support at a comparable distance.
  This avoids starting on a detached mug handle when the body begins just beyond
  the central search circle. The extra search stays bounded around the measured
  component; it does not search across an otherwise empty view. Explicit clicks
  still select only the clicked component.
- For a new live take with automatic aiming, three or more markers with usable
  depth can seed the starting subject component. This prevents an aim on the
  background from building the first tracking model away from the marked part.
  Explicit target clicks retain precedence. The automatic-aim setting is stored
  with the raw recording so reprocessing uses the same startup choice.
- Local tracking and relocking try to recover near the last trusted view. Brief
  failures retain an immediate local retry; sustained GPU tracking loss shares
  its CPU relock work with the wider recovery budget.
- Recovery from a loss or input gap needs shape that constrains all motion
  directions, or at least three fitted marker correspondences. High overlap and
  a low fitting error alone are insufficient on a smooth or symmetric subject:
  a mug can fit at the wrong rotation and acquire a second handle. GPU local
  relocking uses this check too. Each confirmation solve must retain that support;
  weak confirmation rolls the candidate back before any new geometry is fused.
  Return to a scanned edge, handle, or marker pattern when a smooth wall remains
  ambiguous. Uninterrupted tracking retains its existing acceptance rules.
- On the GPU path, recovery rotates between available marker-pattern, local, object-feature,
  scene-feature and shape searches. At most one wide method is selected every
  0.2 seconds of acquisition time, rather than stacking all methods on each lost
  frame. No-timestamp inputs use a frame-count cadence. Individual methods retain
  their existing geometric, marker, overlap and reachability checks.
- The last-reference feature retry is immediate on the first failed frame.
  Sustained loss uses the scheduled reference-view searches, avoiding a full
  feature extraction and local CPU ICP on every rejected frame. In automatic
  aiming, usable marker surfaces can also select the recovery source when the
  stale pose projects the old subject region onto the background. This changes
  the candidate surface, not the pose acceptance or confirmation requirements.
- Marker-pattern recovery does not require a successful local tracking solve.
  At least three markers with usable depth must uniquely match a non-collinear
  pattern among the map's reliable markers: seen at least twice, with sightings
  agreeing to 1.5 mm RMS, and only the 24 most-seen. Stray detections and drifted
  duplicates are therefore never searched. Before the model check, the matched
  markers must agree with the stored pattern (1.5 mm RMS) and spread across the
  view (their widest triangle at least 15 mm high). The proposed pose must then
  fit the captured GPU model, retain at least three marker correspondences and
  agree with the independently matched pattern. Symmetric/ambiguous patterns are
  rejected. The normal two-frame confirmation applies before fusion resumes.
- Live takes build the relock model and shape-search features in the merge
  process after merges, at most once per second while tracking and at once when
  a loss starts. A lost frame uses the most recent models instead of fetching and
  rebuilding the whole cloud itself. Reprocessing a recording without the live
  worker keeps the synchronous, repeatable build. Live marker detection runs in
  the frame reader beside tracking.
- Coverage is skipped on a frame that is clearly more expensive than usual
  (over 45 ms and 1.5 times the running average, typically a recovery search) and
  drawn on a later one, never more than one second late. Ordinary frames keep the
  normal four-per-second rate. While the
  pose and volume are unchanged (lost, nothing fused), coverage reuses its last ray
  cast and redraws only the live frame's piece.
- On the GPU tracker, coverage is submitted on one frame and collected on the
  next, so that frame's own CPU work runs while the GPU casts the whole view. The
  live view is therefore one frame late; the first coverage of a piece is waited
  for. The tracking ray cast is likewise submitted before the frame's markers are
  located, and the solve uses it only when nothing has been fused since.
- Up to 16 confirmed object-feature views are retained in memory. Nearby views
  share a slot; a substantially richer feature set may replace it. Slow motion
  must move beyond an anchor's neighbourhood before creating a new one, so the
  reference cannot simply slide along with the camera. The bounded bank can still
  evict old views during a long scan. It is reset for a separate piece.
- A recovered pose is provisional, including local recovery, recovery after a
  long input gap and continuation of a saved scan. Two subsequent consecutive
  tracked frames must confirm it. The candidate and confirmation frames do not
  fuse into the live volume or merge into the point cloud.
- Failed tracking, missing depth, repeated/backwards timestamps or an input gap
  over 0.5 seconds during confirmation discard the candidate and restore the last
  trusted pose, scene, marker and reference state. Stopping/saving while a candidate
  is pending also discards it. Pending poses are excluded from saved frame poses.

The confirmation rule also applies to CPU tracking. The wider GPU recovery
methods and classified volume coverage are not available on the CPU path.
Normal locked tracking keeps its existing acceptance checks and fusion cadence.

## Reading the live status

**Lost** means geometry is on hold. **Confirming recovered position** means a
candidate is being checked: hold a steady, recognisable overlapping view. The
recovered indicator appears after confirmation, rather than at the first candidate.
Geometry can still remain steady because a view has not added new surface or the
point-cloud merge cadence has not selected another keyframe.

The existing model is retained throughout recovery. No automatic separate piece
is started. Use the explicit separate-piece action only when intended.

## Diagnostics and validation

Saved `session.json` records `recovery_searches`, `recovery_candidates`,
`recovery_confirmed`, `recovery_rejected` and `marker_refinds` when produced.
`marker_refinds` counts confirmed marker-pattern recoveries. Rejections include a
pending candidate discarded at stop/save. `track.csv` identifies rolled-back
frames as `taken back`; interrupted timestamps are recorded as
`confirmation interrupted`. The older `relocked`/`shape_refinds` counters retain
legacy attempt semantics and should not be read as confirmed-recovery counts.
Reference images/descriptors and the search scheduler are held in memory, not
added to a saved session as a new portable database.
`marker_seeds` counts global marker seeds by verdict (`ok`, `few`,
`no unique match`, `disagrees with pattern`, `too little spread`). Saved
`markers.json` adds each marker's sighting scatter (`scatter_mm`) and the indices
used for seeding (`reliable`). `coverage_reused` and `coverage_deferred` count
the coverage shortcuts above.

Automated checks cover pacing, reference diversity, GPU/CPU confirmation paths,
rollback, saved-pose exclusion, outward status and a real CPU solve on generated
depth with an injected loss. They do not establish improved success rates or FPS
on a physical scanner. For a scanner trial:

1. Scan a recognisable area, briefly point away, then return to the same area.
2. Briefly obscure depth, uncover it and hold an overlapping view through
   confirmation. Repeat with a pause/resume.
3. Try a new angle that retains overlap. Check that coverage grows after recovery
   and that the saved result has no doubled surface or pose jump.

Keep the recording and diagnostics for comparison. Head movement, missing depth,
symmetry and little overlap can still prevent reliable recovery. See
[build status](build-status.md) for remaining hardware/performance validation.

## Repair an accepted saved section

The saved workspace now has a [Frames editor](frame-editor.md) for inspecting
tracking statuses, excluding accepted ranges, rebuilding from retained views and
manually applying a rigid correction to a selected section. This is saved-data
repair with Undo/Redo, not live GPU rewind or automatic re-tracking of lost frames.
