"""Eye-level camera views from inside each room, and a keyboard walk mode.
Only moves the camera.

Needs the FreeCAD GUI with the built model open. In the Python console:
    exec(open("<repo>/model/views.py").read())
    show("living-room")
    walk()          # then click the 3D view and use the keys below
    walk(False)     # back to normal keys

Positions come from the model's Dimensions spreadsheet, so they follow
measurement changes. Coordinates match build.py: x = east, y = north, z = up, mm.
"""

import math

import FreeCAD as App
import FreeCADGui as Gui
from pivy import coin
from PySide import QtCore, QtWidgets

EYE_HEIGHT = 1600
# Vertical, degrees. 70 balances seeing most of the room with keeping sizes
# believable; wider stretches the edges and makes rooms look bigger.
FIELD_OF_VIEW = 70

SPEED = 1500  # mm per second while a move key is held (a brisk walk)
TURN_SPEED = 90  # degrees per second while a turn or look key is held
FAST = 3  # Shift multiplies speeds by this
FRAME_MS = 16  # about 60 updates per second
MAX_PITCH = 80  # degrees up or down
MIN_FOCAL = 1500  # mm. Zoom moves a fraction of this per step while walking

WALK_KEYS = """Walk mode keys (click the 3D view first, then hold keys):
  W / S      forward / back       A / D      step left / right
  Q / E, <- / ->   turn left / right
  R / F      move up / down       Up / Down  look up / down
  Shift      move faster"""


def _dims():
    sheet = App.ActiveDocument.getObject("Dimensions")
    return lambda alias: getattr(sheet, alias).Value


def _views():
    d = _dims()
    W, L = d("LR_InnerWidth"), d("LR_InnerLength")
    return {
        # From the hallway entry corner, facing the front door and window
        "living-room": ((400, 400, EYE_HEIGHT), (W, L, 1300)),
        # Just inside the front door, facing the hallway entry and first room door
        "living-room-from-door": ((W - 600, L - 400, EYE_HEIGHT), (0, 0, 1300)),
    }


def views():
    return sorted(_views())


def show(name, image=None, fov=FIELD_OF_VIEW):
    """Move the camera to the named view. Optionally save a screenshot to `image`.

    `fov` is the vertical field of view in degrees.
    """
    position, target = _views()[name]
    view = Gui.ActiveDocument.ActiveView
    view.setCameraType("Perspective")
    cam = view.getCameraNode()
    cam.position.setValue(coin.SbVec3f(*position))
    cam.pointAt(coin.SbVec3f(*target), coin.SbVec3f(0, 0, 1))
    cam.heightAngle.setValue(math.radians(fov))
    cam.focalDistance.setValue((App.Vector(*target) - App.Vector(*position)).Length)
    # FreeCAD only recalculates clipping on interactive redraws, which a
    # scripted camera move or an offscreen screenshot doesn't trigger.
    cam.nearDistance.setValue(50)
    cam.farDistance.setValue(50000)
    view.redraw()
    if image:
        view.saveImage(image, 1200, 800, "Current")


def _axes(cam):
    """Horizontal forward and right unit vectors for the camera."""
    look = cam.orientation.getValue().multVec(coin.SbVec3f(0, 0, -1)).getValue()
    forward = App.Vector(look[0], look[1], 0)
    if forward.Length < 1e-6:
        return None, None
    forward.normalize()
    return forward, forward.cross(App.Vector(0, 0, 1))


def _move(cam, forward=0, right=0):
    f, r = _axes(cam)
    if f is None:
        return
    p = App.Vector(*cam.position.getValue().getValue()) + f * forward + r * right
    cam.position.setValue(p.x, p.y, p.z)


def _rise(cam, mm):
    """Move straight up (positive) or down, wherever the camera is looking."""
    x, y, z = cam.position.getValue().getValue()
    cam.position.setValue(x, y, z + mm)


def _turn(cam, degrees):
    """Turn around the vertical axis. Positive turns left."""
    spin = coin.SbRotation(coin.SbVec3f(0, 0, 1), math.radians(degrees))
    cam.orientation.setValue(cam.orientation.getValue() * spin)


def _tilt(cam, degrees):
    """Look up (positive) or down, stopping at MAX_PITCH."""
    _, r = _axes(cam)
    if r is None:
        return
    tilted = cam.orientation.getValue() * coin.SbRotation(
        coin.SbVec3f(r.x, r.y, r.z), math.radians(degrees))
    look_z = tilted.multVec(coin.SbVec3f(0, 0, -1)).getValue()[2]
    if abs(look_z) <= math.sin(math.radians(MAX_PITCH)):
        cam.orientation.setValue(tilted)


# What each key does for every `s` seconds it is held
_K = QtCore.Qt.Key
_CONTROLS = {
    _K.Key_W: lambda cam, s: _move(cam, forward=SPEED * s),
    _K.Key_S: lambda cam, s: _move(cam, forward=-SPEED * s),
    _K.Key_A: lambda cam, s: _move(cam, right=-SPEED * s),
    _K.Key_D: lambda cam, s: _move(cam, right=SPEED * s),
    _K.Key_Q: lambda cam, s: _turn(cam, TURN_SPEED * s),
    _K.Key_E: lambda cam, s: _turn(cam, -TURN_SPEED * s),
    _K.Key_R: lambda cam, s: _rise(cam, SPEED * s),
    _K.Key_F: lambda cam, s: _rise(cam, -SPEED * s),
    _K.Key_Left: lambda cam, s: _turn(cam, TURN_SPEED * s),
    _K.Key_Right: lambda cam, s: _turn(cam, -TURN_SPEED * s),
    _K.Key_Up: lambda cam, s: _tilt(cam, TURN_SPEED * s),
    _K.Key_Down: lambda cam, s: _tilt(cam, -TURN_SPEED * s),
}

_E = QtCore.QEvent.Type


def _shift_held():
    # Asks the keyboard directly, so pressing or releasing Shift mid-walk
    # changes speed straight away
    shift = QtCore.Qt.KeyboardModifier.ShiftModifier
    return bool(QtWidgets.QApplication.queryKeyboardModifiers() & shift)


class _Walker(QtCore.QObject):
    """Moves the camera every frame for as long as walk keys are held.

    Key presses only record which keys are down. The OS's key repeat is
    ignored, so motion is smooth instead of jumping at the repeat rate.
    """

    def __init__(self):
        super().__init__()
        self.held = set()
        self.clock = QtCore.QElapsedTimer()
        self.timer = QtCore.QTimer(self)
        self.timer.setInterval(FRAME_MS)
        # The default coarse timer fires unevenly, which shows as judder
        self.timer.setTimerType(QtCore.Qt.TimerType.PreciseTimer)
        self.timer.timeout.connect(self._tick)

    def eventFilter(self, obj, event):
        kind = event.type()
        if kind == _E.FocusOut:
            self.held.clear()  # a release would never arrive
            return False
        if kind not in (_E.KeyPress, _E.KeyRelease, _E.ShortcutOverride):
            return False
        if event.key() not in _CONTROLS:
            return False
        if kind == _E.ShortcutOverride:
            # Claim the key before FreeCAD's shortcuts do. W and E start
            # two-key shortcuts (e.g. BIM's "W, A"), which would swallow them.
            event.accept()
            return True
        if event.isAutoRepeat():
            return True
        if kind == _E.KeyPress:
            self.held.add(event.key())
            if not self.timer.isActive():
                self.clock.start()
                self.timer.start()
        else:
            self.held.discard(event.key())
        return True

    def _tick(self):
        if not self.held:
            self.timer.stop()
            return
        # Real elapsed time keeps speed steady even if frames arrive late.
        # Capped so a stalled GUI doesn't turn into one big jump.
        seconds = min(self.clock.nsecsElapsed() / 1e9, 0.1)
        self.clock.restart()
        if _shift_held():
            seconds *= FAST
        cam = Gui.ActiveDocument.ActiveView.getCameraNode()
        for key in self.held:
            _CONTROLS[key](cam, seconds)

    def stop(self):
        self.timer.stop()
        self.held.clear()


def _keep_focal(cam):
    """Stop the focal distance shrinking below MIN_FOCAL.

    In perspective, FreeCAD zooms by moving a fraction of the way to the focal
    point and shrinking the focal distance to match, so repeated zooms crawl
    and never pass through a wall. Holding a minimum keeps each step useful.
    """
    def restore(_data, _sensor):
        if cam.focalDistance.getValue() < MIN_FOCAL:
            cam.focalDistance.setValue(MIN_FOCAL)

    sensor = coin.SoFieldSensor(restore, None)
    sensor.setPriority(0)  # run right after each change, not when idle
    sensor.attach(cam.focalDistance)
    restore(None, sensor)
    return sensor


def walk(on=True):
    """Turn keyboard walking in the 3D view on or off.

    Nothing blocks movement, so you can walk through walls. Mouse navigation
    keeps working alongside it, and zoom keeps a steady step size.
    """
    # Kept on the FreeCADGui module so it survives re-running this file
    old = getattr(Gui, "_apartment_walk", None)
    if old:
        old["walker"].stop()
        for w in old["widgets"]:
            try:
                w.removeEventFilter(old["walker"])
            except RuntimeError:  # the view was closed
                pass
        old["sensor"].detach()
        Gui._apartment_walk = None
    if not on:
        return

    view = Gui.ActiveDocument.ActiveView
    view.setCameraType("Perspective")
    graphics = view.graphicsView()
    widgets = [graphics, graphics.viewport()]
    walker = _Walker()
    for w in widgets:
        w.installEventFilter(walker)
    sensor = _keep_focal(view.getCameraNode())
    Gui._apartment_walk = {"walker": walker, "widgets": widgets, "sensor": sensor}
    graphics.setFocus()
    print(WALK_KEYS)
