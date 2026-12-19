# CLAUDE.md

3D model of an apartment in FreeCAD, built from real measurements.

## Prerequisites

- FreeCAD 1.1+ at `/Applications/FreeCAD.app`
- FreeCAD MCP addon running inside FreeCAD (for building with the GUI open)

## Rules

- `model/build.py` is the source of truth. Change the model only by editing it.
  Never make lasting changes with the MCP's object tools or by hand: the next
  build wipes them.
- Measurements come from `measurements.md` only. The floor plan mock-up is a
  rough guide, never a source of sizes. Ask when a measurement is missing.
- Every size goes in the `DIMENSIONS` list (mm). Mark assumed values as assumed.
- NCBB sizes are measured between baseboards: build walls at that size plus a
  baseboard on each side (a derived row in `DIMENSIONS`). Distances to a wall
  are from the wall face.
- A new room is a new function in `build.py`, added to `build()`.
- Furniture is placeholder blocks (`living_room_furniture`), kept plain and
  quiet: only where things go. Its sizes are assumed and live in that function,
  not in `DIMENSIONS`. Check it doesn't clash with walls, baseboards or doors.
  The sofa is the exception: a real product, modelled after its photos as closely
  as possible, at its listed size. `SOFAS` holds the candidates; `SOFA` picks one.
- `3d-model.FCStd` is a build output and is gitignored. Don't commit it.

## Building

With FreeCAD open (keeps colors). FreeCAD can't read `~/Documents`, so copy the
script to a temp folder outside it (e.g. the session scratchpad), then run that
exact copy through MCP `execute_code`. Never retype the script into the call.

```python
src = open("<tmp>/build.py", "rb").read()
exec(compile(src, "model/build.py", "exec"),
     {"__file__": "<repo>/model/build.py", "__name__": "build"})
```

Headless (no colors): `/Applications/FreeCAD.app/Contents/Resources/bin/freecadcmd model/build.py`

After building, check the result with a screenshot and measure the openings
against `measurements.md`.

## Views

`model/views.py` moves the camera to eye-level views inside rooms (GUI only,
never touches the model). Run it the same way, then call
`show("living-room", image="<tmp>/view.png")` and read the image to check it.
MCP screenshot tools reset the camera, so use `image=` instead. Add a view per
new room.

`walk()` turns on keyboard walking in the 3D view (hold W/A/S/D to move, R/F
up/down, Q/E or arrows to turn, Up/Down to look, Shift to go faster); motion is
smooth, driven by a ~60 fps timer while keys are held. `walk(False)` turns it
off. To test it, use `PySide6.QtTest.QTest.keyPress`/`keyRelease` on the
view's `graphicsView()` (not `sendEvent`, which skips FreeCAD's shortcut
handling), and wait with a `QEventLoop` plus `QTimer.singleShot`, not
`QTest.qWait`, which only runs events every ~10 ms and fakes judder.
Walk mode also holds a minimum focal distance so zoom never stalls; test zoom
with the view's `zoomIn()` (synthetic wheel events are ignored).
