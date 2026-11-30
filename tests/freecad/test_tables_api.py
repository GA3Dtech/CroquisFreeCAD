# SPDX-License-Identifier: LGPL-2.1-or-later
"""Spreadsheet ranges as tables on sheets and notebook pages, through the
public API, with real FreeCAD spreadsheets."""

import os

import pytest

from freecad.croquis import api, errors, sheet

pytestmark = pytest.mark.freecad


@pytest.fixture
def ss(doc):
    s = doc.addObject("Spreadsheet::Sheet", "Spreadsheet")
    s.Label = "Parts"
    s.set("A1", "Part")
    s.set("B1", "Length")
    s.set("A2", "Arm")
    s.set("B2", "=12.5mm*2")
    s.setDisplayUnit("B2", "cm")
    s.set("A3", "Pin")
    s.set("B3", "3")
    s.setStyle("A1", "bold")
    s.setBackground("B1", (1, 1, 0))
    s.setColumnWidth("A", 150)
    doc.recompute()
    return s


def test_add_table_reads_the_spreadsheet(doc, ss):
    page = api.add_notebook_page(api.create_notebook(doc)["name"], dpi=72, doc=doc)
    t = api.add_table(page["name"], "Parts", doc=doc)        # by label, every used cell
    assert t["range"] == "A1:B3" and t["source"] == "Spreadsheet" and t["label"] == "Parts"
    assert t["cells"][0][0] == {"t": "Part", "b": True}
    assert t["cells"][0][1]["bg"] == "#ffff00"
    assert t["cells"][1][1]["t"] == "2.5 cm"                 # display unit
    assert t["cells"][2][1] == {"t": "3", "a": "right"}
    k = 25.4 / 96
    assert t["w"] == pytest.approx(250 * k, abs=0.01)        # natural size (fits A4)
    assert t["x"] == pytest.approx((210 - t["w"]) / 2)      # centred
    assert t["y"] == pytest.approx((297 - t["h"]) / 2)
    assert api.get_sheet(page["name"], doc=doc)["strokes"] == 0
    assert [e["id"] for e in api.list_tables(page["name"], doc=doc)] == [t["id"]]


def test_table_follows_the_spreadsheet(doc, ss):
    s = api.create_sheet(doc, format="A5L", dpi=72, paper="white")
    t = api.add_table(s["name"], ss, "A1:B2", x_mm=10, y_mm=10, width_mm=60, doc=doc)
    assert t["w"] == pytest.approx(60)
    ss.set("A2", "Boom")
    doc.recompute()
    assert api.refresh_tables(s["name"], doc=doc) == 1
    (t2,) = api.list_tables(s["name"], doc=doc)
    assert t2["cells"][1][0]["t"] == "Boom" and t2["w"] == pytest.approx(60)
    assert api.refresh_tables(s["name"], doc=doc) == 0       # nothing new
    # any write of the sheet reads it again
    ss.set("A2", "Stick")
    doc.recompute()
    api.add_strokes(s["name"], [{"tool": "line", "points": [[5, 5], [20, 5]]}], doc=doc)
    assert api.list_tables(s["name"], doc=doc)[0]["cells"][1][0]["t"] == "Stick"


def test_update_and_delete_table(doc, ss):
    s = api.create_sheet(doc, format="A4L", dpi=72)
    t = api.add_table(s["name"], ss, "A1:B3", doc=doc)
    u = api.update_table(s["name"], t["id"], w=100, grid=False, doc=doc)
    assert u["w"] == pytest.approx(100) and u["grid"] is False
    assert u["h"] == pytest.approx(100 * t["h"] / t["w"], abs=0.01)
    u = api.update_table(s["name"], t["id"], range="A1:A2", doc=doc)
    assert len(u["cols"]) == 1 and len(u["rows"]) == 2
    count = doc.UndoCount
    api.delete_table(s["name"], t["id"], doc=doc)
    assert api.list_tables(s["name"], doc=doc) == [] and doc.UndoCount == count + 1
    doc.undo()
    assert len(api.list_tables(s["name"], doc=doc)) == 1


def test_missing_spreadsheet_keeps_the_last_values(doc, ss):
    s = api.create_sheet(doc, format="A5L", dpi=72)
    api.add_table(s["name"], ss, "A1:B1", doc=doc)
    doc.removeObject(ss.Name)
    api.refresh_tables(s["name"], doc=doc)
    (t,) = api.list_tables(s["name"], doc=doc)
    assert "not found" in t["error"] and t["cells"][0][0]["t"] == "Part"


def test_table_arguments(doc, ss):
    s = api.create_sheet(doc, format="A5L", dpi=72)
    with pytest.raises(errors.InvalidArgumentError):
        api.add_table(s["name"], s["name"], doc=doc)         # not a spreadsheet
    with pytest.raises(errors.InvalidArgumentError):
        api.add_table(s["name"], ss, "A1:", doc=doc)
    empty = doc.addObject("Spreadsheet::Sheet", "Empty")
    with pytest.raises(errors.InvalidArgumentError):
        api.add_table(s["name"], empty, doc=doc)
    t = api.add_table(s["name"], ss, "B2", doc=doc)
    with pytest.raises(errors.InvalidArgumentError):
        api.update_table(s["name"], t["id"], colour="red", doc=doc)
    with pytest.raises(errors.InvalidArgumentError):
        api.update_table(s["name"], "nope", w=10, doc=doc)


def test_table_in_the_image_plane_and_pdf(doc, ss, tmp_path):
    from imaging import load, to_array
    s = api.create_sheet(doc, format="A5L", dpi=72, paper="white")
    obj = doc.getObject(s["name"])
    before = to_array(load(obj.ImagePlane.ImageFile)).copy()
    api.add_table(s["name"], ss, doc=doc)
    after = to_array(load(obj.ImagePlane.ImageFile))
    assert (before != after).any()
    path = api.export_pdf(s["name"], str(tmp_path / "t.pdf"), dpi=72, doc=doc)
    assert open(path, "rb").read().startswith(b"%PDF")


def test_table_file_for_vanilla(doc, ss, output_dir):
    """Reopened by the vanilla tests: the table is in the image plane."""
    s = api.create_sheet(doc, format="A5L", dpi=72, paper="white", label="table")
    api.add_table(s["name"], ss, doc=doc)
    assert sheet.is_sheet(doc.getObject(s["name"]))
    doc.saveAs(os.path.join(output_dir, "table.FCStd"))
