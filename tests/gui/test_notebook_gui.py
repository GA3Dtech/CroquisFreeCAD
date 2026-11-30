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
