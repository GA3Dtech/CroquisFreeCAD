# -*- coding: utf-8 -*-
# SPDX-License-Identifier: LGPL-2.1-or-later
"""Move or rotate: FreeCAD's Transform tool from the Croquis toolbar."""

import FreeCAD as App
import FreeCADGui as Gui
import pytest
from conftest import process, qt
from test_grid_gui import settle
from test_pick_sheet_gui import ARC, UPRIGHT, click, level

from freecad.croquis import api, capture, commands, sheet, view3d

pytestmark = pytest.mark.gui


@pytest.fixture
def view(doc, croquis_wb):
    App.setActiveDocument(doc.Name)
    v = capture.view_3d(doc)
    v.viewTop()
    capture.stop_animation(v)
    process()
    yield v
    commands.stop_picking()
    if view3d.current() is not None:
        view3d.current().stop()
    Gui.getDocument(doc.Name).resetEdit()
    process(5)


def edited(doc):
    vobj = Gui.getDocument(doc.Name).getInEdit()
    return vobj.Object.Name if vobj is not None else None


def run():
    assert Gui.isCommandActive("Croquis_Move")
    Gui.runCommand("Croquis_Move")
    process(5)


def button(standard):
    """Press OK or Cancel of the Transform panel."""
    _c, _g, QtWidgets, _t = qt()
    boxes = [b for b in Gui.getMainWindow().findChildren(QtWidgets.QDialogButtonBox)
             if b.button(getattr(QtWidgets.QDialogButtonBox, standard)) is not None]
    boxes[-1].button(getattr(QtWidgets.QDialogButtonBox, standard)).click()
    process(5)


def test_sheet_selected_in_the_tree(doc, view):
    a = level(doc, 0, 0, "A")
    level(doc, 0, 50, "B")
    Gui.Selection.addSelection(a)                           # the sheet, not its image
    settle()
    undos = doc.UndoCount
    run()
    assert edited(doc) == a.ImagePlane.Name
    a.ImagePlane.Placement.Base = App.Vector(5, 6, 7)
    run()                                                   # again: finish, moved
    assert edited(doc) is None and not Gui.Control.activeDialog()
    assert view3d.moving() is None and view3d.current() is None
    assert tuple(sheet.support_of(a).points([(0, 0)])[0])[2] == pytest.approx(7)
    assert doc.UndoCount == undos + 1                       # one step
    doc.undo()
    assert a.ImagePlane.Placement.Base.z == 0


def test_from_the_drawing_and_back(doc, view):
    a = level(doc, 0, 0, "A")
    level(doc, 0, 50, "B")
    mode = view3d.draw(a)
    mode.canvas.set_tool("marker")
    process()
    mode.move_sheet()
    process(5)
    assert view3d.current() is None and edited(doc) == a.ImagePlane.Name
    a.ImagePlane.Placement.Base = App.Vector(0, 0, 20)
    button("Ok")
    mode = view3d.current()                                 # drawing goes on, there
    assert mode is not None and mode.obj_name == a.Name and mode.canvas.tool == "marker"
    assert mode.support.points([(1, 1)])[0][2] == pytest.approx(20)
    run()                                                   # the toolbar's: the sheet drawn on
    a.ImagePlane.Placement.Base = App.Vector(0, 0, 90)
    button("Cancel")
    assert a.ImagePlane.Placement.Base.z == pytest.approx(20)
    assert view3d.current().obj_name == a.Name


def test_nothing_selected_click_the_sheet(doc, view):
    level(doc, 0, 0, "Low")
    top = level(doc, 0, 40, "Top")
    view.fitAll()
    capture.stop_animation(view)
    process()
    run()
    assert view3d.picking() is not None and edited(doc) is None
    run()                                                   # again: cancelled
    assert view3d.picking() is None
    run()
    click(view, sheet.support_of(top).points([(50, 50)])[0])
    process(5)
    assert edited(doc) == top.ImagePlane.Name and view3d.current() is None
    Gui.runCommand("Croquis_SheetOnGrid")                   # another tool ends the move
    process(5)
    assert edited(doc) is None and commands._grid_picker[0] is not None


def test_objects_of_the_model(doc, view):
    level(doc, 0, 0, "A")
    body = doc.addObject("PartDesign::Body", "Body")
    box = doc.addObject("PartDesign::AdditiveBox", "PadBox")
    body.addObject(box)
    doc.recompute()
    Gui.Selection.addSelection(body, "PadBox.Face1")
    settle()
    run()
    assert edited(doc) == body.Name                         # a face: its body moves
    run()
    assert edited(doc) is None


def test_what_cannot_move(doc, view):
    lie = doc.getObject(api.create_curved_sheet(ARC, UPRIGHT, dpi=72, doc=doc)["name"])
    nb = api.create_notebook(doc)
    page = doc.getObject(api.add_notebook_page(nb["name"], dpi=72, doc=doc)["name"])
    for obj in (lie, page):
        Gui.Selection.clearSelection()
        Gui.Selection.addSelection(obj)
        settle()
        run()
        assert edited(doc) is None and view3d.moving() is None


def test_other_workbench(doc, view):
    """The tool goes on, without coming back to a drawing."""
    a = level(doc, 0, 0, "A")
    view3d.draw(a).move_sheet()
    process(5)
    Gui.activateWorkbench("PartWorkbench")
    process(5)
    assert edited(doc) == a.ImagePlane.Name and view3d.moving() is None
    Gui.getDocument(doc.Name).resetEdit()
    process(5)
    assert view3d.current() is None and sheet.board_of(a) is None
    Gui.activateWorkbench("CroquisWorkbench")


def test_document_closed_while_moving(croquis_wb):
    doc = App.newDocument("Croquis_move_close")
    a = level(doc, 0, 0, "A")
    view3d.draw(a).move_sheet()
    process(5)
    assert view3d.moving() is not None
    App.closeDocument(doc.Name)
    process(5)
    assert view3d.current() is None
    view3d.end_move()
    assert view3d.moving() is None
