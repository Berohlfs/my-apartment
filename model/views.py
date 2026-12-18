"""Eye-level camera views from inside each room. Only moves the camera.

Needs the FreeCAD GUI with the built model open. In the Python console:
    exec(open("<repo>/model/views.py").read())
    show("living-room")

Positions come from the model's Dimensions spreadsheet, so they follow
measurement changes. Coordinates match build.py: x = east, y = north, z = up, mm.
"""

import FreeCAD as App
import FreeCADGui as Gui
from pivy import coin

EYE_HEIGHT = 1600
FIELD_OF_VIEW = 1.2  # radians, about 70 degrees


def _dims():
    sheet = App.ActiveDocument.getObject("Dimensions")
    return lambda alias: getattr(sheet, alias).Value


def _views():
    d = _dims()
    W, L = d("LR_Width"), d("LR_Length")
    return {
        # From the hallway entry corner, facing the front door and window
        "living-room": ((400, 400, EYE_HEIGHT), (W, L, 1300)),
        # Just inside the front door, facing the hallway entry and first room door
        "living-room-from-door": ((W - 600, L - 400, EYE_HEIGHT), (0, 0, 1300)),
    }


def views():
    return sorted(_views())


def show(name, image=None):
    """Move the camera to the named view. Optionally save a screenshot to `image`."""
    position, target = _views()[name]
    view = Gui.ActiveDocument.ActiveView
    view.setCameraType("Perspective")
    cam = view.getCameraNode()
    cam.position.setValue(coin.SbVec3f(*position))
    cam.pointAt(coin.SbVec3f(*target), coin.SbVec3f(0, 0, 1))
    cam.heightAngle.setValue(FIELD_OF_VIEW)
    cam.focalDistance.setValue((App.Vector(*target) - App.Vector(*position)).Length)
    # FreeCAD only recalculates clipping on interactive redraws, which a
    # scripted camera move or an offscreen screenshot doesn't trigger.
    cam.nearDistance.setValue(50)
    cam.farDistance.setValue(50000)
    view.redraw()
    if image:
        view.saveImage(image, 1200, 800, "Current")
