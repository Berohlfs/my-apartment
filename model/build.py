"""Build the apartment 3D model and save it as 3d-model.FCStd at the repo root.

This script is the source of truth for the model. Edit it, not the .FCStd:
hand edits in the FreeCAD window are overwritten the next time it runs.

Run it either way:
  - In FreeCAD (Python console or the FreeCAD MCP):
        exec(open("<repo>/model/build.py").read(), {"__file__": "<repo>/model/build.py"})
  - Headless:
        freecadcmd model/build.py
    Colors are a GUI-only setting, so a headless build saves without them.

Coordinates: x = west -> east, y = south -> north, z = up. Units are mm.
The living room's inner south-west corner is the origin, floor at z = 0.
"""

import math
from pathlib import Path

import FreeCAD as App
import Part

try:
    REPO = Path(__file__).resolve().parent.parent
except NameError:  # run without __file__, e.g. pasted into the console
    REPO = Path.cwd()
MODEL_PATH = REPO / "3d-model.FCStd"

# Name, value (mm) or formula, note. These become aliases in the "Dimensions"
# spreadsheet, which drives every size.
# NCBB = not counting baseboard: measured between baseboards, so wall to wall is
# that plus a baseboard on each side. NCF = not counting frame. Distances to a
# wall are taken from the wall face.
DIMENSIONS = [
    ("WallT", 150, "Wall thickness (assumed, not measured)"),
    ("FloorT", 100, "Floor slab thickness (assumed)"),
    ("BB_Thickness", 15, "Baseboard width, off the wall"),
    ("BB_Height", 75, "Baseboard height"),
    # Living room
    ("LR_Width", 2980, "Living room width, E-W (NCBB)"),
    ("LR_Length", 4000, "Living room length, N-S (NCBB)"),
    ("LR_Height", 2980, "Living room ceiling height"),
    ("FD_Width", 800, "Front door width (NCF)"),
    ("FD_Height", 2100, "Front door height (NCF)"),
    ("FD_ToWindowWall", 140, "Front door -> window wall (NCF)"),
    ("Win_FromFDWall", 1535, "Front door wall -> window (NCF)"),
    ("Win_Sill", 1000, "Window base height (NCF)"),
    ("Win_Width", 975, "Window width (NCF)"),
    ("Win_Height", 1490, "Window height (NCF)"),
    ("R1D_ToWindowWall", 2225, "Window wall -> first room door (NCF)"),
    ("R1D_Width", 675, "First room door width (NCF)"),
    ("R1D_Height", 2080, "First room door height (NCF)"),
    # Living room floor
    ("Plank_Width", 70, "Floor plank width"),
    ("Plank_Length", 210, "Floor plank length in the squares"),
    ("Plank_Thickness", 20, "Floor plank thickness (assumed)"),
    ("Floor_SquaresX", "7", "Pinwheel squares across the width (count)"),
    ("Floor_SquaresY", "10", "Pinwheel squares along the length (count)"),
    # Hallway
    ("Hall_Width", 885, "Hallway entry width (NCBB)"),
    ("Hall_Preview", 300, "Length of the hallway stub shown"),
    # Derived: wall-to-wall sizes the geometry is built from
    ("LR_InnerWidth", "LR_Width + 2 * BB_Thickness", "Living room width, wall to wall"),
    ("LR_InnerLength", "LR_Length + 2 * BB_Thickness", "Living room length, wall to wall"),
    ("Hall_InnerWidth", "Hall_Width + 2 * BB_Thickness", "Hallway width, wall to wall"),
    # Derived: wooden floor layout
    ("Floor_Square", "Plank_Length + 2 * Plank_Width", "Pinwheel square size"),
    ("Floor_Border", "Plank_Width", "Dark border width, one plank"),
    ("Floor_EdgeX", "(LR_Width - Floor_SquaresX * Floor_Square - 2 * Floor_Border) / 2",
     "Edge planks at the east and west walls (assumed: pattern centered)"),
    ("Floor_EdgeY", "(LR_Length - Floor_SquaresY * Floor_Square - 2 * Floor_Border) / 2",
     "Edge planks at the north and south walls (assumed: pattern centered)"),
    ("Floor_EdgeHall", "Hall_Width - Floor_EdgeY - 2 * Floor_Border - Floor_Square",
     "Edge planks on the hallway's north side (what's left of the hallway width)"),
]

WALL_COLOR = (1.0, 1.0, 1.0)  # all walls are white
# A little self-lighting so white walls don't render grey-blue in FreeCAD's
# lighting, while each wall plane stays shaded enough to tell apart
WALL_GLOW = 0.12
FLOOR_COLOR = (0.72, 0.60, 0.46)  # the slab, seen only in the doorways
LIGHT_WOOD = (0.78, 0.51, 0.27)  # honey, from the floor pictures
DARK_WOOD = (0.26, 0.16, 0.10)
SEAM_COLOR = (0.58, 0.38, 0.20)  # close to the wood, so far-off seams don't darken it
# Furniture: quiet colors, so the pieces read as placeholders
FURNITURE_WOOD = (0.40, 0.28, 0.20)
FABRIC = (0.66, 0.65, 0.60)
CABINET_PAINT = (0.88, 0.87, 0.84)
SCREEN = (0.08, 0.08, 0.09)

# Spreadsheet references used in expressions
S = "Dimensions."
T = S + "WallT"
E = "10 mm"  # cutter overshoot so openings pierce the wall cleanly


def open_document():
    """Return the model document, emptied, reusing it if it is already open."""
    for doc in App.listDocuments().values():
        if Path(doc.FileName or "").resolve() == MODEL_PATH.resolve():
            clear(doc)
            return doc
    doc = App.newDocument("_3d_model")
    doc.Label = "3d-model"
    return doc


def clear(doc):
    while doc.Objects:
        free = [o for o in doc.Objects if not o.InList]
        if not free:
            raise RuntimeError("Could not clear document: dependency cycle")
        for o in free:
            doc.removeObject(o.Name)


def add_dimensions(doc):
    sheet = doc.addObject("Spreadsheet::Sheet", "Dimensions")
    sheet.set("A1", "Name")
    sheet.set("B1", "Value (mm)")
    sheet.set("C1", "Note")
    for row, (name, value, note) in enumerate(DIMENSIONS, start=2):
        sheet.set(f"A{row}", name)
        sheet.set(f"B{row}", f"={value}" if isinstance(value, str) else f"={value} mm")
        sheet.setAlias(f"B{row}", name)
        sheet.set(f"C{row}", note)
    doc.recompute()


def values(doc):
    """Every Dimensions value as a plain number (mm, or a count)."""
    sheet = doc.getObject("Dimensions")
    return {name: getattr(getattr(sheet, name), "Value", getattr(sheet, name))
            for name, _, _ in DIMENSIONS}


def box(doc, name, label, length, width, height, x, y, z):
    """Part::Box whose size and position are spreadsheet expressions."""
    o = doc.addObject("Part::Box", name)
    o.Label = label
    for prop, expr in (
        ("Length", length),
        ("Width", width),
        ("Height", height),
        ("Placement.Base.x", x),
        ("Placement.Base.y", y),
        ("Placement.Base.z", z),
    ):
        o.setExpression(prop, str(expr))
    return o


def cut(doc, name, label, base, tool):
    c = doc.addObject("Part::Cut", name)
    c.Label = label
    c.Base, c.Tool = base, tool
    return c


def fuse(doc, name, label, shapes):
    f = doc.addObject("Part::MultiFuse", name)
    f.Label = label
    f.Shapes = shapes
    f.Refine = True  # merge the pieces' touching faces into clean runs
    return f


def group(doc, name, label, objects):
    g = doc.addObject("App::DocumentObjectGroup", name)
    g.Label = label
    g.addObjects(objects)
    return g


def planks(doc, name, label, shapes):
    """Many planks as one object, so the model stays light to build and walk."""
    o = doc.addObject("Part::Feature", name)
    o.Label = label
    o.Shape = Part.makeCompound(shapes)
    return o


def living_room(doc, wood):
    W, L, H = S + "LR_InnerWidth", S + "LR_InnerLength", S + "LR_Height"
    HW = S + "Hall_InnerWidth"
    BT, PT = S + "BB_Thickness", S + "Plank_Thickness"

    # Slab with a plank-deep recess between the baseboards (room and entry),
    # so the wooden floor's top stays at z = 0
    floor = cut(
        doc, "LR_Floor", "Floor slab",
        box(doc, "LR_Floor_Slab", "Floor slab base", f"{W} + 2*{T}", f"{L} + 2*{T}",
            S + "FloorT", f"-{T}", f"-{T}", f"-{S}FloorT"),
        fuse(doc, "LR_Floor_Recess", "Recess for the wooden floor", [
            box(doc, "LR_Recess_Room", "Recess, room", f"{W} - 2*{BT}", f"{L} - 2*{BT}",
                f"{PT} + {E}", BT, BT, f"-{PT}"),
            box(doc, "LR_Recess_Entry", "Recess, hallway entry", f"{T} + {BT}",
                f"{HW} - 2*{BT}", f"{PT} + {E}", f"-{T}", BT, f"-{PT}"),
        ]),
    )
    light = planks(doc, "LR_Wood_Light", "Wooden floor, light planks", wood["light"])
    dark = planks(doc, "LR_Wood_Dark", "Wooden floor, dark border and centers", wood["dark"])

    # North wall: front door, measured from the east (window) wall
    north = cut(
        doc, "LR_NorthWall", "North wall (front door)",
        box(doc, "LR_NorthWall_Base", "North wall base", f"{W} + 2*{T}", T, H, f"-{T}", L, 0),
        box(doc, "LR_FrontDoor_Opening", "Front door opening",
            S + "FD_Width", f"{T} + 2*{E}", S + "FD_Height",
            f"{W} - {S}FD_ToWindowWall - {S}FD_Width", f"{L} - {E}", 0),
    )

    # East wall: window, measured from the north (front door) wall
    east = cut(
        doc, "LR_EastWall", "East wall (window)",
        box(doc, "LR_EastWall_Base", "East wall base", T, L, H, W, 0, 0),
        box(doc, "LR_Window_Opening", "Window opening",
            f"{T} + 2*{E}", S + "Win_Width", S + "Win_Height",
            f"{W} - {E}", f"{L} - {S}Win_FromFDWall - {S}Win_Width", S + "Win_Sill"),
    )

    # South wall: first room (R1) door, measured from the east (window) wall
    south = cut(
        doc, "LR_SouthWall", "South wall (first room door)",
        box(doc, "LR_SouthWall_Base", "South wall base", f"{W} + 2*{T}", T, H, f"-{T}", f"-{T}", 0),
        box(doc, "LR_R1Door_Opening", "First room door opening",
            S + "R1D_Width", f"{T} + 2*{E}", S + "R1D_Height",
            f"{W} - {S}R1D_ToWindowWall - {S}R1D_Width", f"-{T} - {E}", 0),
    )

    # West wall: solid above the hallway entry, which is open full height at the south end
    west = box(doc, "LR_WestWall", "West wall (hallway entry)", T, f"{L} - {HW}", H,
               f"-{T}", HW, 0)

    baseboards = living_room_baseboards(doc, W, L, HW)
    pieces = living_room_furniture(doc)

    group(doc, "LivingRoom", "Living room",
          [floor, light, dark, north, east, south, west, baseboards,
           group(doc, "LR_Furniture", "Furniture", [o for o, _ in pieces])])
    return {"walls": [north, east, south, west], "floors": [floor], "trim": [baseboards],
            "wood_light": [light], "wood_dark": [dark], "furniture": pieces}


def living_room_furniture(doc):
    """Furniture as plain blocks: it shows where things go, nothing more.

    Sizes and positions are placeholders (assumed, not measured), set against
    the walls from the Dimensions spreadsheet when the model is built.
    Returns (object, color) pairs.
    """
    v = values(doc)
    bt = v["BB_Thickness"]
    west, east = bt, v["LR_InnerWidth"] - bt  # baseboard faces
    north = v["LR_InnerLength"] - bt
    front_door = v["LR_InnerWidth"] - v["FD_ToWindowWall"] - v["FD_Width"]

    # Dining table for 4 against the first room's (south) wall, long sides
    # facing east and west: two chairs with their backs to the window wall, two
    # with their backs to the hallway side. The window-side seats sit in a
    # corner, so leave room to reach them: 65 cm from the table to the window
    # wall (pull a chair back), and a 35 cm way in between the chairs and the sofa.
    to_window, way_in = 650, 350
    tuck = 30  # chairs slide 3 cm under the top, clear of the legs
    tw, tl = 700, 1000  # table width (x) and length (y)
    tx, ty = east - to_window - tw, bt
    table = _solid([_b(tx, ty, 710, tw, tl, 40)] + [
        _b(x, y, 0, 50, 50, 710)
        for x in (tx + 40, tx + tw - 90) for y in (ty + 40, ty + tl - 90)])
    chair_ys = (ty + tl / 4 - 225, ty + 3 * tl / 4 - 225)
    chairs = []
    for cy in chair_ys:
        chairs.append(_chair(tx + tw - tuck, cy, back_east=True))
        chairs.append(_chair(tx + tuck - 450, cy, back_east=False))

    # Compact classic 3-seater against the window wall, in front of the window.
    # Slim arms leave a 140 cm seat: roomy for two, snug for three.
    sofa_y, sofa_l, sofa_d, arm = chair_ys[-1] + 450 + way_in, 1600, 850, 100
    sofa = _solid([
        _b(east - sofa_d, sofa_y, 0, sofa_d, sofa_l, 420),  # seat
        _b(east - 200, sofa_y, 420, 200, sofa_l, 380),  # back
        _b(east - sofa_d, sofa_y, 420, sofa_d - 200, arm, 200),  # arms
        _b(east - sofa_d, sofa_y + sofa_l - arm, 420, sofa_d - 200, arm, 200),
    ])

    # TV unit on the opposite wall, facing the sofa, with the TV on top: a box
    # open at the front, with a shelf across the middle making two sections
    mid = sofa_y + sofa_l / 2
    stand = Part.makeBox(400, 1200, 500, App.Vector(west, mid - 600, 0))
    for z0, z1 in ((25, 238), (262, 475)):
        stand = stand.cut(_b(west + 20, mid - 575, z0, 400, 1150, z1 - z0))
    tv = _solid([_b(west + 75, mid - 150, 500, 250, 300, 20),  # foot
                 _b(west + 175, mid - 615, 520, 50, 1230, 720)])  # screen

    # Bookcase to the right of the TV unit (seen from the sofa): a closed
    # cupboard at the bottom, three open shelves above
    sy = mid + 750
    shelf = Part.makeBox(350, 900, 1500, App.Vector(west, sy, 0))
    for z0, z1 in ((420, 760), (800, 1140), (1180, 1460)):
        shelf = shelf.cut(_b(west + 30, sy + 30, z0, 400, 840, z1 - z0))

    # Shoe cabinet on the front door wall, beside the door, with a seat cushion
    cx = front_door - 100 - 900
    cabinet = _b(cx, north - 350, 0, 900, 350, 450)
    cushion = _b(cx + 20, north - 330, 450, 860, 310, 60)

    return [
        (_feature(doc, "LR_Sofa", "Sofa", sofa), FABRIC),
        (_feature(doc, "LR_DiningTable", "Dining table", table), FURNITURE_WOOD),
        (_feature(doc, "LR_DiningChairs", "Dining chairs", Part.makeCompound(chairs)),
         FURNITURE_WOOD),
        (_feature(doc, "LR_TVUnit", "TV unit", stand), FURNITURE_WOOD),
        (_feature(doc, "LR_TV", "TV", tv), SCREEN),
        (_feature(doc, "LR_Bookcase", "Bookcase", shelf), FURNITURE_WOOD),
        (_feature(doc, "LR_ShoeCabinet", "Shoe cabinet", cabinet), CABINET_PAINT),
        (_feature(doc, "LR_ShoeCabinet_Cushion", "Shoe cabinet cushion", cushion), FABRIC),
    ]


def _b(x, y, z, length, width, height):
    return Part.makeBox(length, width, height, App.Vector(x, y, z))


def _solid(boxes):
    """Boxes merged into one clean solid, without the lines where they touch."""
    return boxes[0].multiFuse(boxes[1:]).removeSplitter() if len(boxes) > 1 else boxes[0]


def _chair(x, y, back_east):
    """A 45 x 45 cm chair with its corner at (x, y), backrest on the east or west side."""
    legs = [_b(x + dx, y + dy, 0, 40, 40, 420) for dx in (20, 390) for dy in (20, 390)]
    back = _b(x + 410 if back_east else x, y, 460, 40, 450, 390)
    return _solid([_b(x, y, 420, 450, 450, 40), back] + legs)


def _feature(doc, name, label, shape):
    o = doc.addObject("Part::Feature", name)
    o.Label = label
    o.Shape = shape
    return o


def living_room_baseboards(doc, W, L, HW):
    """Baseboards along every wall, stopping at the doors, wrapping into the hallway entry."""
    BT, BH = S + "BB_Thickness", S + "BB_Height"
    runs = [
        # South run continues through the entry, under the opening
        box(doc, "LR_BB_South", "Baseboard south", f"{W} + {T}", BT, BH, f"-{T}", 0, 0),
        box(doc, "LR_BB_North", "Baseboard north", W, BT, BH, 0, f"{L} - {BT}", 0),
        box(doc, "LR_BB_East", "Baseboard east", BT, L, BH, f"{W} - {BT}", 0, 0),
        box(doc, "LR_BB_West", "Baseboard west", BT, f"{L} - {HW}", BH, 0, HW, 0),
        # Around the end of the west wall, where it meets the hallway
        box(doc, "LR_BB_Entry", "Baseboard entry", f"{T} + {BT}", BT, BH,
            f"-{T}", f"{HW} - {BT}", 0),
    ]
    all_runs = fuse(doc, "LR_Baseboards_Runs", "Baseboard runs", runs)
    front_door_gap = box(
        doc, "LR_BB_FrontDoor_Gap", "Baseboard gap at front door",
        S + "FD_Width", f"{BT} + 2*{E}", f"{BH} + 2*{E}",
        f"{W} - {S}FD_ToWindowWall - {S}FD_Width", f"{L} - {BT} - {E}", f"-{E}")
    r1_door_gap = box(
        doc, "LR_BB_R1Door_Gap", "Baseboard gap at first room door",
        S + "R1D_Width", f"{BT} + 2*{E}", f"{BH} + 2*{E}",
        f"{W} - {S}R1D_ToWindowWall - {S}R1D_Width", f"-{E}", f"-{E}")
    without_front = cut(doc, "LR_Baseboards_NoFrontDoor", "Baseboards minus front door",
                        all_runs, front_door_gap)
    return cut(doc, "LR_Baseboards", "Baseboards", without_front, r1_door_gap)


def hallway_preview(doc, wood):
    """A short stub of the hallway, heading west from the living room entry."""
    P, HW, H = S + "Hall_Preview", S + "Hall_InnerWidth", S + "LR_Height"
    BT, BH, PT = S + "BB_Thickness", S + "BB_Height", S + "Plank_Thickness"

    floor = cut(
        doc, "Hall_Floor", "Hallway floor slab",
        box(doc, "Hall_Floor_Slab", "Hallway floor slab base", P, f"{HW} + 2*{T}",
            S + "FloorT", f"-{T} - {P}", f"-{T}", f"-{S}FloorT"),
        box(doc, "Hall_Recess", "Recess for the wooden floor", P, f"{HW} - 2*{BT}",
            f"{PT} + {E}", f"-{T} - {P}", BT, f"-{PT}"),
    )
    light = planks(doc, "Hall_Wood_Light", "Hallway floor, light planks", wood["light"])
    dark = planks(doc, "Hall_Wood_Dark", "Hallway floor, dark border and centers", wood["dark"])
    south = box(doc, "Hall_SouthWall", "Hallway south wall", P, T, H, f"-{T} - {P}", f"-{T}", 0)
    north = box(doc, "Hall_NorthWall", "Hallway north wall", P, T, H, f"-{T} - {P}", HW, 0)
    baseboards = fuse(doc, "Hall_Baseboards", "Hallway baseboards", [
        box(doc, "Hall_BB_South", "Hallway baseboard south", P, BT, BH, f"-{T} - {P}", 0, 0),
        box(doc, "Hall_BB_North", "Hallway baseboard north", P, BT, BH,
            f"-{T} - {P}", f"{HW} - {BT}", 0),
    ])

    group(doc, "HallwayPreview", "Hallway (preview)",
          [floor, light, dark, south, north, baseboards])
    return {"walls": [south, north], "floors": [floor], "trim": [baseboards],
            "wood_light": [light], "wood_dark": [dark], "transparency": 50}


def floor_pattern(doc):
    """Plank solids for the wooden floor, split into room and hallway, light and dark.

    7 x 10 pinwheel squares sit inside a dark border one plank wide, with light
    edge planks laid perpendicular to the walls in between. The first row of
    squares runs on into the hallway, where the border turns the corner and
    follows both sides. Border and edge strips meet at mitred corners.

    The planks are plain shapes computed from the Dimensions spreadsheet at
    build time, not live expressions: rebuild after changing a floor size.
    """
    v = values(doc)
    bt, pw, pl, pt = v["BB_Thickness"], v["Plank_Width"], v["Plank_Length"], v["Plank_Thickness"]
    sq, border = v["Floor_Square"], v["Floor_Border"]
    nx, ny = int(v["Floor_SquaresX"]), int(v["Floor_SquaresY"])
    W, L, HW = v["LR_InnerWidth"], v["LR_InnerLength"], v["Hall_InnerWidth"]
    wall = v["WallT"]
    end = -wall - v["Hall_Preview"]  # open end of the hallway stub

    # South-west corner of the square field, and its far corner
    x0, y0 = bt + v["Floor_EdgeX"] + border, bt + v["Floor_EdgeY"] + border
    x1, y1 = x0 + nx * sq, y0 + ny * sq
    # Outlines of the floor, starting at the hallway's open end and going
    # counterclockwise: baseboard faces, then the outer and inner edges of the
    # border. Side i joins point i to i + 1; the last side is the open end.
    walls = [(end, bt), (W - bt, bt), (W - bt, L - bt), (bt, L - bt),
             (bt, HW - bt), (end, HW - bt)]
    outer = [(end, y0 - border), (x1 + border, y0 - border), (x1 + border, y1 + border),
             (x0 - border, y1 + border), (x0 - border, y0 + sq + border),
             (end, y0 + sq + border)]
    inner = [(end, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0 + sq), (end, y0 + sq)]

    light, dark = [], []
    for i in range(len(walls) - 1):
        along_x = i % 2 == 0
        origin = x0 if along_x else y0
        edge = [walls[i], walls[i + 1], outer[i + 1], outer[i]]
        light += _strips(edge, along_x, pw, origin)  # one plank per strip
        band = [outer[i], outer[i + 1], inner[i + 1], inner[i]]
        dark += _strips(band, along_x, sq, origin)  # border planks a square long

    # Pinwheel squares: pairs of planks turning clockwise around a dark center,
    # as rectangles (x from, y from, x to, y to) relative to the square's corner
    pairs = [
        (0, pl, pl, pl + pw), (0, pl + pw, pl, sq),  # top left, along x
        (pl, sq - pl, pl + pw, sq), (pl + pw, sq - pl, sq, sq),  # top right, along y
        (sq - pl, 0, sq, pw), (sq - pl, pw, sq, 2 * pw),  # bottom right, along x
        (0, 0, pw, pl), (pw, 0, 2 * pw, pl),  # bottom left, along y
    ]
    center = (2 * pw, 2 * pw, pl, pl)
    squares = [(x0 + i * sq, y0 + j * sq) for i in range(nx) for j in range(ny)]
    i = -1
    while x0 + (i + 1) * sq > end:  # the first row carries on into the hallway
        squares.append((x0 + i * sq, y0))
        i -= 1
    for sx, sy in squares:
        for target, rects in ((light, pairs), (dark, [center])):
            for ax, ay, bx, by in rects:
                piece = _clip([(sx + ax, sy + ay), (sx + bx, sy + ay),
                               (sx + bx, sy + by), (sx + ax, sy + by)], end, -_FAR, _FAR, _FAR)
                if piece:
                    target.append(piece)

    # Whole planks go to the room or the hallway by where their middle is, so
    # no fake seam is drawn at the wall line. The room keeps the entry.
    def split(polys, in_room):
        return [_plank(p, pt) for p in polys
                if (sum(x for x, _ in p) / len(p) >= -wall) == in_room]
    return {
        "room": {"light": split(light, True), "dark": split(dark, True)},
        "hall": {"light": split(light, False), "dark": split(dark, False)},
    }


_FAR = 1e6


def _strips(quad, along_x, step, origin):
    """Cut a convex outline into strips `step` wide across x (or y), on a grid from `origin`."""
    k = 0 if along_x else 1
    low, high = min(p[k] for p in quad), max(p[k] for p in quad)
    a = origin + math.floor((low - origin) / step) * step
    pieces = []
    while a < high:
        box_ = (a, -_FAR, a + step, _FAR) if along_x else (-_FAR, a, _FAR, a + step)
        piece = _clip(quad, *box_)
        if piece:
            pieces.append(piece)
        a += step
    return pieces


def _clip(poly, xmin, ymin, xmax, ymax):
    """Clip a convex polygon to a rectangle. Returns [] if almost nothing is left."""
    def side(points, inside, cross):
        out = []
        for i, p in enumerate(points):
            q = points[i - 1]
            if inside(p):
                if not inside(q):
                    out.append(cross(q, p))
                out.append(p)
            elif inside(q):
                out.append(cross(q, p))
        return out

    def at_x(x):
        return lambda a, b: (x, a[1] + (b[1] - a[1]) * (x - a[0]) / (b[0] - a[0]))

    def at_y(y):
        return lambda a, b: (a[0] + (b[0] - a[0]) * (y - a[1]) / (b[1] - a[1]), y)

    for inside, cross in ((lambda p: p[0] >= xmin, at_x(xmin)), (lambda p: p[0] <= xmax, at_x(xmax)),
                          (lambda p: p[1] >= ymin, at_y(ymin)), (lambda p: p[1] <= ymax, at_y(ymax))):
        poly = side(poly, inside, cross)
        if not poly:
            return []
    # Drop repeated points left where a corner sits on the clip line
    poly = [p for i, p in enumerate(poly)
            if abs(p[0] - poly[i - 1][0]) > 1e-6 or abs(p[1] - poly[i - 1][1]) > 1e-6]
    area = sum(poly[i - 1][0] * p[1] - p[0] * poly[i - 1][1] for i, p in enumerate(poly)) / 2
    return poly if len(poly) >= 3 and abs(area) > 1 else []


def _plank(poly, thickness):
    """A plank solid from its outline, top face at z = 0."""
    points = [App.Vector(x, y, -thickness) for x, y in poly]
    face = Part.Face(Part.makePolygon(points + points[:1]))
    return face.extrude(App.Vector(0, 0, thickness))


def style(doc, parts):
    """Hide boolean inputs and color walls, trim and floors. Only possible with the GUI up."""
    if not App.GuiUp:
        return
    import FreeCADGui as Gui

    for o in doc.Objects:
        if o.isDerivedFrom("Part::Cut"):
            o.Base.Visibility = False
            o.Tool.Visibility = False
        elif o.isDerivedFrom("Part::MultiFuse"):
            for s in o.Shapes:
                s.Visibility = False
    for p in parts:
        # Baseboards are painted white like the walls (assumed)
        for o in p["walls"] + p["trim"]:
            o.ViewObject.ShapeAppearance = (wall_paint(),)
        for o in p["floors"]:
            o.ViewObject.ShapeColor = FLOOR_COLOR
        for objects, color in ((p["wood_light"], LIGHT_WOOD), (p["wood_dark"], DARK_WOOD)):
            for o in objects:
                o.ViewObject.ShapeAppearance = (even_finish(color),)
                o.ViewObject.LineColor = SEAM_COLOR  # plank edges draw as the seams
                o.ViewObject.LineWidth = 1
                o.ViewObject.PointColor = SEAM_COLOR  # no dots at plank corners
                o.ViewObject.PointSize = 1
        for o, color in p.get("furniture", []):
            o.ViewObject.ShapeAppearance = (even_finish(color),)
            edge = tuple(c * 0.6 for c in color)  # soft outlines, not black
            o.ViewObject.LineColor = edge
            o.ViewObject.LineWidth = 1
            o.ViewObject.PointColor = edge
            o.ViewObject.PointSize = 1
        everything = p["walls"] + p["trim"] + p["floors"] + p["wood_light"] + p["wood_dark"]
        for o in everything:
            o.ViewObject.Transparency = p.get("transparency", 0)
    Gui.SendMsgToActiveView("ViewFit")


def wall_paint():
    """Matte white paint: no shiny highlights, which read as grey."""
    m = App.Material()
    m.DiffuseColor = WALL_COLOR
    m.SpecularColor = (0.0, 0.0, 0.0)
    m.Shininess = 0.0
    m.EmissiveColor = (WALL_GLOW,) * 3
    return m


def even_finish(color):
    """A satin finish that keeps its color from any angle (wood, furniture).

    Half the color comes from glow rather than light, so surfaces don't go
    muddy where FreeCAD's light hits them at a low angle, like the far floor.
    """
    m = App.Material()
    m.DiffuseColor = tuple(c * 0.55 for c in color)
    m.SpecularColor = (0.08, 0.08, 0.08)
    m.Shininess = 0.2
    m.EmissiveColor = tuple(c * 0.5 for c in color)
    return m


def build():
    doc = open_document()
    add_dimensions(doc)
    wood = floor_pattern(doc)
    parts = [living_room(doc, wood["room"]), hallway_preview(doc, wood["hall"])]
    doc.recompute()

    bad = [o.Label for o in doc.Objects
           if o.isDerivedFrom("Part::Feature") and not o.Shape.isValid()]
    if bad:
        raise RuntimeError(f"Invalid shapes: {', '.join(bad)}")

    style(doc, parts)
    doc.saveAs(str(MODEL_PATH))
    print(f"Saved {MODEL_PATH}")
    return doc


build()
