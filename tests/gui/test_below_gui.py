# SPDX-License-Identifier: LGPL-2.1-or-later
"""Light table of the drawing board: sketches and model below the sheet."""

import FreeCAD as App
import FreeCADGui as Gui
import pytest
from conftest import process, qt
from imaging import to_array

from freecad.croquis import api, capture, prefs, sheet

pytestmark = pytest.mark.gui

KEYS = ("SeeBelow", "SeeSketches", "SeeModel", "SeeFront", "SeeStrength")


def line(x0, y0, x1, y1, color="#ff0000"):
    return {"tool": "line", "size": 4.0, "color": color, "points": [[x0, y0], [x1, y1]]}


@pytest.fixture
def scene(doc, croquis_wb):
    """A white sheet on XY; 30 mm under it a white sheet with a red line; a
    box under it on the left, another over it on the right."""
    App.setActiveDocument(doc.Name)
    low = api.create_sheet_on_plane([0, 0, -30], [0, 0, 1], [0, 1, 0], 200, 100, dpi=72,
                                    paper="white", doc=doc)
    api.add_strokes(low["name"], [line(148, 20, 148, 130)], doc=doc)
    top = api.create_sheet_on_plane([0, 0, 0], [0, 0, 1], [0, 1, 0], 200, 100, dpi=72,
                                    paper="white", doc=doc)
    for name, x, z in (("Under", -80, -60), ("Over", 40, 10)):
        b = doc.addObject("Part::Box", name)
        b.Length = b.Width = b.Height = 40
        b.Placement.Base = App.Vector(x, -20, z)
    doc.recompute()
    yield doc.getObject(low["name"]), doc.getObject(top["name"])
    sheet.close_all_boards()
    for k in KEYS:
        prefs.put(k, prefs.DEFAULTS[k])


def seen(board, x, y):
    """RGB on the board at a point given in mm of space."""
    board.see_below()
    img = board.canvas.compositor.image
    c = img.pixelColor(int((0.5 + x / 200.0) * img.width()),
                       int((0.5 - y / 100.0) * img.height()))
    return c.red(), c.green(), c.blue()


WHITE = (255, 255, 255)


def test_sketches_and_model_below(doc, scene):
    low, top = scene
    view = capture.view_3d(doc)
    if capture.grab(view, 64, 48, "white").isNull():
        pytest.skip("no OpenGL rendering here")
    file = to_array(sheet_image(top)).copy()
    camera = view.getCameraOrientation()
    Gui.getDocument(doc.Name).Modified = False
    board = sheet.open_board(top)
    assert board.below_action.isEnabled() and board.below_action.isChecked()    # by default
    r, g, b = seen(board, 0, 0)
    assert r > 240 and g < 190 and b < 190                  # the red line, through both papers
    assert max(seen(board, -60, 0)) < 245                   # the box under the sheet
    assert seen(board, 60, 0) == WHITE                      # not the one over it
    assert seen(board, -10, 0) == WHITE                     # nor the paper of the other sheet
    board.below_choices["SeeModel"].trigger()
    assert seen(board, -60, 0) == WHITE and seen(board, 0, 0)[1] < 190
    board.below_choices["SeeSketches"].trigger()
    assert seen(board, 0, 0) == WHITE
    board.below_choices["SeeSketches"].trigger()
    # only a help of the board: same document, view and picture
    assert Gui.getDocument(doc.Name).Modified is False
    assert view.getCameraOrientation().isSame(camera, 1e-6)
    assert all(o.ViewObject.Visibility for o in doc.Objects if o.Name in ("Under", "Over"))
    board.apply()
    assert (to_array(sheet_image(top)) == file).all()


def sheet_image(obj):
    qt_gui = qt()[1]
    return qt_gui.QImage(obj.ImagePlane.ImageFile)


def test_switch_and_key(doc, scene):
    QtCore, _g, _w, QtTest = qt()
    _low, top = scene
    prefs.put("SeeModel", False)
    board = sheet.open_board(top)
    process()
    assert seen(board, 0, 0)[1] < 190
    board.canvas.setFocus()
    QtTest.QTest.keyClick(board.canvas, QtCore.Qt.Key_X)
    assert not board.below_action.isChecked() and prefs.get("SeeBelow") is False
    assert seen(board, 0, 0) == WHITE
    sheet.close_board(top)
    board = sheet.open_board(top)                           # remembered
    assert not board.below_action.isChecked() and seen(board, 0, 0) == WHITE
    board.below_action.trigger()
    assert seen(board, 0, 0)[1] < 190


def test_follows_the_other_sheets(doc, scene):
    from freecad.croquis import model
    from freecad.croquis.canvas import undo
    low, top = scene
    prefs.put("SeeModel", False)
    under = sheet.open_board(low)
    c = under.canvas
    c.undo_stack.push(undo.AddStroke(c, model.Stroke(
        "line", "#0000ff", 4.0, 1.0, "lines",
        [(200, 20, 1), (200, 60, 1), (200, 100, 1), (200, 130, 1)])))
    board = sheet.open_board(top)                           # the other board is still open
    x = (200 / 297.0 - 0.5) * 200
    r, _g, b = seen(board, x, 0)
    assert b > 240 and r < 190
    api.set_sheets_visible(doc, False)
    assert seen(board, x, 0) == WHITE                       # hidden in the 3D view: hidden here
    api.set_sheets_visible(doc, True)
    # shown by itself when the board comes back to the front
    board.canvas.compositor.backdrop = None
    sheet.open_board(low)
    sheet.open_board(top)
    import time
    end = time.time() + 2
    while board.canvas.compositor.backdrop is None and time.time() < end:
        process()
        time.sleep(0.01)
    assert board.canvas.compositor.backdrop is not None


def test_model_not_twice_with_the_guide(doc, scene, monkeypatch):
    _low, top = scene
    calls = []
    real = capture.capture_below
    monkeypatch.setattr(capture, "capture_below", lambda *a: calls.append(1) or real(*a))
    api.capture_underlay(top, style="edges", doc=doc)
    board = sheet.open_board(top)
    board.see_below()
    assert not calls
    board.canvas.set_layer("underlay", visible=False)
    board.see_below()
    assert calls


def test_sketcher_sketches(doc, scene):
    """Clear lines whatever their colour, even inside the model."""
    import Part
    _low, top = scene
    prefs.put("SeeModel", False)
    body = doc.addObject("PartDesign::Body", "Body")
    sk = body.newObject("Sketcher::SketchObject", "Sk")
    sk.addGeometry(Part.LineSegment(App.Vector(-60, -40, 0), App.Vector(-60, 40, 0)), False)
    body.Placement.Base = App.Vector(-20, 0, -40)       # inside the box: x = -80
    sk.ViewObject.LineColor = (1.0, 1.0, 1.0)
    doc.recompute()
    board = sheet.open_board(top)
    r, _g, b = seen(board, -80, 0)
    assert r < 150 and b > 200
    prefs.put("SeeModel", True)
    r, _g, b = seen(board, -80, 0)
    assert r < 150 and b > 180
    prefs.put("SeeModel", False)
    body.ViewObject.Visibility = False                  # hidden with its body
    assert seen(board, -80, 0) == WHITE
    body.ViewObject.Visibility = True
    body.Placement.Base = App.Vector(-20, 0, 40)        # before the sheet
    assert seen(board, -80, 0) == WHITE
    board.below_choices["SeeFront"].trigger()
    assert seen(board, -80, 0)[0] < 150


def test_in_front_too(doc, scene):
    low, top = scene
    if capture.grab(capture.view_3d(doc), 64, 48, "white").isNull():
        pytest.skip("no OpenGL rendering here")
    board = sheet.open_board(top)
    assert seen(board, 60, 0) == WHITE
    board.below_choices["SeeFront"].trigger()
    assert max(seen(board, 60, 0)) < 245                    # the box over the sheet
    sheet.close_board(top)
    board = sheet.open_board(low)                           # everything is over this one
    api.add_strokes(top.Name,
                    [line(200, 20, 200, 130, "#0000ff")], doc=doc)
    x = (200 / 297.0 - 0.5) * 200
    assert seen(board, x, 0)[0] < 190
    board.below_choices["SeeFront"].trigger()
    assert seen(board, x, 0) == WHITE


def test_strength(doc, scene):
    prefs.put("SeeModel", False)
    board = sheet.open_board(scene[1])
    assert seen(board, 0, 0)[1] < 100                       # clear by default
    calls = []
    real, board.on_below = board.on_below, lambda b: calls.append(1) or real(b)

    def green():
        img = board.canvas.compositor.image
        return img.pixelColor(img.width() // 2, img.height() // 2).green()

    board.below_strength.setValue(100)
    assert green() < 20 and prefs.get("SeeStrength") == 100
    board.below_strength.setValue(0)                        # never down to nothing
    assert prefs.get("SeeStrength") == prefs.SEE_MIN and 190 < green() < 215
    assert not calls                                        # live: no new picture


def test_scrolling_the_preferences(croquis_wb):
    QtCore, QtGui, QtWidgets, _t = qt()
    page = prefs.PreferencePage()
    page.loadSettings()
    spin = page.see_strength
    value = spin.value()
    p = QtCore.QPointF(5, 5)
    event = QtGui.QWheelEvent(p, p, QtCore.QPoint(), QtCore.QPoint(0, -120), QtCore.Qt.NoButton,
                              QtCore.Qt.NoModifier, QtCore.Qt.NoScrollPhase, False)
    QtWidgets.QApplication.sendEvent(spin, event)
    assert spin.value() == value and not event.isAccepted()     # left to the page


def test_not_offered(doc, croquis_wb):
    c = api.create_sheet_on_cylinder([0, 0, 0], [0, 0, 1], 40, 60, dpi=72, doc=doc)
    nb = api.create_notebook(doc)
    page = api.add_notebook_page(nb["name"], dpi=72, doc=doc)
    for s in (c, page):
        board = sheet.open_board(doc.getObject(s["name"]))
        assert not board.below_action.isEnabled()
        board.see_below()
        assert board.canvas.compositor.backdrop is None


def test_switch_beside_the_tools(doc, scene):
    """Within reach on a narrow window (not in the toolbar's overflow)."""
    board = sheet.open_board(scene[1])
    widgets = [board.toolbar.widgetForAction(a) for a in board.toolbar.actions()]
    button = board.toolbar.widgetForAction(board.below_action)
    assert widgets.index(button) < widgets.index(board.color_btn)


def test_the_whole_button_switches(doc, scene):
    """The menu has its own button: no arrow over the switch, nor over the
    shapes' button."""
    QtCore, _g, _w, QtTest = qt()
    prefs.put("SeeModel", False)
    board = sheet.open_board(scene[1])
    process()
    bar = board.toolbar
    for action, arrow in ((board.below_action, board.below_arrow),
                          (board.tool_actions["shape"], board.shape_arrow)):
        button = bar.widgetForAction(action)
        assert button.menu() is None and arrow.menu() is not None
        assert 0 <= arrow.x() - button.geometry().right() < 12      # side by side
        assert button.width() >= bar.iconSize().width()
    button = bar.widgetForAction(board.below_action)
    for x in (2, button.width() // 2, button.width() - 3):          # up to its right edge
        was = board.below_action.isChecked()
        QtTest.QTest.mouseClick(button, QtCore.Qt.LeftButton, QtCore.Qt.NoModifier,
                                QtCore.QPoint(x, button.height() - 4))
        assert board.below_action.isChecked() is not was


def test_a_choice_switches_it_on(doc, scene):
    prefs.put("SeeModel", False)
    prefs.put("SeeSketches", False)
    prefs.put("SeeBelow", False)
    board = sheet.open_board(scene[1])
    board.below_choices["SeeSketches"].trigger()
    assert board.below_action.isChecked() and prefs.get("SeeBelow") is True
    assert seen(board, 0, 0)[1] < 100
    board.below_action.trigger()
    board.below_choices["SeeSketches"].trigger()            # unticked: stays off
    assert not board.below_action.isChecked()
    board.below_choices["SeeSketches"].setChecked(True)
    board.below_action.trigger()
    board.below_strength.setValue(50)
    assert board.below_action.isChecked() and seen(board, 0, 0)[1] < 150
