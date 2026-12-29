# SPDX-License-Identifier: LGPL-2.1-or-later
"""3D view: sheet from a line, curved sheets shown and reopened, drawing
directly on a sheet."""

import math

import FreeCAD as App
import FreeCADGui as Gui
import pytest
from conftest import process, qt

from freecad.croquis import api, capture, commands, curved, prefs, sheet, view3d

pytestmark = pytest.mark.gui

ARC = [[100 * math.cos(math.radians(a)), 100 * math.sin(math.radians(a)), 0]
       for a in range(180, 361, 10)]
UPRIGHT = [[0, -100, -60], [0, -100, 60]]
SPLINE = {"tool": "spline", "size": 4.0, "color": "#c02020",
          "points": [[60, 40], [150, 70], [240, 40]]}


@pytest.fixture
def in_space():
    prefs.put("DrawInSpace", True)
    commands.refresh_workbench()
    yield
    prefs.put("DrawInSpace", False)
    commands.refresh_workbench()


@pytest.fixture
def view(doc, croquis_wb, in_space):
    App.setActiveDocument(doc.Name)
    v = capture.view_3d(doc)
    v.setAnimationEnabled(False) if hasattr(v, "setAnimationEnabled") else None
    v.viewFront()
    process()
    yield v
    if view3d.current() is not None:
        view3d.current().stop()
    if commands._line_picker[0] is not None:
        commands._line_picker[0].stop()


def send(view, kind, x, y, button=None, buttons=None, mods=None):
    QtCore, QtGui, QtWidgets, _t = qt()
    left, none = QtCore.Qt.LeftButton, QtCore.Qt.NoButton
    pos = QtCore.QPointF(x, y)
    ev = QtGui.QMouseEvent(kind, pos, pos, none if button is None else button,
                           left if buttons is None else buttons,
                           QtCore.Qt.NoModifier if mods is None else mods)
    QtWidgets.QApplication.sendEvent(view.graphicsView().viewport(), ev)


def drag(view, points, mods=None):
    QtCore = qt()[0]
    E, left = QtCore.QEvent, QtCore.Qt.LeftButton
    send(view, E.MouseButtonPress, *points[0], button=left, mods=mods)
    for p in points[1:]:
        send(view, E.MouseMove, *p, mods=mods)
    send(view, E.MouseButtonRelease, *points[-1], button=left,
         buttons=QtCore.Qt.NoButton, mods=mods)


def on_screen(view, p):
    """Widget position of a point in space (orthographic camera;
    View3DInventor.getPointOnViewport is wrong in portrait views)."""
    vp = view.graphicsView().viewport()
    w, h = capture.view_size(view)
    plc, vis_w, vis_h = capture.camera_frame(view.getCamera(), w, h)
    q = plc.inverse().multVec(App.Vector(*[float(c) for c in p]))
    return (q.x / vis_w + 0.5) * vp.width(), (0.5 - q.y / vis_h) * vp.height()


def test_sheet_from_a_dragged_line(doc, view):
    QtCore = qt()[0]
    box = doc.addObject("Part::Box", "Box")
    box.Length = box.Width = box.Height = 100
    doc.recompute()
    view.viewFront()
    view.fitAll()
    process()
    Gui.runCommand("Croquis_SheetFromLine")
    process()
    picker = commands._line_picker[0]
    assert picker is not None
    a, b = on_screen(view, (10, 0, 50)), on_screen(view, (90, 0, 52))
    drag(view, [a, (a[0] + 2, a[1])])                       # a click: still waiting
    assert commands._line_picker[0] is picker
    drag(view, [a, b], mods=QtCore.Qt.ShiftModifier)        # Shift: level line
    process()
    assert commands._line_picker[0] is None
    (obj,) = [o for o in doc.Objects if sheet.is_sheet(o)]
    plc = obj.ImagePlane.Placement
    normal = plc.Rotation.multVec(App.Vector(0, 0, 1))
    assert (normal - App.Vector(0, 0, 1)).Length < 1e-3
    assert obj.ImagePlane.XSize.Value == pytest.approx(80, abs=2)
    assert plc.Base.y == pytest.approx(0, abs=1)            # at the depth of the model
    assert plc.Base.z == pytest.approx(50, abs=2)
    d = view.getViewDirection()                             # the view faces the sheet
    assert d.dot(normal) == pytest.approx(-1, abs=1e-3)
    assert sheet.board_of(obj) is not None
    # again, then Escape: cancelled
    Gui.runCommand("Croquis_SheetFromLine")
    _c, _g, _w, QtTest = qt()
    QtTest.QTest.keyClick(view.graphicsView().viewport(), QtCore.Qt.Key_Escape)
    assert commands._line_picker[0] is None


def red(view):
    """How much of the red stroke the 3D view shows (pixels)."""
    from imaging import to_array
    process(10)
    arr = to_array(capture.grab(view, 400, 300, "white")).astype(int)
    return int(((arr[:, :, 0] > 120) & (arr[:, :, 1] < 90) & (arr[:, :, 2] < 90)).sum())


def test_curved_sheet_shown_edited_and_reopened(doc, view, tmp_path):
    s = api.create_curved_sheet(ARC, UPRIGHT, dpi=72, doc=doc)
    obj = doc.getObject(s["name"])
    view.fitAll()
    if capture.grab(view, 64, 48, "white").isNull():
        pytest.skip("no OpenGL rendering here")
    assert red(view) == 0
    api.add_strokes(obj, [SPLINE], doc=doc)
    drawn = red(view)
    assert drawn > 100
    doc.undo()
    assert red(view) == 0                                   # the surface follows undo
    doc.redo()
    assert red(view) == pytest.approx(drawn, rel=0.02)
    box = obj.ViewObject.getBoundingBox()
    assert box.XLength == pytest.approx(200, abs=1) and box.ZLength == pytest.approx(120, abs=1)
    api.set_sheets_visible(doc, False)
    assert red(view) == 0
    api.set_sheets_visible(doc, True)
    path = str(tmp_path / "curved.FCStd")
    doc.saveAs(path)
    App.closeDocument(doc.Name)
    d = App.openDocument(path)
    try:
        process(20)
        again = d.getObject(s["name"])
        v = capture.view_3d(d)
        v.viewFront()
        v.fitAll()
        assert red(v) == pytest.approx(drawn, rel=0.1)
        assert again.ImagePlane.ViewObject.Visibility is False
        again.ShowSurface = False
        assert red(v) == pytest.approx(drawn, rel=0.1)
    finally:
        App.closeDocument(d.Name)


@pytest.mark.parametrize("curved", [False, True], ids=["flat", "curved"])
def test_draw_in_the_3d_view(doc, view, curved):
    QtCore, _g, _w, QtTest = qt()
    if curved:
        s = api.create_curved_sheet(ARC, UPRIGHT, dpi=72, doc=doc)
    else:
        s = api.create_sheet(doc, format="custom", width_mm=200, height_mm=120, plane="XZ",
                             dpi=72)
    obj = doc.getObject(s["name"])
    view.viewFront()
    view.fitAll()
    process()
    Gui.Selection.clearSelection()
    Gui.Selection.addSelection(obj)
    Gui.runCommand("Croquis_Draw3D")
    process()
    mode = view3d.current()
    assert mode is not None and mode.bar.isVisible()
    board = sheet.board_of(obj)
    c = board.canvas
    lie = sheet.support_of(obj)
    for tool in ("line", "marker", "spline"):
        c.set_tool(tool)
        c.tool_settings["spline"]["mode"] = "freehand"
        path = [(s["width_mm"] * (0.4 + 0.02 * i), s["height_mm"] * (0.3 + 0.02 * i))
                for i in range(11)]
        n = len(c.sheet.strokes)
        c.set_color("#c02020")
        c.set_size(6.0)
        before = red(view)
        drag(view, [on_screen(view, p) for p in lie.points(path)])
        assert len(c.sheet.strokes) == n + 1
        st = c.sheet.strokes[-1]
        assert st.tool == tool
        assert st.points[0][:2] == pytest.approx(path[0], abs=1.5)
        assert st.points[-1][:2] == pytest.approx(path[-1], abs=2.5)
        if tool == "line":
            assert red(view) > before + 20                  # at once in the 3D view
    vp = view.graphicsView().viewport()
    QtTest.QTest.keyClick(vp, QtCore.Qt.Key_Z, QtCore.Qt.ControlModifier)
    assert len(c.sheet.strokes) == 2                        # the board's undo
    QtTest.QTest.keyClick(vp, QtCore.Qt.Key_G)
    assert c.tool == "grease"
    drag(view, [(3, vp.height() - 3), (40, vp.height() - 40)])      # away from the sheet
    assert len(c.sheet.strokes) == 2
    QtTest.QTest.keyClick(vp, QtCore.Qt.Key_Escape)
    process()
    assert view3d.current() is None
    a, b = [on_screen(view, p) for p in lie.points([(100, 50), (120, 60)])]
    drag(view, [a, b])
    assert len(c.sheet.strokes) == 2                        # finished: the view is free
    sheet.close_board(obj)
    assert api.get_sheet(obj, doc=doc)["strokes"] == 2      # written into the document


def test_closing_the_board_ends_the_drawing(doc, view):
    obj = doc.getObject(api.create_sheet(doc, format="A5L", dpi=72)["name"])
    view3d.draw(obj)
    process()
    sheet.close_board(obj)
    process(10)
    assert view3d.current() is None
    view3d.draw(obj)
    Gui.activateWorkbench("PartWorkbench")                  # closes the boards
    process(10)
    assert view3d.current() is None


def test_curved_sheet_command(doc, view):
    import Part
    a = doc.addObject("Part::Feature", "CurveA")
    a.Shape = Part.Arc(App.Vector(-50, 0, 0), App.Vector(0, -30, 0),
                       App.Vector(50, 0, 0)).toShape()
    b = doc.addObject("Part::Feature", "CurveB")
    b.Shape = Part.Arc(App.Vector(0, -20, -40), App.Vector(0, -30, 0),
                       App.Vector(0, -20, 40)).toShape()
    doc.recompute()
    Gui.Selection.clearSelection()
    Gui.Selection.addSelection(doc.Name, a.Name, "Edge1")
    Gui.Selection.addSelection(doc.Name, b.Name)
    Gui.runCommand("Croquis_CurvedSheet")
    process()
    (obj,) = [o for o in doc.Objects if sheet.is_sheet(o)]
    assert sheet.is_curved(obj) and view3d.current() is not None
    view3d.current().stop()
    sheet.close_all_boards()
    api.add_strokes(obj, [SPLINE], doc=doc)
    Gui.Selection.clearSelection()
    Gui.Selection.addSelection(obj)
    Gui.runCommand("Croquis_StrokesToCurves")
    Gui.runCommand("Croquis_SheetToSurface")
    assert doc.getObject(obj.Name + "_Curves").Shape.Edges
    assert doc.getObject(obj.Name + "_Surface").Shape.Faces


def test_curved_sheet_from_two_sketched_splines(doc, view):
    """The splines drawn on two crossing sheets, selected in the tree."""
    top = api.create_sheet(doc, format="custom", width_mm=200, height_mm=200, plane="XY", dpi=72)
    side = api.create_sheet(doc, format="custom", width_mm=200, height_mm=200, plane="YZ",
                            dpi=72)
    api.add_strokes(top["name"], [{"tool": "spline",
                                   "points": [[20, 80], [100, 110], [180, 80]]}], doc=doc)
    board = sheet.open_board(doc.getObject(side["name"]))   # drawn, board still open
    process()
    from freecad.croquis import model
    from freecad.croquis.canvas import undo
    chain = [(95, 180, 1), (92, 150, 1), (90, 50, 1), (85, 20, 1)]
    board.canvas.undo_stack.push(undo.AddStroke(
        board.canvas, model.Stroke("spline", "#1b1b1d", 1.5, 1.0, "lines", chain)))
    group = sheet.container(doc)
    Gui.Selection.clearSelection()
    Gui.Selection.addSelection(doc.Name, group.Name, top["name"] + ".")
    Gui.Selection.addSelection(doc.Name, group.Name, side["name"] + ".")
    Gui.runCommand("Croquis_CurvedSheet")
    process()
    (obj,) = [o for o in doc.Objects if sheet.is_sheet(o) and sheet.is_curved(o)]
    box = obj.ViewObject.getBoundingBox()
    assert box.XLength == pytest.approx(160, abs=2) and box.ZLength == pytest.approx(160, abs=2)
    assert view3d.current() is not None


def surface_shown(obj):
    from pivy import coin
    return curved._first(obj.ViewObject.Proxy.scene, coin.SoSwitch).whichChild.getValue() \
        == coin.SO_SWITCH_ALL


def test_surface_hidden_once_the_drawing_is_done(doc, view):
    _c, _g, QtWidgets, _t = qt()
    obj = doc.getObject(api.create_curved_sheet(ARC, UPRIGHT, dpi=72, doc=doc)["name"])
    api.add_strokes(obj, [SPLINE], doc=doc)

    def entry():
        menu = QtWidgets.QMenu()
        obj.ViewObject.Proxy.setupContextMenu(obj.ViewObject, menu)
        return menu, [a for a in menu.actions() if a.isCheckable()][0]
    view.fitAll()
    drawn = red(view)
    assert surface_shown(obj)
    menu, action = entry()                                  # right click in the tree
    assert action.isChecked()
    action.trigger()
    assert obj.ShowSurface is False and not surface_shown(obj)
    assert red(view) == pytest.approx(drawn, rel=0.1)       # the drawing stays
    doc.undo()                                              # one step
    assert obj.ShowSurface is True and surface_shown(obj)
    doc.redo()
    assert obj.ShowSurface is False and not surface_shown(obj)
    menu, action = entry()
    assert not action.isChecked()
    api.add_strokes(obj, [dict(SPLINE, color="#2020c0")], doc=doc)
    assert not surface_shown(obj)                           # drawn again, still hidden
    mode = view3d.draw(obj)                                 # back while drawing...
    assert surface_shown(obj) and obj.ShowSurface is False
    mode.board.apply()
    assert surface_shown(obj)
    mode.stop()                                             # ...gone when finished
    assert not surface_shown(obj)
    menu = QtWidgets.QMenu()
    flat = doc.getObject(api.create_sheet(doc, format="A5L", dpi=72)["name"])
    flat.ViewObject.Proxy.setupContextMenu(flat.ViewObject, menu)
    assert not [a for a in menu.actions() if a.isCheckable()]


def test_drawing_in_space_is_a_preference(doc, croquis_wb):
    _c, _g, QtWidgets, _t = qt()

    def shown():
        process()
        wb = Gui.activeWorkbench()
        names = set(wb.getToolbarItems()["Croquis"])
        bar = [b for b in Gui.getMainWindow().findChildren(QtWidgets.QToolBar)
               if b.objectName() == "Croquis"][0]
        return names & set(commands.IN_SPACE), len(bar.actions()), \
            set(commands.offered(commands.CONTEXT)) & set(commands.IN_SPACE)

    def choose(on):
        page = prefs.PreferencePage()
        page.loadSettings()
        page.space.setChecked(on)
        page.saveSettings()
    api.create_sheet(doc, format="A5L", dpi=72)
    line = Gui.Command.get("Croquis_SheetFromLine")
    assert prefs.DEFAULTS["DrawInSpace"] is False
    none, few, context = shown()
    assert not none and not context and not line.isActive()
    choose(True)                                            # at once, no restart
    try:
        some, many, context = shown()
        assert len(some) == 3 and many == few + 4 and len(context) == 3     # + separator
        assert line.isActive()
        Gui.activateWorkbench("PartWorkbench")              # changed from elsewhere
        choose(False)
        Gui.activateWorkbench("CroquisWorkbench")
        assert shown() == (set(), few, set())
        choose(True)
        Gui.runCommand("Croquis_SheetFromLine")
        assert commands._line_picker[0] is not None
    finally:
        choose(False)
    assert commands._line_picker[0] is None and shown()[1] == few
    Gui.Selection.addSelection([o for o in doc.Objects if sheet.is_sheet(o)][0])
    assert Gui.Command.get("Croquis_Draw3D").isActive()     # always offered
