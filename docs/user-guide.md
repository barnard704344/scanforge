# Using this fork

This guide describes the browser build in this repository. For installation and
licensing, start with the [README](../README.md).

## Host setup

Connect the Ferret Pro to a USB 3 port on the Linux host. The host needs access to
its video devices and, for direct USB depth and IMU access, the supplied udev rule.
Device node numbers can change; discovery is by USB interface rather than a fixed
`/dev/video0` path.

Run setup commands from the cloned repository, not from `~`. Use `cd ~/scanforge`
for the default clone location, or `cd` to your existing checkout if installed
elsewhere. Follow the [USB rule installation steps](../README.md#install-and-launch)
there; `udev/70-tribuutscan.rules` is relative to the checkout. If copying the rule
fails with `cannot stat`, change to the correct directory and retry the copy
before reloading rules.

Create the scanning environment with `uv sync --all-extras`. The package's base
dependency is NumPy; the scanning extra adds Open3D and OpenCV, and the GPU extra
adds wgpu on supported Python versions. The legacy desktop UI additionally needs
Tkinter. No scanner driver is installed on a phone or remote browser.

Without uv, an alternative environment setup is:

```sh
python3 -m venv .venv
.venv/bin/pip install -e ".[scan,gpu,mesh-tools]"
.venv/bin/python -m tribuutscan.webapp
```

Use one checkout and one host process for the scanner. Its lock prevents competing
instances within that checkout; separate checkouts can still contend for the USB
device. Starting the launcher again normally reopens the existing host's browser.

## Launch options

Run these from the checkout:

```sh
./scanforge.sh                        # browser and host
./scanforge.sh --no-browser           # host only
./scanforge.sh --host 127.0.0.1        # local access only
./scanforge.sh --port 8877            # alternative port
./scanforge.sh --force-cpu            # CPU tracking/meshing paths
./scanforge.sh --demo                 # UI preview without scanner capture
.venv/bin/python -m tribuutscan.webapp --help
```

The launcher calls system Python. Running `.venv/bin/python -m tribuutscan.webapp`
accepts the same options and uses the environment explicitly.

## Updating a local installation

Git contains the application source, browser assets, regression checks, dependency
lockfile and documentation. Each scanner host runs its own checkout locally.
Close its running host before updating, then run these commands in that checkout:

```sh
git pull --ff-only
uv sync --all-extras
python3 tools/install-shortcuts.py
```

For an existing checkout from before the ScanForge rename, update its remote once:
`git remote set-url origin https://github.com/barnard704344/scanforge.git`.
The checkout folder can keep its current name. Run the shortcut installer after
pulling to replace this checkout's former triBUUTSCAN desktop/menu entries with
ScanForge entries that launch `scanforge.sh` locally.

Without uv, replace the sync command with
`.venv/bin/python -m pip install -e '.[scan,gpu,mesh-tools]'` in the existing
environment. The lockfile is used by uv; pip resolves the declared requirements.

Launch **ScanForge** from the application menu or desktop. The shortcuts start
this machine's application and open its local browser interface. They do not
connect to another scanner PC. The installer resolves the local checkout path;
rerun it after moving the checkout. Use `--no-desktop` for a menu entry only.
Some desktops require **Allow Launching** on first use. No administrator access
or Git hook is needed. Existing host USB rules still apply; install those rules
on a new scanner host using the README. Optional OpenGR is built separately with
`bash tools/build-opengr.sh` on each host; Git does not distribute its binary.

Raw recordings, scans, generated meshes, virtual environments and build outputs
remain local and ignored by Git. Pulling code does not transfer scans. Keep their
referenced source recordings together when copying scan sessions between hosts.

## Connect another device

1. Keep the scanner connected to the host, and connect both devices to the same
   trusted network.
2. Open the **Host** tab in the right column and choose **Connect a phone**.
3. Scan the displayed QR code with the phone camera and open its link to pair
   automatically. If several addresses appear, use one reachable from the phone.
   You can also open a pairing link manually, or open the host's LAN address and
   enter the access code. Use the host's address, not `localhost`, on a phone.
4. Allow the selected TCP port through the host firewall for the local network.

QR codes are generated locally; the pairing link is not sent to a QR service.
Keep QR codes and pairing links private. A manual host start generates new
credentials. An in-app restart preserves pairing so existing browsers can reconnect. The camera,
GPU and files stay on the host; downloads are saved by the device running the browser.

The service uses plain HTTP. For access outside the LAN, use a VPN or an
authenticated HTTPS reverse proxy. If using a proxy, preserve the request Host
and Origin relationship used by the command gateway.

## Workspace and tools

See the [illustrated web UI tour](web-ui.md) for desktop, camera tools, QR pairing
and phone screenshots.

The desktop workspace fills the available screen up to 1920 pixels wide. Depth
and its distance gauge, Colour and IR stay on the left; captured scan points stay
in the centre. On desktop, longer tool
lists scroll inside the right panel so they do not push the scan views off screen.
Phones use a stacked layout.

| Tab | Tools |
| --- | --- |
| Scan | Subject, spacing, capture options, continuation and separate pieces |
| Camera | Depth range, exposure, hardware controls, IMU and markers |
| Files | Open the Scan Library, return to live capture and manage raw recordings |
| Host | Connection, phone QR pairing, restart and host messages |

Start/stop, pause/resume, cancel and current status remain visible above the tab
contents. Changing tabs does not stop capture. Keyboard users can move between
tabs with Left/Right arrows, Home and End.

The **Host** tab contains the single collapsed **Messages from the host** log.
Performance appears beside the current phase above the capture buttons rather
than occupying a separate panel. The top banner and bottom branding footer have
been removed to leave more space for the scan views.

## Capture a head or object

1. Select the correct **Subject** before starting. **Head / free object** skips
   support-plane removal. **Object on a table** retains support-plane detection.
   A broad part of a head can be incorrectly removed in table mode.
2. Select a range, then bring the subject into reliable live Depth. Close range's
   guidance target is 18–30 cm; long range's is 30–50 cm. These are working guidance
   bands, not a calibration guarantee or a claim that every surface gives depth.
3. Pick the subject in Depth or Colour if automatic selection is wrong. Reset aim
   clears that selection.
4. Choose spacing: Detail 0.25 mm, Fine 0.5 mm, Medium 1 mm or Coarse 2 mm. Detail
   retains every depth pixel for point merging and uses 0.25 mm voxels when making
   the saved mesh; GPU tracking keeps its normal sampling and volume resolution.
   It needs more host memory and processing for the output. Spacing is a sampling
   choice, not the scanner's measurement accuracy or a way to recover absent depth.
5. Choose **Keep raw frames** if replay and diagnosis will be needed. Enable or
   disable automatic meshing according to the time available after capture.
6. Start the scan, allow GPU preparation to finish, and move with overlap between
   views. Watch **Tracking** and **Geometry**, as well as the images.

The subject choice persists across host restarts and reconnects. **Continue latest
saved scan** uses that take's saved subject mode and checks its camera/range; use a
new take when deliberately changing subject mode.

## Read distance and coverage

The distance gauge stays below Depth. It uses current picked/tracked-object depth
where reliable, with a centre reading as fallback. A grey **Last** marker is an
aged historical reading. It is not current distance or evidence of good tracking.
The gauge also checks the object's depth spread: a good median distance can hide
parts extending beyond the range. Follow near/far-limit advice before starting.

For round reflective markers, the host refines centres at full image resolution
and checks their colour even on packed live frames. Moderate camera colour casts
are allowed. A marker on curved material can use a consistent centre depth when
its outer depth ring is not planar. Missing or discontinuous dot depth is rejected.
During tracking loss, the status reports how many visible markers have usable
depth; visibility in Colour alone does not provide a 3D tracking reference.

| Coverage appearance | Meaning |
| --- | --- |
| Yellow points | Captured surface with few observations; another pass may help |
| Blue points | Captured surface with intermediate observation strength |
| Green points | Captured surface with sufficient observations under the coverage threshold |
| Empty/background | No captured surface drawn in this view; this does not prove a hole in the whole object |

The live and paused coverage views use brighter yellow, blue and green samples
from the captured GPU volume. Each measured sample fills its own display cell
using sharp nearest-neighbour scaling; unknown and sensor-only cells stay blank.
This changes visibility, not observation thresholds or the captured geometry.
Depth remains the place to see what the sensor currently measures.

The live Colour preview lifts midtones and applies mild saturation and sharpening
before drawing marker rings and the target outline. This is a display adjustment:
raw recordings, tracking features and exported texture colours retain the camera
data. Camera brightness and IR exposure controls still adjust acquisition.
Preview streams refresh independently and skip unchanged images. Hosts with
Pillow encode live previews as JPEG; hosts without it use PNG.

Percentages concern classified cells in the visible object, not the whole subject.
Neither a high percentage nor a high camera FPS proves that a scan is complete.
The captured-surface preview and movable coverage camera require GPU tracking;
CPU capture/tracking does not provide the same volume-classification display.

If tracking is lost, the flat coverage map can still refresh from the last tracked
pose while geometry remains on hold. Return to an already scanned area with clear
depth, overlap and recognisable shape/texture. The scanner attempts recovery
automatically. **Confirming recovered position** holds geometry while subsequent
frames check the candidate. Keep overlap until it locks; recovery is reported only
after confirmation. The **Last tracked view** provides a reference when available.
See [tracking recovery](tracking-recovery.md) for behaviour and a scanner trial.

## Pause and inspect

After **Pause & inspect** finishes draining accepted frames, the central captured
scan can be inspected. Drag it to turn its camera around the
captured subject. Scroll, pinch or use +/− to zoom; **Reset view** returns to the
starting coverage camera. The existing volume classifications are rendered on the
host and returned as images. There is no replacement point-cloud viewport.

**Resume** cancels pending inspection requests and restores the live coverage
camera in the same central pane. Inspection changes do not change the scan's
tracking pose. Keep overlap with the last tracked view when resuming.

## Finish, cancel or continue

- **Stop & Save** saves the take, then optimises it. If **Mesh after Stop** is enabled,
  it also fuses and meshes the saved frames. Wait for completion before restarting.
- **Cancel take** asks you to confirm permanent deletion of the current take and
  its raw recordings. This cannot be undone. Earlier saved scans remain,
  including the source of a continued scan. Cancellation waits for recording and
  scan resources to close before deleting files. If cleanup fails, Messages
  identifies the error and the location of any remaining take files.
  Refresh an older open browser page to load the deletion confirmation; the host
  refuses cancellation requests from clients that have not acknowledged it.
- **Continue latest saved scan** needs the take's supporting session/recording data,
  compatible calibration and the original range. It must locate itself again.
- **Start separate piece** is for deliberately disconnected areas that cannot
  overlap the current piece. Pieces are not guaranteed to join successfully.

Closing a browser does not stop capture. **Restart scanner host** reloads Python
changes only after scan, recording and processing work has finished. A browser
refresh reloads HTML/CSS/JavaScript; it does not reload the host's Python code.

## Inspect and export saved results

To combine two saved free-object scans, use **Files → Open Scan Library → Open scan → Align**. See the
[alignment guide](alignment.md) for direct dragging, optional matching points, undo/redo and
saving a separate full session. This first stage has explicit input restrictions;
the saved-result workspace provides lasso cleanup after alignment.

In **Files → Open Scan Library**, find a scan by thumbnail, name, date or related
version, then choose **Open scan**. The result viewer opens in the current tab
after the host accepts the selection. See the [library guide](scan-library.md)
for display names, grouping, storage details and safe bin/restore.
Use **← Capture** there to return to capture.
The saved-result workspace groups **View**, **Frames**, **Align**, **Cleanup**, **Mesh** and
**Export** tools. See the [saved-workspace guide](saved-workspace.md) for safe
editing copies, lasso deletion, undo/redo, cropping and PLY/STL downloads.
The opened scan becomes the reference automatically in Align; selecting a second
scan loads it without an extra load step. Move/rotate tools adjust that second
scan; Orbit view moves the inspection camera. Processing and downloads belong to
this saved workspace, rather than extra links in Files.

It is distinct from the live capture workspace. Keep scans and their source
recordings together, preserving relative paths when moving them to another machine.

For file contents, units and calibration, see the
[technical reference](technical-reference.md). For benchmark and recovery work
that is not fully validated, see [build status](build-status.md).

**Export** downloads an existing STL or converts the current surface to
[millimetre STL](cad-handoff.md). Generate a surface first.
