# SPDX-License-Identifier: LGPL-2.1-or-later
"""Drawing in the 3D view: the sheet is chosen in the view, before and
while drawing."""

import FreeCAD as App
import FreeCADGui as Gui
import pytest
from conftest import process, qt
from test_supports_gui import ARC, UPRIGHT, drag, on_screen, send

from freecad.croquis import api, capture, commands, sheet, view3d

pytestmark = pytest.mark.gui


@pytest.fixture
def view(doc, croquis_wb):
    App.setActiveDocument(doc.Name)
    v = capture.view_3d(doc)
    v.viewTop()
    capture.stop_animation(v)
    process()
    Gui.Selection.clearSelection()
    yield v
    commands.stop_picking()
    if view3d.current() is not None:
        view3d.current().stop()
    sheet.close_all_boards()


def level(doc, x, z, label, strokes=(), paper="transparent"):
    """Level sheet, 100 x 80 mm, seen from the top."""
    s = api.create_sheet_on_plane([x, 0, z], [0, 0, 1], [0, 1, 0], 100, 80, dpi=72,
                                  paper=paper, label=label, doc=doc)
    if strokes:
        api.add_strokes(s["name"], list(strokes), doc=doc)
    return doc.getObject(s["name"])


def frame(view):
    view.viewTop()
    capture.stop_animation(view)
    view.fitAll()
    capture.stop_animation(view)
    process()


def hover(view, p):
    QtCore = qt()[0]
    send(view, QtCore.QEvent.MouseMove, *on_screen(view, p), buttons=QtCore.Qt.NoButton)


def click(view, p):
    drag(view, [on_screen(view, p)])
    process()


def key(view, k):
    QtCore, _g, _w, QtTest = qt()
    QtTest.QTest.keyClick(view.graphicsView().viewport(), getattr(QtCore.Qt, k))
    process()


def test_click_the_sheet_then_draw(doc, view):
    a, b = level(doc, 0, 0, "Side"), level(doc, 150, 0, "Top")
    frame(view)
    assert Gui.Command.get("Croquis_Draw3D").isActive()     # nothing selected
    Gui.runCommand("Croquis_Draw3D")
    pick = view3d.picking()
    assert pick is not None and view3d.current() is None and pick.bar.isVisible()
    hover(view, (150, 0, 0))
    assert pick.tag.isVisible() and pick.tag.text() == "Top"
    hover(view, (75, 0, 0))                                 # between them
    assert not pick.tag.isVisible() and pick.target() is None
    drag(view, [on_screen(view, (150, 0, 0)), on_screen(view, (180, 0, 0))])
    assert view3d.picking() is pick                         # a drag takes nothing
    click(view, (150, 0, 0))
    mode = view3d.current()
    assert view3d.picking() is None and mode.obj_name == b.Name
    assert pick.widget is None                              # nothing kept of the view
    assert mode.canvas.sheet.strokes == []                  # the click left no mark
    drag(view, [on_screen(view, (x, 0, 0)) for x in (130, 140, 150, 160)])
    assert len(mode.canvas.sheet.strokes) == 1
    assert sheet.board_of(a) is None


def test_another_sheet_while_drawing(doc, view):
    a, b = level(doc, 0, 0, "Side"), level(doc, 150, 0, "Top")
    frame(view)
    mode = view3d.draw(a)
    mode.canvas.set_tool("marker")
    mode.canvas.set_color("#c02020")
    mode.canvas.set_size(7.0)
    drag(view, [on_screen(view, (x, 0, 0)) for x in (-20, 0, 20)])
    hover(view, (0, 10, 0))
    assert not mode.tag.isVisible()
    hover(view, (150, 0, 0))
    assert mode.tag.isVisible() and mode.tag.text() == "Top"
    drag(view, [on_screen(view, (150, 0, 0)), on_screen(view, (170, 20, 0))])
    process()
    assert view3d.current() is mode                         # a drag is the view's
    click(view, (150, 0, 0))
    now = view3d.current()
    assert now is not mode and now.obj_name == b.Name and not mode.active
    assert not Gui.Selection.getSelection()
    cur = now.canvas.current()
    assert (now.canvas.tool, cur["color"], cur["size"]) == ("marker", "#c02020", 7.0)
    drag(view, [on_screen(view, (x, 5, 0)) for x in (130, 150, 170)])
    assert len(now.canvas.sheet.strokes) == 1 == len(mode.canvas.sheet.strokes)
    click(view, (0, 20, 0))                                 # and back, same board
    assert view3d.current().obj_name == a.Name
    assert view3d.current().canvas is mode.canvas
    assert len(mode.canvas.sheet.strokes) == 1
    # sheets made, moved and deleted meanwhile
    c = level(doc, 0, 150, "New")
    c.ImagePlane.Placement.Base = App.Vector(150, 0, 60)
    doc.recompute()
    hover(view, (150, -25, 0))
    assert view3d.current().tag.text() == "New"
    doc.removeObject(c.Name)
    hover(view, (150, -25, 0))
    assert view3d.current().tag.text() == "Top"


def test_sheets_one_over_the_other(doc, view):
    line = {"tool": "line", "size": 2.0, "color": "#c02020"}

    def at(stroke, y):
        """Across the sheet at a height of the view (sheets are 297 wide)."""
        return dict(stroke, points=[[x * 2.97, (40 - y) * 2.97] for x in (20, 80)])
    low = level(doc, 0, 0, "Low", [at(line, 20)])
    mid = level(doc, 0, 30, "Mid", [at(line, -20)])
    top = level(doc, 0, 60, "Top")
    frame(view)
    mode = view3d.draw(top)
    key(view, "Key_Tab")
    pick = view3d.picking()
    assert pick is not None and view3d.current() is None and not mode.active

    def names():
        return [pick.sheets.labels[i] for i in pick.found]
    hover(view, (0, 0, 0))
    assert names() == ["Top", "Mid", "Low"]                 # nearest first
    assert pick.tag.text().startswith("Top  (1/3")
    hover(view, (0, 20, 0))
    assert names()[0] == "Low"                              # the stroke seen there
    hover(view, (0, -21.2, 0))                              # close to a stroke is enough
    assert names()[0] == "Mid"
    hover(view, (0, 0, 0))
    key(view, "Key_Tab")
    assert pick.tag.text().startswith("Mid  (2/3")
    hover(view, (1, 0, 0))                                  # kept while the pen shakes
    assert pick.tag.text().startswith("Mid")
    click(view, (1, 0, 0))
    assert view3d.current().obj_name == mid.Name
    key(view, "Key_Tab")
    key(view, "Key_Escape")                                 # back to the same sheet
    assert view3d.picking() is None and view3d.current().obj_name == mid.Name
    key(view, "Key_Escape")
    assert view3d.current() is None
    assert low is not None
    # an opaque paper hides what is under it
    api.set_paper(top, "white", doc=doc)
    pick = view3d.pick_sheet(doc)
    hover(view, (0, 20, 0))
    assert names()[0] == "Top"
    key(view, "Key_Escape")
    assert view3d.picking() is None and view3d.current() is None


def test_curved_hidden_and_notebook(doc, view):
    flat = level(doc, 300, 0, "Flat")
    lie = doc.getObject(api.create_curved_sheet(ARC, UPRIGHT, dpi=72, doc=doc)["name"])
    nb = api.create_notebook(doc)
    page = api.add_notebook_page(nb["name"], dpi=72, doc=doc)
    assert {o.Name for o in view3d.drawable_sheets(doc)} == {flat.Name, lie.Name}
    assert page["name"] not in {o.Name for o in view3d.drawable_sheets(doc)}
    view.viewFront()
    capture.stop_animation(view)
    view.fitAll()
    capture.stop_animation(view)
    pick = view3d.pick_sheet(doc)
    spot = sheet.support_of(lie).points([(50, 50)])[0]
    hover(view, spot)
    assert pick.tag.text() == lie.Label
    click(view, spot)
    assert view3d.current().obj_name == lie.Name
    view3d.current().stop()
    sheet.close_all_boards()
    sheet.set_shown(lie, False)
    view3d.show_view(view)
    process()
    Gui.runCommand("Croquis_Draw3D")                        # only one left: no question
    assert view3d.picking() is None and view3d.current().obj_name == flat.Name


def test_picking_ends_with_the_command_or_workbench(doc, view):
    level(doc, 0, 0, "A")
    level(doc, 0, 50, "B")
    Gui.runCommand("Croquis_Draw3D")
    assert view3d.picking() is not None
    Gui.runCommand("Croquis_Draw3D")
    assert view3d.picking() is None
    Gui.runCommand("Croquis_Draw3D")
    Gui.runCommand("Croquis_SheetOnGrid")
    assert view3d.picking() is None and commands._grid_picker[0] is not None
    commands.stop_picking()
    Gui.runCommand("Croquis_Draw3D")
    Gui.activateWorkbench("PartWorkbench")
    process()
    assert view3d.picking() is None
    Gui.activateWorkbench("CroquisWorkbench")


def test_perspective(doc, view):
    level(doc, 0, 0, "Low")
    level(doc, 0, 40, "Top")
    view.setCameraType("Perspective")
    try:
        frame(view)
        pick = view3d.pick_sheet(doc)
        vp = view.graphicsView().viewport()
        QtCore = qt()[0]
        send(view, QtCore.QEvent.MouseMove, vp.width() / 2.0, vp.height() / 2.0,
             buttons=QtCore.Qt.NoButton)
        assert [pick.sheets.labels[i] for i in pick.found] == ["Top", "Low"]
        pick.stop()
    finally:
        view.setCameraType("Orthographic")
