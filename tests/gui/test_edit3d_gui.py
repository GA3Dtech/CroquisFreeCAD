# -*- coding: utf-8 -*-
# SPDX-License-Identifier: LGPL-2.1-or-later
"""Drawing in the 3D view: strokes edited there, shapes chosen from the bar."""

import FreeCAD as App
import FreeCADGui as Gui
import pytest
from conftest import process, qt
from test_pick_sheet_gui import ARC, UPRIGHT, frame, key, level
from test_supports_gui import drag, on_screen

from freecad.croquis import api, capture, commands, sheet, view3d

pytestmark = pytest.mark.gui

LINE = {"tool": "line", "size": 1.0, "points": [[20, 20], [80, 20]]}


@pytest.fixture
def view(doc, croquis_wb):
    App.setActiveDocument(doc.Name)
    v = capture.view_3d(doc)
    Gui.Selection.clearSelection()
    yield v
    commands.stop_picking()
    if view3d.current() is not None:
        view3d.current().stop()
    sheet.close_all_boards()


def start(view, obj, tool="edit"):
    frame(view)
    mode = view3d.draw(obj)
    mode.face()                                             # a pixel: less than 1 mm
    mode.canvas.set_tool(tool)
    process()
    return mode


def at(view, mode, *points):
    """Widget positions of sheet points."""
    return [on_screen(view, p) for p in mode.support.points(points)]


def shown(mode):
    return [mode.marks.dots[i][0].point.getNum() for i in (0, 1)]


@pytest.mark.parametrize("zoom", [0.1, 8.0])
def test_move_and_reshape_a_stroke(doc, view, zoom):
    """Whatever the zoom of the board behind, pixels are those of the view."""
    obj = level(doc, 0, 0, "A", [LINE])
    mode = start(view, obj)
    mode.canvas.set_zoom(zoom)
    strokes = mode.canvas.sheet.strokes
    (x, y), = at(view, mode, (50, 20))
    drag(view, [(x, y + 4)])                                # 4 pixels beside: selected
    assert mode.canvas.selection() is strokes[0] and shown(mode) == [2, 2]
    drag(view, [(x, y + 40)])                               # 40 pixels: nothing there
    assert mode.canvas.selection() is None and shown(mode) == [0, 0]
    drag(view, at(view, mode, (50, 20), (50, 30), (50, 40)))        # the stroke itself
    a, b = strokes[0].points[0], strokes[0].points[-1]
    assert a[:2] == pytest.approx((20, 40), abs=1) and b[:2] == pytest.approx((80, 40), abs=1)
    drag(view, at(view, mode, (80, 40), (85, 50), (90, 60)))        # its end
    a, b = strokes[0].points[0], strokes[0].points[-1]
    assert a[:2] == pytest.approx((20, 40), abs=1) and b[:2] == pytest.approx((90, 60), abs=1)
    assert mode.canvas.selection() is strokes[0] and mode.lifted is None
    key(view, "Key_Escape")                                 # unselect, then finish
    assert view3d.current() is mode and mode.canvas.selection() is None
    mode.canvas.undo_stack.undo()
    mode.canvas.undo_stack.undo()
    assert strokes[0].points[0][:2] == pytest.approx((20, 20), abs=0.01)
    key(view, "Key_Escape")
    assert view3d.current() is None and mode.canvas.reach == 1.0


def test_control_point_beside_the_sheet(doc, view):
    obj = level(doc, 0, 0, "A", [LINE])
    mode = start(view, obj)
    view3d.camera_node(view).height = 200
    process()
    strokes = mode.canvas.sheet.strokes
    drag(view, at(view, mode, (50, 20)))
    drag(view, at(view, mode, (80, 20), (100, 20), (120, 20)))      # out of its 100 mm
    assert strokes[0].points[-1][0] == pytest.approx(120, abs=1)
    drag(view, at(view, mode, (120, 20), (100, 30), (90, 30)))      # and back
    assert strokes[0].points[-1][:2] == pytest.approx((90, 30), abs=1)


def test_delete_only_the_stroke(doc, view):
    obj = level(doc, 0, 0, "A", [LINE])
    mode = start(view, obj)
    objects = len(doc.Objects)
    Gui.Selection.addSelection(obj)
    key(view, "Key_Delete")                                 # no stroke selected: nothing
    assert len(doc.Objects) == objects and len(mode.canvas.sheet.strokes) == 1
    drag(view, at(view, mode, (50, 20)))
    key(view, "Key_Delete")
    assert not mode.canvas.sheet.strokes and shown(mode) == [0, 0]
    assert len(doc.Objects) == objects


def test_curved(doc, view):
    obj = doc.getObject(api.create_curved_sheet(ARC, UPRIGHT, dpi=72, doc=doc)["name"])
    api.add_strokes(obj, [{"tool": "line", "size": 2.0, "points": [[130, 40], [180, 40]]}],
                    doc=doc)
    mode = view3d.draw(obj)
    view.viewFront()
    capture.stop_animation(view)
    view.fitAll()
    capture.stop_animation(view)
    process()
    mode.canvas.set_tool("edit")
    drag(view, at(view, mode, (155, 40), (155, 50), (155, 60)))
    a = mode.canvas.sheet.strokes[0].points[0]
    assert a[:2] == pytest.approx((130, 60), abs=1.5) and shown(mode) == [2, 2]


def test_shapes_from_the_bar(doc, view):
    _c, _g, QtWidgets, _t = qt()
    a, b = level(doc, 0, 0, "A"), level(doc, 150, 0, "B")
    mode = start(view, a, "pencil")
    (button,) = [w for w in mode.bar.findChildren(QtWidgets.QToolButton)
                 if w.menu() is not None and len(w.menu().actions()) == 4]
    assert button.popupMode() == QtWidgets.QToolButton.InstantPopup
    canvas = mode.canvas
    for i, kind in enumerate(("circle", "ellipse", "rect", "arc")):
        button.menu().actions()[i].trigger()
        assert canvas.tool == "shape"
        drag(view, at(view, mode, (20, 20), (40, 40), (60, 50)))
        assert canvas.sheet.strokes[-1].params["shape"]["kind"] == kind
    canvas.set_tool("edit")
    drag(view, at(view, mode, (20, 20)))                    # an end of the arc
    assert shown(mode) == [3, 0]
    drag(view, at(view, mode, (20, 20), (15, 30), (10, 40)))
    arc = canvas.sheet.strokes[-1].params["shape"]
    assert (arc["x0"], arc["y0"]) == pytest.approx((10, 40), abs=1)
    canvas.set_tool("shape")
    icon = mode.board.tool_actions["shape"].icon().pixmap(20, 20).toImage()
    mode = view3d.draw(b, canvas)                           # the next sheet: same shape
    assert mode.canvas.tool == "shape"
    assert mode.canvas.tool_settings["shape"]["kind"] == "arc"
    assert mode.board.tool_actions["shape"].icon().pixmap(20, 20).toImage() == icon


def test_text_and_empty_sheet(doc, view):
    a, b = level(doc, 0, 0, "A"), level(doc, 150, 0, "B")
    text = api.add_text(a, "Hello", 30, 30, size_mm=10, doc=doc)
    mode = start(view, a)
    drag(view, at(view, mode, (35, 35), (45, 45), (55, 45)))
    (e,) = mode.canvas.sheet.elements
    assert (e.x, e.y) == pytest.approx((50, 40), abs=1), text
    assert shown(mode)[0] == 1
    mode = view3d.draw(b, mode.canvas)
    assert mode.canvas.tool == "pencil"                     # nothing to edit there: draw
