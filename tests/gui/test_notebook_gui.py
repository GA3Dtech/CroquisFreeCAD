# SPDX-License-Identifier: LGPL-2.1-or-later
"""Notebook commands and Send to TechDraw in the FreeCAD GUI."""

import FreeCAD as App
import FreeCADGui as Gui
import pytest
from conftest import process, qt

from freecad.croquis import api, sheet, techdraw

pytestmark = pytest.mark.gui


def _select(*objs):
    Gui.Selection.clearSelection()
    for o in objs:
        Gui.Selection.addSelection(o)


def _notebooks(doc):
    return [o for o in doc.Objects if sheet.is_notebook(o)]


def test_new_notebook_page_command(doc, croquis_wb):
    App.setActiveDocument(doc.Name)
    _select()
    Gui.runCommand("Croquis_NewNotebookPage")             # no notebook yet: one is made
    process()
    (nb,) = _notebooks(doc)
    (p1,) = sheet.notebook_pages(nb)
    assert sheet.board_of(p1) is not None                  # board open on the page
    assert p1.ImagePlane.Visibility is False
    sheet.close_board(p1)
    other = doc.getObject(api.create_notebook(doc, label="Other")["name"])
    _select(p1)                                            # a page selected: its notebook
    Gui.runCommand("Croquis_NewNotebookPage")
    process()
    assert len(sheet.notebook_pages(nb)) == 2 and not sheet.notebook_pages(other)
    _select(other)
    Gui.runCommand("Croquis_NewNotebookPage")
    process()
    assert len(sheet.notebook_pages(other)) == 1


def test_move_to_notebook_and_back(doc, croquis_wb):
    App.setActiveDocument(doc.Name)
    s = doc.getObject(api.create_sheet(doc, format="A5L", dpi=72)["name"])
    _select(s)
    assert Gui.Command.get("Croquis_ShowIn3D").isActive() is False
    Gui.runCommand("Croquis_MoveToNotebook")
    process()
    nb = sheet.notebook_of(s)
    assert nb is not None and s.ImagePlane.Visibility is False
    _select(s)
    Gui.runCommand("Croquis_ShowIn3D")
    process()
    assert sheet.notebook_of(s) is None and s.ImagePlane.Visibility is True


def test_clipboard_picture_into_the_selected_notebook(doc, croquis_wb):
    _c, QtGui, QtWidgets, _t = qt()
    App.setActiveDocument(doc.Name)
    nb = doc.getObject(api.create_notebook(doc)["name"])
    img = QtGui.QImage(300, 200, QtGui.QImage.Format_RGB32)
    img.fill(QtGui.QColor(40, 120, 200))
    QtWidgets.QApplication.clipboard().setImage(img)
    _select(nb)
    Gui.runCommand("Croquis_NewSheetFromClipboard")
    process()
    (page,) = sheet.notebook_pages(nb)
    assert page.ImagePlane.Visibility is False
    assert api.get_sheet(page, doc=doc)["images"] == 1
    sheet.close_board(page)


def test_send_to_techdraw_command(doc, croquis_wb):
    if not techdraw.available():
        pytest.skip("no TechDraw module")
    _c, _g, QtWidgets, _t = qt()
    App.setActiveDocument(doc.Name)
    s = doc.getObject(api.create_sheet(doc, format="A5L", dpi=100, paper="white")["name"])
    _select(s)
    Gui.runCommand("Croquis_SendToTechDraw")
    process(20)
    (view,) = techdraw.views_of(s)
    page = techdraw.page_of(view)
    assert page is not None and view.Width == pytest.approx(210)
    # the page shown in the GUI draws the picture at its size in mm (10 scene
    # units per millimetre)
    pix = []
    for gv in Gui.getMainWindow().findChildren(QtWidgets.QGraphicsView):
        scene = gv.scene()
        if scene is None:
            continue
        pix += [it for it in scene.items() if isinstance(it, QtWidgets.QGraphicsPixmapItem)
                and not it.pixmap().isNull()]
    assert pix, "the TechDraw page was not opened"
    widths = [it.sceneBoundingRect().width() for it in pix]
    assert any(abs(w - 210 * techdraw.UNITS_PER_MM) < 2 for w in widths), widths


# ----------------------------------------------------------------------
#  Screen capture
# ----------------------------------------------------------------------
def _scene_picture(w=400, h=300):
    """A picture with a red square at (100, 50, 80 x 60)."""
    _c, QtGui, _w, _t = qt()
    img = QtGui.QImage(w, h, QtGui.QImage.Format_RGB32)
    img.fill(QtGui.QColor(255, 255, 255))
    p = QtGui.QPainter(img)
    p.fillRect(100, 50, 80, 60, QtGui.QColor(220, 20, 20))
    p.end()
    return img


def _drag(widget, a, b):
    QtCore, _g, _w, QtTest = qt()
    QtTest.QTest.mousePress(widget, QtCore.Qt.LeftButton, QtCore.Qt.NoModifier,
                            QtCore.QPoint(*a))
    QtTest.QTest.mouseMove(widget, QtCore.QPoint(*b))
    QtTest.QTest.mouseRelease(widget, QtCore.Qt.LeftButton, QtCore.Qt.NoModifier,
                              QtCore.QPoint(*b))
    process()


def test_region_picker_crops_and_cancels():
    QtCore, QtGui, _w, QtTest = qt()
    from freecad.croquis import screen
    got = []
    # a picture at twice the widget size (high DPI screen)
    pic = _scene_picture(800, 600)
    picker = screen.RegionPicker(pic, QtCore.QRect(0, 0, 400, 300), got.append)
    picker.show()
    process()
    _drag(picker, (10, 10), (12, 11))                       # a click: nothing yet
    assert got == [] and picker.isVisible()
    _drag(picker, (50, 25), (90, 55))
    (crop,) = got
    assert (crop.width(), crop.height()) == (80, 60)
    assert crop.devicePixelRatio() == pytest.approx(2.0)
    assert QtGui.QColor(crop.pixel(40, 30)).red() > 200     # the red square
    got.clear()
    picker = screen.RegionPicker(_scene_picture(), QtCore.QRect(0, 0, 400, 300), got.append)
    picker.show()
    process()
    QtTest.QTest.keyClick(picker, QtCore.Qt.Key_Escape)
    process()
    assert got == [None]


def test_grab_falls_back_on_freecad(monkeypatch):
    from freecad.croquis import screen
    _c, QtGui, _w, _t = qt()
    black = QtGui.QImage(64, 64, QtGui.QImage.Format_RGB32)
    black.fill(QtGui.QColor(0, 0, 0))
    assert screen.looks_empty(black) and not screen.looks_empty(_scene_picture())
    monkeypatch.setattr(screen, "grab_desktop", lambda: (black, None))
    img, geom, whole = screen.grab()                         # refused (Wayland)
    assert whole is False and not img.isNull()
    assert geom.width() == Gui.getMainWindow().width()


def test_screen_capture_to_a_notebook_page(doc, croquis_wb, monkeypatch):
    QtCore, _g, _w, _t = qt()
    from freecad.croquis import commands, screen
    App.setActiveDocument(doc.Name)
    monkeypatch.setattr(screen, "grab",
                        lambda: (_scene_picture(), QtCore.QRect(0, 0, 400, 300), True))
    _select()
    Gui.runCommand("Croquis_ScreenCapture")
    process()
    _drag(screen.pick_region.picker, (100, 50), (196, 98))  # 96 x 48 px
    (nb,) = _notebooks(doc)
    (page,) = sheet.notebook_pages(nb)
    assert page.SheetWidth.Value == pytest.approx(50)       # 96 px = 25.4 mm, 50 mm minimum
    assert api.get_sheet(page, doc=doc)["images"] == 1
    board = sheet.board_of(page)
    assert board is not None                                 # the page's board opens
    # a board active: the next capture goes onto it, at its size on screen
    Gui.runCommand("Croquis_ScreenCapture")
    process()
    # (QTest takes the point (0, 0) for the widget centre: start at (2, 2))
    _drag(screen.pick_region.picker, (2, 2), (50, 26))      # 48 x 24 px = 12.7 x 6.35 mm
    elems = board.canvas.sheet.images()
    assert len(elems) == 2
    assert elems[-1].w == pytest.approx(48 * 25.4 / 96, abs=0.05)
    assert commands.selected_notebook() is nb
