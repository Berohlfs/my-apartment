# my-apartment
My apartment's 3D models using FreeCAD and Claude.

## How the model is versioned

The source of truth is [`model/build.py`](model/build.py), which builds the
whole model from the measurements in [`measurements.md`](measurements.md) and
saves it as `3d-model.FCStd`. That file is a build output and is not committed,
so run a build after cloning to get it.

- Change the model by editing `model/build.py`, then rebuild. Edits made by
  hand in the FreeCAD window are overwritten on the next build.
- Every size lives in the `Dimensions` spreadsheet inside the model, filled from
  the `DIMENSIONS` list in the script.

## Building

Requires FreeCAD 1.1 or later.

From inside FreeCAD (keeps wall and floor colors), in the Python console:

```python
p = "/path/to/my-apartment/model/build.py"; exec(open(p).read(), {"__file__": p})
```

To look around from inside a room, run
[`model/views.py`](model/views.py) the same way, then e.g.
`show("living-room")`. Run `walk()` to move around smoothly by holding keys
(W/A/S/D, R/F up and down, Q/E to turn, Shift to go faster), even through
walls.

Headless, from the repo root (colors are a GUI setting, so they are not saved):

```bash
/Applications/FreeCAD.app/Contents/Resources/bin/freecadcmd model/build.py
```
