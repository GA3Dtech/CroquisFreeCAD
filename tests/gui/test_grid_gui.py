# SPDX-License-Identifier: LGPL-2.1-or-later
"""Sheet on the 3D grid, body and sketch from the Croquis workbench."""

import time

import FreeCAD as App
import FreeCADGui as Gui
import pytest
from conftest import process, qt
from test_supports_gui import drag, on_screen, send

from freecad.croquis import api, capture, commands, prefs, sheet, view3d

pytestmark = pytest.mark.gui


@pytest.fixture
def view(doc, croquis_wb):
    App.setActiveDocument(doc.Name)
    box = doc.addObject("Part::Box", "Box")
    box.Length, box.Width, box.Height = 100, 60, 40
    doc.recompute()
    prefs.put("GridStep", 20.0)
    v = capture.view_3d(doc)
    v.viewIsometric()
    v.fitAll()
    view3d.camera_node(v).height = 400
    process()
    yield v
    commands.stop_picking()
    if view3d.current() is not None:
        view3d.current().stop()
    for key in ("GridStep", "GridSize", "GridShape"):
        prefs.put(key, prefs.DEFAULTS[key])


def start():
    Gui.runCommand("Croquis_SheetOnGrid")
    process()
    return commands._grid_picker[0]


def settle(seconds=0.25):
    """Let FreeCAD's own delayed reactions to a selection happen."""
    end = time.time() + seconds
    while time.time() < end:
        process(1)
        time.sleep(0.005)


def sheets(doc):
    return [o for o in doc.Objects if sheet.is_sheet(o)]


def hover(view, p):
    QtCore = qt()[0]
    pos = on_screen(view, p)
    send(view, QtCore.QEvent.MouseMove, *pos, buttons=QtCore.Qt.NoButton)
    return pos


def test_grid_only_while_picking(doc, view):
    QtCore, _g, _w, QtTest = qt()
    scene = view.getSceneGraph()
    before, objects = scene.getNumChildren(), len(doc.Objects)
    picker = start()
    assert picker.grid.hi[0] == 120 and scene.getNumChildren() == before + 1
    assert len(doc.Objects) == objects                      # nothing in the document
    pos = hover(view, (40, 30, -20))                        # the line X = 40 of the floor
    assert picker.target().family == "X" and picker.target().value == 40
    assert picker.tag.isVisible() and picker.tag.text() == "X = 40 mm"
    vp = view.graphicsView().viewport()
    QtTest.QTest.keyClick(vp, QtCore.Qt.Key_Up)
    assert picker.target().value == 60
    hover(view, (40, 31, -20))                              # still on that line
    assert picker.target().value == 60
    QtTest.QTest.keyClick(vp, QtCore.Qt.Key_Down)
    drag(view, [pos, (pos[0] + 40, pos[1])])                # a drag does not place
    assert commands._grid_picker[0] is picker
    start()                                                 # the command again: cancelled
    assert commands._grid_picker[0] is None and scene.getNumChildren() == before
    start()
    QtTest.QTest.keyClick(vp, QtCore.Qt.Key_Escape)
    assert commands._grid_picker[0] is None and not sheets(doc)
    start()
    Gui.activateWorkbench("PartWorkbench")
    assert commands._grid_picker[0] is None and scene.getNumChildren() == before
    Gui.activateWorkbench("CroquisWorkbench")


def test_grid_bounds(doc, view):
    """Nothing highlighted, or a surface: the grid keeps sane bounds (the
    view frames and clips with them)."""
    from pivy import coin
    picker = start()

    def bounds():
        action = coin.SoGetBoundingBoxAction(coin.SbViewportRegion(500, 500))
        action.apply(picker.scene.root)
        box = action.getBoundingBox()
        return box.getMin().getValue() + box.getMax().getValue()
    grid_box = tuple(picker.grid.lo) + tuple(picker.grid.hi)
    assert bounds() == pytest.approx(grid_box, abs=0.5)
    hover(view, (40, 30, -20))
    assert bounds() == pytest.approx(grid_box, abs=0.5)
    picker.scene.show(None)
    picker.scene.set_lines([])
    assert bounds()[0] > bounds()[3]                        # empty


def test_plane_of_the_box(doc, view):
    look = view.getViewDirection()
    start()
    pos = hover(view, (40, 30, -20))
    drag(view, [pos, pos])
    process()
    (obj,) = sheets(doc)
    lie = sheet.support_of(obj)
    assert tuple(lie.normal) == pytest.approx((1, 0, 0))    # towards the viewer
    assert tuple(lie.centre) == pytest.approx((40, 30, 20))
    assert lie.width * lie.scale == pytest.approx(100, abs=0.1)
    assert lie.height * lie.scale == pytest.approx(80, abs=0.1)
    assert commands._grid_picker[0] is None
    assert view3d.current().obj_name == obj.Name            # drawn on in the 3D view
    assert sheet.active_board() is None                     # its board stays behind
    assert (view.getViewDirection() - look).Length < 1e-3   # which did not turn
    c = view3d.current().canvas
    drag(view, [on_screen(view, p) for p in ((40, 20, 10), (40, 30, 20), (40, 40, 30))])
    assert len(c.sheet.strokes) == 1
    Gui.Selection.addSelection(obj)
    settle()                                                # (1.1: the tree shows the 3D view)
    Gui.runCommand("Croquis_EditSheet")                     # the 2D board, when wanted
    settle()
    assert sheet.active_board() is sheet.board_of(obj)
    # the sheet does not make the next grid bigger
    assert view3d.model_box(doc)[1][0] == pytest.approx(100, abs=0.1)


def test_sheet_after_sheet(doc, view):
    """From the bar of the drawing: another sheet, same tool; Esc goes back
    to the one drawn on."""
    QtCore, _g, _w, QtTest = qt()
    start()
    pos = hover(view, (40, 30, -20))
    drag(view, [pos, pos])
    process()
    first = view3d.current()
    first.canvas.set_tool("marker")
    first.canvas.set_color("#2060c0")
    first.add_sheet()
    process()
    assert view3d.current() is None and commands._grid_picker[0] is not None
    QtTest.QTest.keyClick(view.graphicsView().viewport(), QtCore.Qt.Key_Escape)
    process()
    assert view3d.current().obj_name == first.obj_name and len(sheets(doc)) == 1
    Gui.runCommand("Croquis_SheetOnGrid")                   # the toolbar does the same
    process()
    pos = hover(view, (50, 40, -20))                        # the line Y = 40
    drag(view, [pos, pos])
    process()
    now = view3d.current()
    assert len(sheets(doc)) == 2 and now.obj_name != first.obj_name
    assert (now.canvas.tool, now.canvas.current()["color"]) == ("marker", "#2060c0")


def test_plane_seen_from_its_edge(doc, view):
    view.viewTop()
    process()
    start()
    pos = hover(view, (40, 30, -20))
    drag(view, [pos, pos])
    process()
    lie = sheet.support_of(sheets(doc)[0])
    assert abs(view.getViewDirection().dot(App.Vector(*lie.normal))) == pytest.approx(1, abs=1e-3)
    assert view3d.current() is not None


def test_walls_follow_the_view_and_settings(doc, view):
    picker = start()
    from_above = picker.scene.thin[0].point.getNum()
    assert from_above > 20
    view.viewBottom()
    process()
    picker.follow()
    pos = hover(view, (30, 10, 60))                         # a cell of the ceiling
    assert (picker.target().family, picker.target().cell) == ("Z", True)
    drag(view, [pos, pos])
    (obj,) = sheets(doc)
    assert tuple(sheet.support_of(obj).normal) == pytest.approx((0, 0, -1))
    sheet.close_all_boards()
    picker = start()
    picker.step.setValue(10.0)
    picker.shapes.setCurrentIndex(picker.shapes.findData("Z"))
    assert picker.grid.step == 10 and prefs.get("GridShape") == "Z"
    assert prefs.get("GridStep") == 10


def test_cylinder_of_a_selected_face(doc, view):
    cyl = doc.addObject("Part::Cylinder", "Cylinder")
    cyl.Radius, cyl.Height = 25, 50
    cyl.Placement.Base = App.Vector(200, 100, 0)
    doc.recompute()
    try:
        view.viewTop()
        view.fitAll()
        Gui.Selection.clearSelection()
        Gui.Selection.addSelection(doc.Name, cyl.Name, "Face1")
        picker = start()
        assert picker.shape == "face" and 25 in picker.grid.radii
        assert prefs.get("GridShape") == "box"              # only for this time
        import math
        a = math.radians(37.5)
        pos = hover(view, (200 + 25 * math.cos(a), 100 + 25 * math.sin(a), 0))
        assert picker.target().family == "radius" and picker.target().value == 25
        drag(view, [pos, pos])
        process()
        (obj,) = sheets(doc)
        assert sheet.is_curved(obj) and sheet.board_of(obj) is not None
        assert view3d.current() is not None                 # drawn on in the 3D view
    finally:
        if view3d.current() is not None:
            view3d.current().stop()


def test_empty_document(doc, croquis_wb):
    App.setActiveDocument(doc.Name)
    picker = start()
    assert tuple(picker.grid.centre) == (0, 0, 0)
    pos = hover(capture.view_3d(doc), tuple(picker.grid.lo * (0, 0, 1)))    # X = 0 or Y = 0
    assert picker.target().value == 0
    drag(capture.view_3d(doc), [pos, pos])
    assert len(sheets(doc)) == 1


def test_body_and_sketch(doc, view):
    s = api.create_sheet_on_plane([50, 0, 20], [0, -1, 0], width_mm=100, height_mm=40, doc=doc)
    Gui.runCommand("PartDesign_Body")
    process()
    (body,) = [o for o in doc.Objects if o.TypeId == "PartDesign::Body"]
    assert Gui.activeWorkbench().name() == "CroquisWorkbench"
    Gui.Selection.clearSelection()
    Gui.Selection.addSelection(doc.getObject(s["name"]))
    Gui.runCommand("Croquis_SketchOnSelection")
    process()
    (sk,) = [o for o in doc.Objects if o.TypeId == "Sketcher::SketchObject"]
    assert sk in body.Group and Gui.ActiveDocument.getInEdit() is not None
    assert tuple(sk.getGlobalPlacement().Base) == pytest.approx((50, 0, 20))
    Gui.ActiveDocument.resetEdit()
    process()
    Gui.activateWorkbench("CroquisWorkbench")
    plane = [o for o in body.Origin.OriginFeatures if o.TypeId == "App::Plane"][0]
    Gui.Selection.clearSelection()
    Gui.Selection.addSelection(plane)                       # anything else: FreeCAD's command
    Gui.runCommand("Croquis_SketchOnSelection")
    process()
    second = [o for o in doc.Objects if o.TypeId == "Sketcher::SketchObject"][1]
    assert second.MapMode == "FlatFace"
    Gui.ActiveDocument.resetEdit()
    process()
    Gui.activateWorkbench("CroquisWorkbench")


def test_toolbar_order(doc, croquis_wb):
    """Structure first, drawing, notes, output; experimental last, so that
    showing it moves nothing."""
    def items():
        commands.refresh_workbench()
        return list(Gui.activeWorkbench().getToolbarItems()["Croquis"])
    plain = items()
    assert plain[:5] == ["Std_Part", "PartDesign_Body", "Croquis_SketchOnSelection",
                         "Croquis_Move", "Separator"]
    assert plain[5] == "Croquis_SheetOnGrid"
    side = plain.index("Croquis_EditSheet")
    assert plain[side + 1] == "Croquis_Draw3D"
    note = plain.index("Croquis_NewNotebookPage")
    assert plain[note + 1:note + 3] == ["Croquis_ScreenCapture", "Croquis_InsertTable"]
    assert plain[-1] != "Separator" and not set(plain) & set(commands.IN_SPACE)
    prefs.put("DrawInSpace", True)
    try:
        assert items() == plain + ["Separator", "Croquis_SheetFromLine", "Croquis_CurvedSheet",
                                   "Croquis_StrokesToCurves"]
    finally:
        prefs.put("DrawInSpace", False)
        commands.refresh_workbench()
    # every command has its place, and exists
    placed = [n for g in commands.GROUPS for n in g]
    known = Gui.listCommands()
    assert len(placed) == len(set(placed)) and set(placed) <= set(known)
    assert {n for n in known if n.startswith("Croquis_")} == \
        {n for n in placed if n.startswith("Croquis_")}
    assert set(commands.CONTEXT) <= set(placed)
