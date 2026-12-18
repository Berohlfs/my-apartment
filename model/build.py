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

from pathlib import Path

import FreeCAD as App

try:
    REPO = Path(__file__).resolve().parent.parent
except NameError:  # run without __file__, e.g. pasted into the console
    REPO = Path.cwd()
MODEL_PATH = REPO / "3d-model.FCStd"

# Name, value (mm), note. NCBB = not counting baseboard, NCF = not counting frame.
# These become aliases in the "Dimensions" spreadsheet, which drives every size.
DIMENSIONS = [
    ("WallT", 150, "Wall thickness (assumed, not measured)"),
    ("FloorT", 100, "Floor slab thickness (assumed)"),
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
    # Hallway
    ("Hall_Width", 885, "Hallway entry width (NCBB)"),
    ("Hall_Preview", 300, "Length of the hallway stub shown"),
]

WALL_COLOR = (1.0, 1.0, 1.0)  # all walls are white
# A little self-lighting so white walls don't render grey-blue in FreeCAD's
# lighting, while each wall plane stays shaded enough to tell apart
WALL_GLOW = 0.12
FLOOR_COLOR = (0.72, 0.60, 0.46)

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
        sheet.set(f"B{row}", f"={value} mm")
        sheet.setAlias(f"B{row}", name)
        sheet.set(f"C{row}", note)
    doc.recompute()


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


def group(doc, name, label, objects):
    g = doc.addObject("App::DocumentObjectGroup", name)
    g.Label = label
    g.addObjects(objects)
    return g


def living_room(doc):
    W, L, H = S + "LR_Width", S + "LR_Length", S + "LR_Height"

    floor = box(doc, "LR_Floor", "Floor", f"{W} + 2*{T}", f"{L} + 2*{T}", S + "FloorT",
                f"-{T}", f"-{T}", f"-{S}FloorT")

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
    west = box(doc, "LR_WestWall", "West wall (hallway entry)", T, f"{L} - {S}Hall_Width", H,
               f"-{T}", S + "Hall_Width", 0)

    group(doc, "LivingRoom", "Living room", [floor, north, east, south, west])
    return {"walls": [north, east, south, west], "floors": [floor]}


def hallway_preview(doc):
    """A short stub of the hallway, heading west from the living room entry."""
    P, HW, H = S + "Hall_Preview", S + "Hall_Width", S + "LR_Height"

    floor = box(doc, "Hall_Floor", "Hallway floor", P, f"{HW} + 2*{T}", S + "FloorT",
                f"-{T} - {P}", f"-{T}", f"-{S}FloorT")
    south = box(doc, "Hall_SouthWall", "Hallway south wall", P, T, H, f"-{T} - {P}", f"-{T}", 0)
    north = box(doc, "Hall_NorthWall", "Hallway north wall", P, T, H, f"-{T} - {P}", HW, 0)

    group(doc, "HallwayPreview", "Hallway (preview)", [floor, south, north])
    return {"walls": [south, north], "floors": [floor], "transparency": 50}


def style(doc, parts):
    """Hide cutter inputs and color walls/floors. Only possible with the GUI up."""
    if not App.GuiUp:
        return
    import FreeCADGui as Gui

    for o in doc.Objects:
        if o.isDerivedFrom("Part::Cut"):
            o.Base.Visibility = False
            o.Tool.Visibility = False
    for p in parts:
        for o in p["walls"]:
            o.ViewObject.ShapeAppearance = (wall_paint(),)
        for o in p["floors"]:
            o.ViewObject.ShapeColor = FLOOR_COLOR
        for o in p["walls"] + p["floors"]:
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


def build():
    doc = open_document()
    add_dimensions(doc)
    parts = [living_room(doc), hallway_preview(doc)]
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
