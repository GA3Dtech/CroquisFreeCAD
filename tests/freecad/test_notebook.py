# SPDX-License-Identifier: LGPL-2.1-or-later
"""Notebooks (pages kept off the 3D scene) and sheets on TechDraw pages,
through the public API."""

import os

import FreeCAD as App
import pytest
from imaging import load, to_array

from freecad.croquis import api, errors, sheet, techdraw

pytestmark = pytest.mark.freecad

STROKE = {"tool": "line", "color": "#d02020", "size": 2.0,
          "points": [[20, 20, 1.0], [80, 40, 1.0]]}


def test_notebook_pages_in_order(doc):
    nb = api.create_notebook(doc, label="Suppliers")
    assert nb["label"] == "Suppliers" and nb["pages"] == []
    grp = doc.getObject(nb["name"])
    assert grp.TypeId == "App::DocumentObjectGroup"
    assert grp in sheet.container(doc).Group                  # under the Croquis group
    p1 = api.add_notebook_page(nb["name"], doc=doc)
    p2 = api.add_notebook_page(nb["name"], format="A5L", paper="layout", doc=doc)
    p0 = api.add_notebook_page(nb["name"], index=0, label="Cover", doc=doc)
    assert p1["notebook"] == nb["name"] and p1["label"] == "Page 1"
    assert (p1["width_mm"], p1["height_mm"]) == (210, 297)  # A4 portrait by default
    pages = api.get_notebook(nb["name"], doc=doc)["pages"]
    assert [p["name"] for p in pages] == [p0["name"], p1["name"], p2["name"]]
    for p in (p0, p1, p2):
        obj = doc.getObject(p["name"])
        assert obj.ImagePlane is not None and obj.ImagePlane.Visibility is False
        assert obj not in sheet.container(doc).Group
    assert api.list_notebooks(doc) == [api.get_notebook(nb["name"], doc=doc)]
    # reorder, then take a page out of the notebook
    api.move_to_notebook(p2["name"], nb["name"], index=0, doc=doc)
    pages = [p["name"] for p in api.get_notebook(nb["name"], doc=doc)["pages"]]
    assert pages == [p2["name"], p0["name"], p1["name"]]
    out = api.remove_from_notebook(p0["name"], doc=doc)
    assert out["notebook"] is None
    obj = doc.getObject(p0["name"])
    assert obj.ImagePlane.Visibility is True and obj in sheet.container(doc).Group
    with pytest.raises(errors.InvalidArgumentError):
        api.remove_from_notebook(p0["name"], doc=doc)
    # one undo step each
    doc.undo()
    assert doc.getObject(p0["name"]).ImagePlane.Visibility is False


def test_sheet_moved_into_a_notebook(doc):
    s = api.create_sheet(doc, format="A5L", dpi=72, plane="XY")
    api.add_strokes(s["name"], [STROKE], doc=doc)
    nb = api.create_notebook(doc)
    info = api.move_to_notebook(s["name"], nb["name"], doc=doc)
    assert info["notebook"] == nb["name"] and info["strokes"] == 1
    assert doc.getObject(s["name"]).ImagePlane.Visibility is False


def test_show_hide_all_leaves_pages_hidden(doc):
    api.create_sheet(doc, format="A5L", dpi=72)
    nb = api.create_notebook(doc)
    page = api.add_notebook_page(nb["name"], dpi=72, doc=doc)
    assert api.sheets_visible(doc) is True                    # the page does not count
    assert api.set_sheets_visible(doc, False) == 1
    assert api.set_sheets_visible(doc, True) == 1
    assert doc.getObject(page["name"]).ImagePlane.Visibility is False


def test_notebook_arguments(doc):
    nb = api.create_notebook(doc)
    s = api.create_sheet(doc, format="A5L", dpi=72)
    with pytest.raises(errors.SheetNotFoundError):
        api.get_notebook(s["name"], doc=doc)
    with pytest.raises(errors.SheetNotFoundError):
        api.add_notebook_page("Nope", doc=doc)
    with pytest.raises(errors.InvalidArgumentError):
        api.add_notebook_page(nb["name"], format="view", doc=doc)
    with pytest.raises(errors.InvalidArgumentError):
        api.add_notebook_page(nb["name"], index=-1, doc=doc)
    with pytest.raises(errors.InvalidArgumentError):
        api.export_notebook_pdf(nb["name"], "/tmp/empty.pdf", doc=doc)
    page = api.add_notebook_page(nb["name"], format="custom", width_mm=120, height_mm=80,
                                 doc=doc)
    assert (page["width_mm"], page["height_mm"]) == (120, 80)


def test_notebook_pdf(doc, tmp_path):
    nb = api.create_notebook(doc)
    for _i in range(3):
        p = api.add_notebook_page(nb["name"], dpi=72, doc=doc)
        api.add_strokes(p["name"], [STROKE], doc=doc)
    path = api.export_notebook_pdf(nb["name"], str(tmp_path / "notebook.pdf"), dpi=72,
                                   doc=doc)
    data = open(path, "rb").read()
    assert data.startswith(b"%PDF") and data.count(b"/Type /Page\n") + \
        data.count(b"/Type /Page ") + data.count(b"/Type/Page") >= 3


def test_notebook_file_for_vanilla(doc, output_dir):
    """Reopened by the vanilla tests: the pages' image planes keep their
    render, hidden."""
    nb = api.create_notebook(doc, label="Notes")
    p = api.add_notebook_page(nb["name"], format="A5P", dpi=72, doc=doc)
    api.add_strokes(p["name"], [STROKE], doc=doc)
    doc.saveAs(os.path.join(output_dir, "notebook.FCStd"))


# ----------------------------------------------------------------------
#  TechDraw
# ----------------------------------------------------------------------
@pytest.fixture
def td():
    if not techdraw.available():
        pytest.skip("no TechDraw module")
    return techdraw


def test_send_to_techdraw_new_page(doc, td):
    s = api.create_sheet(doc, format="A5L", dpi=100, paper="white")
    api.add_strokes(s["name"], [STROKE], doc=doc)
    v = api.send_to_techdraw(s["name"], doc=doc)
    view, page = doc.getObject(v["view"]), doc.getObject(v["page"])
    assert view.TypeId == "TechDraw::DrawViewImage" and page.TypeId == "TechDraw::DrawPage"
    assert view in page.Views
    assert page.Template is not None and os.path.isfile(page.Template.Template)
    w, h = td.page_size(page)
    assert (v["x_mm"], v["y_mm"]) == (pytest.approx(w / 2), pytest.approx(h / 2))
    # the picture is a copy inside the document, at the sheet's size in mm
    assert os.path.realpath(view.ImageIncluded).startswith(os.path.realpath(doc.TransientDir))
    pic = load(view.ImageIncluded)
    assert pic.width() == round(210 * 100 / 25.4)
    assert pic.width() * view.Scale / td.UNITS_PER_MM == pytest.approx(210, abs=0.01)
    assert (v["width_mm"], v["height_mm"]) == (pytest.approx(210), pytest.approx(148))
    assert api.get_sheet(s["name"], doc=doc)["techdraw_views"] == [v["view"]]
    assert api.list_techdraw_views(s["name"], doc=doc) == [v]


def test_techdraw_view_follows_the_sheet(doc, td):
    s = api.create_sheet(doc, format="A5L", dpi=72, paper="white")
    v = api.send_to_techdraw(s["name"], scale=0.5, x_mm=80, y_mm=60, doc=doc)
    view = doc.getObject(v["view"])
    assert (v["x_mm"], v["y_mm"]) == (80, 60) and v["scale"] == 0.5
    before = to_array(load(view.ImageIncluded))
    api.add_strokes(s["name"], [STROKE], doc=doc)          # written: the view follows
    after = to_array(load(view.ImageIncluded))
    assert (before != after).any()
    assert view.Width == pytest.approx(105)                # half size on the page
    # a second view on the same page, then a new resolution
    v2 = api.send_to_techdraw(s["name"], page=v["page"], doc=doc)
    assert v2["page"] == v["page"]
    doc.getObject(s["name"]).Resolution = 50
    sheet.write(doc.getObject(s["name"]), sheet.sheet_data(doc.getObject(s["name"])))
    for name in (v["view"], v2["view"]):
        vw = doc.getObject(name)
        pic = load(vw.ImageIncluded)
        assert pic.width() * vw.Scale / td.UNITS_PER_MM == \
            pytest.approx(210 * getattr(vw, td.SCALE_PROP), abs=0.01)
    assert api.update_techdraw_views(s["name"], doc=doc) == 2


def test_notebook_page_to_techdraw(doc, td):
    nb = api.create_notebook(doc)
    p = api.add_notebook_page(nb["name"], dpi=72, doc=doc)
    v = api.send_to_techdraw(p["name"], doc=doc)            # A4 portrait on A4 landscape
    w, h = td.page_size(doc.getObject(v["page"]))
    assert v["scale"] == pytest.approx(td.FIT_MARGIN * h / 297)
    assert v["height_mm"] == pytest.approx(td.FIT_MARGIN * h)
    v1 = api.send_to_techdraw(p["name"], page=v["page"], scale=1.0, doc=doc)
    assert v1["height_mm"] == pytest.approx(297)


def test_send_to_techdraw_arguments(doc, td, tmp_path):
    s = api.create_sheet(doc, format="A5L", dpi=72)
    with pytest.raises(errors.InvalidArgumentError):
        api.send_to_techdraw(s["name"], page=s["name"], doc=doc)   # not a page
    with pytest.raises(errors.InvalidArgumentError):
        api.send_to_techdraw(s["name"], scale=0, doc=doc)
    with pytest.raises(errors.InvalidArgumentError):
        api.send_to_techdraw(s["name"], template=str(tmp_path / "none.svg"), doc=doc)
    count = len(doc.Objects)
    api.send_to_techdraw(s["name"], doc=doc)
    doc.undo()                                              # one undo step
    assert len(doc.Objects) == count


def test_techdraw_file_for_vanilla(doc, td, output_dir):
    """Reopened by the vanilla tests: the page shows the render without
    the addon."""
    s = api.create_sheet(doc, format="A5L", dpi=72, paper="white", label="techdraw")
    api.add_strokes(s["name"], [STROKE], doc=doc)
    api.send_to_techdraw(s["name"], doc=doc)
    doc.saveAs(os.path.join(output_dir, "techdraw.FCStd"))


def test_module_unavailable_error_is_typed():
    assert issubclass(errors.ModuleUnavailableError, errors.CroquisError)
    assert App.Version()       # (the TechDraw tests above need the module)


def _picture(tmp_path, w, h):
    from freecad.croquis.qt import QtGui
    img = QtGui.QImage(w, h, QtGui.QImage.Format_RGB32)
    img.fill(QtGui.QColor(30, 90, 160))
    path = str(tmp_path / ("pic_%dx%d.png" % (w, h)))
    img.save(path)
    return path


def test_notebook_page_from_image(doc, tmp_path):
    nb = api.create_notebook(doc)
    count = doc.UndoCount
    res = api.add_notebook_page_from_image(nb["name"], _picture(tmp_path, 480, 240), doc=doc)
    assert doc.UndoCount == count + 1                         # one undo step
    page = res["sheet"]
    assert page["notebook"] == nb["name"] and page["images"] == 1
    # natural size of a screen picture: 96 pixels per inch
    assert page["width_mm"] == pytest.approx(480 * 25.4 / 96, abs=0.01)
    assert page["height_mm"] == pytest.approx(240 * 25.4 / 96, abs=0.01)
    assert doc.getObject(page["name"]).ImagePlane.Visibility is False
    big = api.add_notebook_page_from_image(nb["name"], _picture(tmp_path, 3000, 1000),
                                           index=0, doc=doc)["sheet"]
    assert big["width_mm"] == pytest.approx(297)              # at most A4
    small = api.add_notebook_page_from_image(nb["name"], _picture(tmp_path, 60, 40),
                                             doc=doc)["sheet"]
    assert small["width_mm"] == pytest.approx(50)             # at least 50 mm
    given = api.add_notebook_page_from_image(nb["name"], _picture(tmp_path, 200, 100),
                                             long_side_mm=120, doc=doc)["sheet"]
    assert (given["width_mm"], given["height_mm"]) == (pytest.approx(120), pytest.approx(60))
    names = [p["name"] for p in api.get_notebook(nb["name"], doc=doc)["pages"]]
    assert names[0] == big["name"] and names[1] == page["name"]
    with pytest.raises(errors.InvalidArgumentError):
        api.add_notebook_page_from_image(nb["name"], str(tmp_path / "none.png"), doc=doc)
