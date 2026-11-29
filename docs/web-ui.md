# Browser workspace tour

The scanner stays connected to the Linux host. A browser on the host, phone,
tablet or another computer controls the same capture session. Processing and
files stay on the host; the browser receives previews and sends commands.

These screenshots show the current interface in an isolated **demo session**,
with no scanner attached. Empty previews and disabled capture controls are
expected. They illustrate layout and navigation, not a completed scan or measured
performance. The QR example contains documentation-only credentials and address.

## Desktop capture workspace

![1920×1080 desktop workspace in demo mode](images/web-workspace.png)

The workspace uses the available screen up to 1920 pixels wide. On desktop,
the capture view fits the viewport height, with longer tool lists scrolling
inside the right panel. Smaller laptops use a more compact layout.

- **Left:** Depth with distance guidance, followed by Colour and IR. Their live image areas use 16:9 frames.
- **Centre:** Captured scan points, followed by capture, tracking and geometry status.
  Tap Depth or Colour on the left to select the subject.
- **Right:** Four tool tabs, with the current phase, processing FPS/time when
  available, and capture actions beneath the tabs.

There is no top branding banner, footer banner, separate performance card or
second host-message panel. The scan views take priority.

## Tools grouped by task

| Tab | Controls | When to use it |
| --- | --- | --- |
| **Scan** | Subject, point spacing, base removal, meshing/raw/countdown options, continue latest scan, separate piece | Prepare a take and choose how it is saved |
| **Camera** | Depth range, IR exposure and device controls, tracking options, retry connection | Adjust the sensor or recover its connection |
| **Files** | Scan Library, return to live and raw capture tools | Find and open results, organise versions and manage recordings |
| **Host** | Connection state, phone pairing, guarded host restart, collapsed messages | Connect another browser or inspect host problems |

Start/stop, pause/resume, cancel and current status remain outside the tab panels,
so they stay visible whichever tool tab is selected. Switching tabs does not
pause, restart or otherwise alter a scan. Controls remain disabled whenever the
scanner or current capture state does not permit that action.

Use Left/Right arrows while a tab has keyboard focus to move between tabs. Home
selects Scan; End selects Host. Only the selected tab's panel is shown.

<details>
<summary>Camera tab screenshot</summary>

<img src="images/web-camera-tools.png" width="320" alt="Camera tab with depth range, IR controls and collapsed tracking options, in demo mode">

The empty range list and disabled hardware controls here reflect demo mode.
Connected hardware supplies the available controls and ranges.

</details>

## Pair a phone with a QR code

1. Put the phone and host on the same trusted network.
2. On the host browser, open **Host → Connect a phone**.
3. Scan the QR code with the phone camera and open its link. The link includes
   the access token, so the browser pairs automatically.
4. If several network addresses appear, use a code whose address the phone can
   reach. The pairing link and manual access code remain available as alternatives.

<img src="images/web-phone-pairing.png" width="420" alt="Phone pairing dialog with a QR code, example pairing link and example access code">

*Documentation example only: this code does not connect to a live scanner host.*

The QR image is generated locally by the bundled library. It does not send the
pairing link to an external QR service or require internet access to generate it.
Treat real QR codes like the pairing links: anyone with them can pair with that
host. Manual host starts generate new credentials; an in-app restart preserves
pairing for reconnecting browsers. Closing the dialog clears its displayed codes.

If no LAN address is found, the dialog explains this instead of displaying an
unusable code. Check the host network and listen address. See
[connection troubleshooting](troubleshooting.md#phone-cannot-connect-or-asks-for-pairing-again).

## Distance and paused coverage

The distance gauge stays beneath **Depth** in the left column.
The optimal band is guidance; a grey **Last** marker is an aged
reading, not current depth. See [distance and coverage](user-guide.md#read-distance-and-coverage)
for the coverage colours and limitations.

Live coverage raycasts the accumulated GPU volume after fusion, across the whole
camera view rather than the tracker's cropped matching area. It updates up to
four times per second independently of the faster tracking loop. Publication does
not require a matching raw depth buffer or a new Depth preview, so a held or
delayed depth preview cannot freeze an otherwise advancing coverage image.
Captured surfaces progress from yellow (few observations), through blue, to
green (enough observations for the coverage threshold). Colour comes from the
captured volume's observation weights, rather than surface angle. Current sensor-only
pixels are hidden. Every captured coverage sample is shown in a 1280×800 image
for the scanner's native coverage map, rather than thinning samples into a small
preview. The same finish applies during live capture and paused
rotation; it is a projection of the captured volume, not a separate live-cloud
viewer or an overall completion percentage.
Coverage classification and observation strength are generated together in one
GPU pass/readback, keeping the same colours without a second preview calculation.

When starting a new take, the host prepares GPU tracking before accepting frames.
If preparation takes longer than the countdown, the status shows **Preparing
tracking** until it is ready. Cancelling at this stage releases the prepared
tracker without recording a take. This avoids a GPU startup gap between the
first captured frames; it does not guarantee recovery from later tracking loss.

**Pause & inspect** enables inspection in the central captured-scan pane. Drag it to turn
the coverage camera, and use scroll/pinch or its buttons to zoom. This uses the
existing GPU coverage classifications rendered on the host. It does not open a
separate live point-cloud viewer. **Resume** restores the live scan camera in the
same central pane. Camera inspection does not change the scan's tracking pose.

## Phone layout

On narrow screens, the main camera view comes first, followed by the tabbed
controls and then the auxiliary previews. The page scrolls vertically; tool lists
can also scroll inside their panel. The same tabs, pairing session and capture
controls are used, with no phone app or scanner driver required.

<details>
<summary>390-pixel-wide phone screenshot</summary>

<img src="images/web-mobile.png" width="300" alt="Full phone page showing Depth and distance, tabbed controls, then Coverage, Colour and IR previews in demo mode">

</details>

## Saved-scan alignment

**Files → Open Scan Library → Open scan → Align** opens the two-scan alignment tools inside the saved workspace.
It offers coloured overlays, corresponding-point fitting, numeric move/rotate
nudges and transform undo/redo. The opened scan loads as the blue reference;
choosing a second scan loads its amber preview automatically. **Move scan** and
**Rotate scan** let you drag the amber scan directly; **Orbit view** moves the
camera. Each completed drag is one undo step, and Escape cancels an active drag.
**Save aligned copy** creates a new full session;
the originals are preserved. The [saved-result workspace](saved-workspace.md) handles the result with View,
Align, Cleanup, Mesh and Export tabs. Edits create a copy automatically, and
lasso/crop processing has persistent undo/redo.
See the [alignment guide](alignment.md) for current restrictions and validation status.

After rough placement, **Refine alignment** proposes a local surface fit. Select
an optional overlap box to exclude unwanted geometry, review the sampled fit
report, and Undo to recover the manual placement if needed.

![Align tab with direct scan manipulation controls](images/saved-alignment.png)

*Synthetic saved sessions; the blue reference stays fixed while the amber scan is adjusted.*

For installation and a complete capture walkthrough, use the [user guide](user-guide.md).

## Scan Library

**Files → Open Scan Library** opens the full-page thumbnail library. Search and
filter scans, rename display titles, inspect related versions/storage or move a
scan to reversible Bin. Open a card for all existing saved-workspace tools.
The library uses the same paired LAN session and adapts to phone width. See the
[library guide](scan-library.md), including why Bin retains files and storage.

![Scan Library with synthetic scan families](images/scan-library.png)

## Surface STL export

The STL download in **Export** uses the saved printable STL when available,
otherwise the current surface is exported in millimetres. No external application
links are shown. See [STL export](cad-handoff.md).

## Accepted frame repair

**Frames** opens the timeline and section-repair workspace. Inspect sampled
keyframe contributions, exclude/include ranges, or align a selected section
against retained frames with the existing mouse/landmark controls. Rebuilds and
Undo/Redo run through editing-copy history. See [frame editor](frame-editor.md).


Saved scans provide brush painting with erasing, geometric plane/box/cylinder
cuts, reusable named regions and local mesh smoothing in **Cleanup**. Advanced
tools are grouped in expandable sections. See [local cleanup](local-cleanup.md)
for the editing-copy workflow and mesh/export limitations.

**Mesh → Thicken surface** creates a previewable 5 mm cutting shell. Its separate
STL and optional faceted STEP downloads appear in Export; see
[cutting shells](cutting-shell.md).

**Cleanup → Fit CAD surface to selection** opens **Mesh → Fit CAD surface** with
the selected brush/lasso region. Plane/B-spline preview, sampled error colours,
optional smooth thickening, saved-setting editing and STEP export share the
saved workspace; see [surface fitting](surface-fitting.md).


## CAD-style saved controls

The saved workspace uses labelled icon palettes, one active tool inspector and a
fixed Preview/Apply/Save/Cancel area. Available exports and the separate-copy
command live in Export. See the [saved control panel guide](saved-controls.md).
