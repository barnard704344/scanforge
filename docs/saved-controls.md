# Saved-workspace control panel

The right-hand panel works as a CAD tool palette: choose a workflow tab, choose a
labelled icon tool, adjust that tool's properties, then use the fixed action bar.
Only one tool's properties are shown. There are no stacked disclosure arrows or
several unrelated save sections open together.

![Cut tool properties and fixed task actions on synthetic geometry](images/saved-control-panel.png)

## Layout

- **Workflow tabs:** View, Frames, Align, Cleanup, Mesh and Export, with icons and
  text labels. Frames and Align retain their dedicated embedded workspaces.
- **Undo / Redo:** always at the top of the regular saved-model panel.
- **Tool palette:** labelled icons for the current workflow. The selected tool is
  highlighted. Hover/focus exposes a short description.
- **Properties:** one active tool's inputs and report in the scrollable centre.
- **Task actions:** Preview, Apply/Delete/Save and Cancel/Clear in one fixed bottom
  area. Long settings do not push the action buttons out of view on laptops.
- **Status:** progress, completion and errors below the action area.

Native lists remain for actual property choices such as axis, surface type and
thickness direction. Expand/collapse section arrows have been removed.

## Tools

| Workflow | Tool | Action |
| --- | --- | --- |
| View | Display / Scan info | Appearance, standard views or saved statistics |
| Cleanup | Brush | Click to start painting; set radius, then Finish/Delete/Clear |
| Cleanup | Lasso | Click to draw through-model selection; Finish to orbit without clearing |
| Cleanup | Cut | Plane/box/cylinder properties, Preview then Delete |
| Cleanup | Crop / base | Open the crop box, Apply crop/Cancel; base controls in properties |
| Cleanup | Smooth | Select a region, Preview it on the mesh, then Apply |
| Cleanup | Islands | Preview disconnected components, then Remove/Cancel |
| Cleanup | Regions | Store, recall or remove named selection definitions |
| Cleanup | Restore | Restore all geometric deletion regions |
| Mesh | Build mesh | Generate the surface |
| Mesh | Fit CAD | Fit a plane/B-spline; Preview, Save fit or Cancel |
| Mesh | Thicken | Preview and save a separate cutting shell |
| Mesh | Rebuild | Choose point spacing; Rebuild points or Optimise poses |

Switching away from brush/lasso finishes interaction so the camera can orbit;
completed selections remain available within Cleanup, including for smoothing or
named-region storage. Starting a new selection still replaces the old selection.
Leaving crop, island, fitting or thickness inspection cancels that tool's temporary
preview. Nothing is committed merely by choosing another tool.

A selected region offers **Fit CAD** and **Store region** shortcuts above the task
buttons. Fit CAD carries the region into Mesh and opens the fitting properties.
Saved fit/shell inspection commands appear in a compact **Saved result** area
only when a corresponding result exists.

## Saving and export

The active tool's Save/Apply/Delete commits its existing edit operation through
the same automatic editing-copy and Undo/Redo workflow. This layout does not
introduce a second save state or change scan geometry algorithms.

**Export** groups available downloads under Scan geometry, CAD & cutting tools,
and Image. Files which have not been generated are hidden. PLY uses metres;
STL/STEP use millimetres. **Save separate copy** is in Export's Scan copy section,
not in the document header. Tool edits already save to their editing copy; the
separate-copy command is for making another version.

## Keyboard and small screens

Workflow tabs retain Left/Right, Home and End navigation. Within a tool palette,
arrow keys move focus across tools; Enter/Space activates the focused button.
Buttons retain text labels and visible focus indicators alongside icons.

On phones the panel moves below the viewport and the task actions stay sticky
while settings scroll. The same preview/save/cancel semantics apply. Laptop
validation includes 1366×768 as well as 1920×1080; phone checks use 390×844.

Browser checks cover all 14 inspectors, original command handlers, selection
preservation and orbit, cut/delete/Undo, fitted STEP/thickness workflows, nested
Frames/Align visibility, available-export filtering and responsive action layout.
