# SPDX-License-Identifier: LGPL-2.1-or-later
"""Spreadsheet tables on the board: insert panel, edit tool, element
panel, written into the document."""

import FreeCAD as App
import FreeCADGui as Gui
import pytest
from conftest import process
from test_gui import drag

from freecad.croquis import api, panels, qml_host, sheet

pytestmark = pytest.mark.gui


@pytest.fixture
def ss(doc):
    s = doc.addObject("Spreadsheet::Sheet", "Spreadsheet")
    for addr, v in (("A1", "Part"), ("B1", "Length"), ("A2", "Arm"), ("B2", "=25mm"),
                    ("A3", "Pin"), ("B3", "=8mm")):
        s.set(addr, v)
    doc.recompute()
    return s


def test_insert_table_on_the_board(doc, croquis_wb, ss, monkeypatch):
    App.setActiveDocument(doc.Name)
    obj = doc.getObject(api.create_sheet(doc, format="A4L", dpi=72, paper="white")["name"])
    board = sheet.open_board(obj)
    process()
    m = panels.table_model(doc, board=board)
    assert m.v["spreadsheet"] == "Spreadsheet" and m.v["range"] == "A1:B3"
    assert m.set("range", "A1:B2") and m.accept(), m.error
    c = board.canvas
    (t,) = c.sheet.tables()
    # (decimals as FreeCAD shows quantities: "25 mm" or "25.00 mm")
    assert t.range == "A1:B2" and t.cells[1][1]["t"] in ("25 mm", "25.00 mm")
    # select it with the edit tool and move it
    c.set_tool("edit")
    centre = c.to_widget((t.x + t.w / 2, t.y + t.h / 2))
    drag(c, [(centre.x(), centre.y()), (centre.x(), centre.y())])
    assert c.selected_table() is t
    target = c.to_widget((t.x + t.w / 2 + 20, t.y + t.h / 2))
    drag(c, [(centre.x(), centre.y()), (target.x(), target.y())])
    moved = c.sheet.tables()[0]
    assert moved.x == pytest.approx(t.x + 20, abs=0.5)
    # the element panel: other cells, width kept
    pm = panels.image_model(c)
    assert pm.set("range", "A1:B3"), pm.error
    t3 = c.sheet.tables()[0]
    assert len(t3.rows) == 3 and t3.w == pytest.approx(moved.w)
    assert not pm.set("range", "nonsense")
    # written into the document, values read again from the spreadsheet
    ss.set("A3", "Bolt")
    doc.recompute()
    sheet.close_board(obj)
    (saved,) = api.list_tables(obj, doc=doc)
    assert saved["cells"][2][0]["t"] == "Bolt"


def test_insert_table_command_without_board(doc, croquis_wb, ss, monkeypatch):
    App.setActiveDocument(doc.Name)
    obj = doc.getObject(api.create_sheet(doc, format="A5L", dpi=72)["name"])

    def fake_dialog(m, doc=None, parent=None):
        return m.accept()
    monkeypatch.setattr(qml_host, "run_dialog", fake_dialog)
    Gui.Selection.clearSelection()
    Gui.Selection.addSelection(obj)
    Gui.runCommand("Croquis_InsertTable")
    process()
    (t,) = api.list_tables(obj, doc=doc)
    assert t["range"] == "A1:B3"



def test_element_switches_and_unlock_all(doc, croquis_wb, ss):
    """The panel switches show the element's state (true booleans for QML)
    and toggle both ways; a locked table is freed by Unlock all."""
    App.setActiveDocument(doc.Name)
    obj = doc.getObject(api.create_sheet(doc, format="A4L", dpi=72, paper="white")["name"])
    board = sheet.open_board(obj)
    process()
    assert panels.table_model(doc, board=board).accept()
    c = board.canvas
    t = c.sheet.tables()[0]
    c.set_tool("edit")
    centre = c.to_widget((t.x + t.w / 2, t.y + t.h / 2))
    drag(c, [(centre.x(), centre.y()), (centre.x(), centre.y())])
    assert c.selected_table() is t
    b = board.image_bridge
    values = b.model.values()
    assert values["render"] is True and values["locked"] is False
    b.setValue("render", not b.model.values()["render"])      # as the QML switch does
    assert b.model.values()["render"] is False and c.sheet.tables()[0].render is False
    b.setValue("render", not b.model.values()["render"])
    assert b.model.values()["render"] is True
    assert not board.unlock_action.isEnabled()
    b.setValue("locked", True)
    process()
    assert c.sheet.tables()[0].locked and board.unlock_action.isEnabled()
    c.handler.select(None)
    drag(c, [(centre.x(), centre.y()), (centre.x(), centre.y())])
    assert c.selected_table() is None                         # locked: not selectable
    board.unlock_action.trigger()
    process()
    assert not c.sheet.tables()[0].locked and not board.unlock_action.isEnabled()
    drag(c, [(centre.x(), centre.y()), (centre.x(), centre.y())])
    assert c.selected_table() is c.sheet.tables()[0]
    c.undo_stack.undo()                                       # one step
    assert c.sheet.tables()[0].locked
