# SPDX-License-Identifier: LGPL-2.1-or-later
"""Public API (api.py): every function, input validation, JSON results,
one undo step per call."""

import json
import os

import FreeCAD as App
import pytest
from imaging import load, to_array

from freecad.croquis import api, errors

pytestmark = pytest.mark.freecad

ALL_TOOLS = [
    {"tool": "pencil", "points": [[10, 10, 0.5], [100, 20]]},
    {"tool": "grease", "points": [[10, 30, 1], [100, 40, 0.2]], "size": 1.5},
    {"tool": "marker", "points": [[10, 60], [190, 60]], "color": "#868B91", "opacity": 0.5},
    {"tool": "highlight", "points": [[20, 58], [120, 58]]},
    {"tool": "line", "points": [[20, 130], [180, 100]], "profile": {"tin": 0.0}},
    {"tool": "spline", "points": [[20, 110], [80, 90], [180, 120]], "size": 2},
    {"tool": "spline", "bezier": [[10, 140], [50, 120], [90, 140], [130, 120]]},
    {"tool": "eraser", "points": [[60, 0], [60, 148]], "size": 4},
    {"tool": "eraser", "points": [[150, 0], [150, 148]], "layer": "marker"},
]


@pytest.fixture
def sheet(doc):
    return api.create_sheet(doc, format="A5L", dpi=72, paper="white", plane="XZ", label="Api")


def test_describe_covers_everything():
    d = api.describe()
    json.dumps(d)
    assert d["api_version"] == api.API_VERSION
    assert set(d["functions"]) == set(api.PUBLIC)
    for name in api.PUBLIC:
        assert callable(getattr(api, name))
        assert d["functions"][name]["summary"]
    assert set(d["tools"]) == set(api.model.TOOLS)


def test_create_list_get(doc, sheet):
    json.dumps(sheet)
    assert sheet["format"] == "A5L" and sheet["plane"] == "XZ" and sheet["dpi"] == 72
    assert sheet["width_mm"] == 210 and sheet["strokes"] == 0
    sheets = api.list_sheets(doc)
    assert [s["name"] for s in sheets] == [sheet["name"]]
    for ref in (sheet["name"], "Api", sheet["image_plane"]):
        assert api.get_sheet(ref, doc=doc)["name"] == sheet["name"]
    assert api.get_sheet(sheet["name"], doc=doc.Name)["label"] == "Api"
    placed = api.create_sheet(doc, "SQ", 72, "kraft", "XY",
                              placement=App.Placement(App.Vector(5, 0, 0), App.Rotation()))
    assert placed["plane"] == "XY"
    assert doc.getObject(placed["image_plane"]).Placement.Base.x == 5


def test_add_and_list_every_tool(doc, sheet):
    res = api.add_strokes(sheet["name"], ALL_TOOLS, doc=doc)
    json.dumps(res)
    assert res["indices"] == list(range(len(ALL_TOOLS)))
    listed = api.list_strokes(sheet["name"], doc=doc)
    json.dumps(listed)
    assert [s["tool"] for s in listed] == [s["tool"] for s in ALL_TOOLS]
    assert listed[0]["points"][1] == [100.0, 20.0, 1.0]
    assert listed[2]["color"] == "#868b91" and listed[2]["layer"] == "marker"
    assert len(listed[4]["bezier"]) == 4 and listed[4]["profile"]["tin"] == 0.0
    assert len(listed[5]["bezier"]) == 7
    assert listed[7]["layer"] == "*"
    assert [s["index"] for s in api.list_strokes(sheet["name"], "marker", doc=doc)] == [2, 8]
    img = load(doc.getObject(sheet["image_plane"]).ImageFile)
    assert to_array(img)[:, :, :3].min() < 100       # strokes rendered


@pytest.mark.parametrize("bad", [
    "not a dict",
    {"tool": "brush", "points": [[0, 0]]},
    {"tool": "pencil"},
    {"tool": "pencil", "points": []},
    {"tool": "pencil", "points": [[0]]},
    {"tool": "pencil", "points": [[0, 0, 2]]},
    {"tool": "pencil", "points": [["a", 0]]},
    {"tool": "pencil", "points": [[0, 0]], "color": "red"},
    {"tool": "pencil", "points": [[0, 0]], "size": 0},
    {"tool": "pencil", "points": [[0, 0]], "opacity": 1.5},
    {"tool": "pencil", "points": [[0, 0]], "layer": "underlay"},
    {"tool": "pencil", "points": [[0, 0]], "layer": "*"},
    {"tool": "pencil", "points": [[0, 0]], "speed": 3},
    {"tool": "pencil", "points": [[0, 0]], "profile": {"peak": 0.5}},
    {"tool": "eraser", "points": [[0, 0]], "layer": "underlay"},
    {"tool": "line", "points": [[0, 0], [1, 1], [2, 2]]},
    {"tool": "spline", "points": [[0, 0]]},
    {"tool": "spline", "bezier": [[0, 0], [1, 1], [2, 2]]},
    {"tool": "spline", "points": [[0, 0], [1, 1]], "bezier": [[0, 0]] * 4},
    {"tool": "spline", "points": [[0, 0], [1, 1]], "profile": {"peak": 2}},
    {"tool": "spline", "points": [[0, 0], [1, 1]], "profile": {"width": 1}},
    {"tool": "fill", "points": [[0, 0]]},
    {"tool": "fill", "rings": []},
    {"tool": "fill", "rings": [[[0, 0], [1, 1]]]},
    {"tool": "pencil", "points": [[0, 0]], "rings": [[[0, 0], [1, 0], [1, 1]]]},
])
def test_invalid_strokes(doc, sheet, bad):
    with pytest.raises(errors.InvalidStrokeError):
        api.add_strokes(sheet["name"], [ALL_TOOLS[0], bad], doc=doc)
    assert api.get_sheet(sheet["name"], doc=doc)["strokes"] == 0     # nothing added


def test_invalid_arguments(doc, sheet):
    n = sheet["name"]
    with pytest.raises(errors.NoDocumentError):
        api.list_sheets("no such document")
    with pytest.raises(errors.SheetNotFoundError):
        api.get_sheet("Nothing", doc=doc)
    box = doc.addObject("App::FeaturePython", "NotASheet")
    with pytest.raises(errors.SheetNotFoundError):
        api.get_sheet(box.Name, doc=doc)
    for kw in ({"format": "A9"}, {"dpi": 5}, {"dpi": 150.0}, {"paper": "gold"},
               {"plane": "XYZ"}, {"placement": "here"}):
        with pytest.raises(errors.InvalidArgumentError):
            api.create_sheet(doc, **kw)
    with pytest.raises(errors.InvalidArgumentError):
        api.set_layer(n, "nope", visible=True, doc=doc)
    with pytest.raises(errors.InvalidArgumentError):
        api.set_layer(n, "marker", opacity=3, doc=doc)
    with pytest.raises(errors.InvalidArgumentError):
        api.set_paper(n, "gold", doc=doc)
    with pytest.raises(errors.InvalidArgumentError):
        api.delete_strokes(n, [0], doc=doc)
    with pytest.raises(errors.InvalidStrokeError):
        api.add_strokes(n, [], doc=doc)
    assert issubclass(errors.InvalidArgumentError, ValueError)
    for cls in (errors.NoDocumentError, errors.SheetNotFoundError, errors.InvalidStrokeError,
                errors.InvalidArgumentError, errors.GuiRequiredError):
        assert issubclass(cls, errors.CroquisError)


def test_layers_paper_delete_regenerate(doc, sheet):
    n = sheet["name"]
    api.add_strokes(n, ALL_TOOLS[:3], doc=doc)
    info = api.set_layer(n, "marker", visible=False, opacity=0.3, doc=doc)
    lay = dict((x["key"], x) for x in info["layers"])
    assert lay["marker"] == {"key": "marker", "label": "Marker", "blend": "multiply",
                             "visible": False, "opacity": 0.3, "erasable": True}
    assert api.set_paper(n, "grey", doc=doc)["paper"] == "grey"
    assert doc.getObject(n).Paper == "grey"
    info = api.delete_strokes(n, [0, 2], doc=doc)
    assert info["strokes"] == 1
    assert api.list_strokes(n, doc=doc)[0]["tool"] == "grease"
    assert api.regenerate(n, doc=doc)["strokes"] == 1


def test_one_undo_step_per_call(doc, sheet):
    n = sheet["name"]
    count = doc.UndoCount
    api.add_strokes(n, ALL_TOOLS[:2], doc=doc)
    api.set_paper(n, "kraft", doc=doc)
    api.set_layer(n, "lines", opacity=0.5, doc=doc)
    api.delete_strokes(n, [0], doc=doc)
    assert doc.UndoCount == count + 4
    doc.undo()
    assert api.get_sheet(n, doc=doc)["strokes"] == 2
    doc.undo()
    doc.undo()
    assert api.get_sheet(n, doc=doc)["paper"] == "white"
    doc.undo()
    assert api.get_sheet(n, doc=doc)["strokes"] == 0


def test_render_and_export(doc, sheet, tmp_path):
    n = sheet["name"]
    api.add_strokes(n, ALL_TOOLS[:3], doc=doc)
    count = doc.UndoCount
    tmp = api.render_png(n, doc=doc)
    try:
        assert os.path.isfile(tmp) and load(tmp).width() == round(210 * 72 / 25.4)
    finally:
        os.remove(tmp)
    path = api.export_png(n, str(tmp_path / "x.png"), dpi=50, doc=doc)
    assert load(path).width() == round(210 * 50 / 25.4)
    assert doc.UndoCount == count       # rendering changes nothing
    with pytest.raises(errors.InvalidArgumentError):
        api.export_png(n, "", doc=doc)


def test_api_file_for_vanilla(doc, sheet, output_dir):
    """A file built only through the API, reopened by the vanilla tests."""
    api.add_strokes(sheet["name"], ALL_TOOLS, doc=doc)
    api.set_layer(sheet["name"], "marker", opacity=0.6, doc=doc)
    doc.saveAs(os.path.join(output_dir, "api_sheet.FCStd"))


def test_active_document_default(doc, sheet):
    App.setActiveDocument(doc.Name)
    assert api.list_sheets()[0]["name"] == sheet["name"]


def test_gui_functions_refuse_headless(doc, sheet):
    if App.GuiUp:
        pytest.skip("headless check")
    with pytest.raises(errors.GuiRequiredError):
        api.capture_3d_view(doc)
    with pytest.raises(errors.GuiRequiredError):
        api.restore_image_view(sheet["name"], "img1", doc=doc)
    assert api.describe()["functions"]["capture_3d_view"]["gui"] is True


def test_add_arrow(doc, sheet):
    n = sheet["name"]
    api.add_arrow(n, [[20, 100], [150, 40]], doc=doc)
    api.add_arrow(n, [[20, 20], [80, 60], [180, 30]], curved=True, head_start=True,
                  style="filled", width_mm=1.2, head_size_mm=5, color="#c03030", doc=doc)
    a, b = api.list_strokes(n, doc=doc)
    assert a["tool"] == b["tool"] == "arrow"
    assert len(a["bezier"]) == 4 and a["heads"] == {"start": False, "end": True,
                                                     "style": "open", "size": 0.0}
    assert len(b["bezier"]) == 7 and b["heads"]["start"] and b["heads"]["style"] == "filled"
    assert b["heads"]["size"] == 5 and b["color"] == "#c03030"
    for bad in (dict(points=[[0, 0]]), dict(points=[[0, 0], [1, 1], [2, 2]]),
                dict(points=[[0, 0], [5, 5]], style="star")):
        with pytest.raises(errors.InvalidStrokeError):
            api.add_arrow(n, doc=doc, **bad)
    with pytest.raises(errors.InvalidStrokeError):
        api.add_strokes(n, [{"tool": "line", "points": [[0, 0], [1, 1]],
                             "heads": {"end": True}}], doc=doc)
    with pytest.raises(errors.InvalidStrokeError):
        api.add_strokes(n, [{"tool": "arrow", "points": [[0, 0], [1, 1]],
                             "heads": {"end": "yes"}}], doc=doc)


def test_set_scale(doc, sheet):
    n = sheet["name"]
    assert api.set_scale(n, 2.5, doc=doc)["scale"] == 2.5
    plane = doc.getObject(sheet["image_plane"])
    assert plane.XSize.Value == pytest.approx(210 * 2.5)
    info = api.set_scale(n, segment=[[10, 10], [60, 10]], length_mm=200, doc=doc)
    assert info["scale"] == pytest.approx(4.0) and plane.YSize.Value == pytest.approx(148 * 4)
    for kw in ({}, {"scale": -1}, {"segment": [[0, 0], [0, 0]], "length_mm": 5},
               {"segment": "x", "length_mm": 5}):
        with pytest.raises(errors.InvalidArgumentError):
            api.set_scale(n, doc=doc, **kw)


def test_text_api(doc, sheet):
    n = sheet["name"]
    t = api.add_text(n, "Note", 20, 30, size_mm=6, bold=True, frame=True,
                     leader_to=[150, 120], doc=doc)
    assert t["h"] > 0 and t["w"] == 0 and t["aw"] > 0 and t["leader"] == [150, 120]
    t2 = api.add_text(n, "A long text that wraps", 20, 60, width_mm=30, doc=doc)
    assert t2["w"] == 30 and t2["h"] > 6                    # wrapped on several lines
    e = api.edit_text(n, t["id"], text="Note 2", italic=True, color="#C03030", doc=doc)
    assert e["text"] == "Note 2" and e["italic"] and e["color"] == "#c03030"
    assert [x["id"] for x in api.list_texts(n, doc=doc)] == [t["id"], t2["id"]]
    for bad in ({"align": "justify"}, {"size": 0}, {"colour": "red"}, {"leader": "x"}):
        with pytest.raises(errors.InvalidArgumentError):
            api.edit_text(n, t["id"], doc=doc, **bad)
    arr = to_array(load(doc.getObject(sheet["image_plane"]).ImageFile))
    assert (arr[:, :, 0] < 100).sum() > 50                   # the texts are in the image plane
    api.delete_text(n, t2["id"], doc=doc)
    assert api.get_sheet(n, doc=doc)["texts"] == 1


def test_camera_plane_needs_gui(doc):
    if App.GuiUp:
        pytest.skip("headless check")
    for kw in ({"plane": "camera"}, {"format": "view"}):
        with pytest.raises(errors.GuiRequiredError):
            api.create_sheet(doc, **kw)


def test_sheets_visibility(doc, sheet):
    other = api.create_sheet(doc, "A5L", 72, "white", "XY")
    assert api.sheets_visible(doc) is True
    assert api.set_sheets_visible(doc) == 2 and api.sheets_visible(doc) is False
    doc.getObject(other["image_plane"]).Visibility = True
    assert api.sheets_visible(doc) is None                   # mixed
    assert api.set_sheets_visible(doc) == 1 and api.sheets_visible(doc) is True
    assert api.set_sheets_visible(doc, False) == 2
    with pytest.raises(errors.InvalidArgumentError):
        api.set_sheets_visible(doc, "yes")


def test_export_pdf(doc, sheet, tmp_path):
    import re
    other = api.create_sheet(doc, "A4P", 72, "white", "XY")
    api.add_strokes(sheet["name"], ALL_TOOLS, doc=doc)
    api.add_text(sheet["name"], "PDF", 20, 20, doc=doc)
    path = api.export_pdf([sheet["name"], other["name"]], str(tmp_path / "s.pdf"), doc=doc)
    data = open(path, "rb").read()
    assert data.startswith(b"%PDF") and len(re.findall(rb"/Type\s*/Page(?!s)", data)) == 2
    assert api.export_pdf(sheet["name"], str(tmp_path / "one.pdf"), dpi=100, doc=doc)
    for kw in ({"path": ""}, {"dpi": 10}):
        args = {"path": str(tmp_path / "x.pdf"), "dpi": 300}
        args.update(kw)
        with pytest.raises(errors.InvalidArgumentError):
            api.export_pdf(sheet["name"], doc=doc, **args)


@pytest.mark.parametrize("plane", ["XY", "XZ", "YZ"])
def test_resize_sheet_keeps_content_in_place(doc, plane):
    s = api.create_sheet(doc, format="A5L", dpi=72, paper="white", plane=plane)
    n = s["name"]
    api.set_scale(n, 2.0, doc=doc)
    api.add_strokes(n, [{"tool": "line", "points": [[50, 40], [120, 90]]}], doc=doc)
    api.add_text(n, "Note", 20, 30, leader_to=[150, 120], doc=doc)
    img = doc.getObject(s["image_plane"])

    def to_3d(x, y, w, h):
        return img.Placement.multVec(App.Vector((x - w / 2.0) * 2.0, (h / 2.0 - y) * 2.0, 0))

    before = to_3d(50, 40, 210, 148)
    count = doc.UndoCount
    info = api.resize_sheet(n, left=30, right=10, top=20, bottom=-8, doc=doc)
    assert doc.UndoCount == count + 1
    assert (info["width_mm"], info["height_mm"]) == (250, 160)
    assert img.XSize.Value == pytest.approx(500) and img.YSize.Value == pytest.approx(320)
    assert info["scale"] == pytest.approx(2.0)
    p = api.list_strokes(n, doc=doc)[0]["bezier"][0]
    assert p == pytest.approx([80, 60])
    assert (to_3d(p[0], p[1], 250, 160) - before).Length < 1e-6
    t = api.list_texts(n, doc=doc)[0]
    assert (t["x"], t["y"], t["leader"]) == (50, 50, [180, 140])
    doc.undo()
    info = api.get_sheet(n, doc=doc)
    assert (info["width_mm"], info["height_mm"]) == (210, 148)
    assert (to_3d(50, 40, 210, 148) - before).Length < 1e-6
    with pytest.raises(errors.InvalidArgumentError):
        api.resize_sheet(n, left=-205, doc=doc)
    with pytest.raises(errors.InvalidArgumentError):
        api.resize_sheet(n, top="x", doc=doc)


def test_sheet_on_face(doc):
    import Part  # noqa: F401
    box = doc.addObject("Part::Box", "Box")
    box.Length, box.Width, box.Height = 100, 60, 40
    box.Placement = App.Placement(App.Vector(10, 20, 30), App.Rotation(App.Vector(0, 0, 1), 30))
    cyl = doc.addObject("Part::Cylinder", "Cyl")
    cyl.Radius, cyl.Height = 20, 80
    cyl.Placement.Base = App.Vector(300, 0, 0)
    doc.recompute()
    for i, f in enumerate(box.Shape.Faces):
        name = "Face%d" % (i + 1)
        info = api.create_sheet_on_face(box, name, dpi=72, doc=doc)
        assert info["paper"] == "transparent"
        img = doc.getObject(info["image_plane"])
        n = img.Placement.Rotation.multVec(App.Vector(0, 0, 1))
        c = f.CenterOfMass
        assert (n - f.normalAt(0, 0)).Length < 1e-6                 # facing out
        h = (img.Placement.Base - c).dot(n)
        assert 0 < h < 1                                            # a hair above
        # every corner of the face lies on the sheet, the sheet is not much larger
        x = img.Placement.Rotation.multVec(App.Vector(1, 0, 0))
        y = img.Placement.Rotation.multVec(App.Vector(0, 1, 0))
        for v in f.Vertexes:
            d = v.Point - img.Placement.Base
            assert abs(d.dot(x)) < img.XSize.Value / 2 and abs(d.dot(y)) < img.YSize.Value / 2
        assert max(img.XSize.Value, img.YSize.Value) < 1.2 * max(f.BoundBox.DiagonalLength, 1)
        assert info["scale"] == pytest.approx(img.XSize.Value / info["width_mm"])
    # vertical face: up on the sheet is up in the world
    side = api.create_sheet_on_face(box, "Face1", dpi=72, doc=doc)
    y = doc.getObject(side["image_plane"]).Placement.Rotation.multVec(App.Vector(0, 1, 0))
    assert (y - App.Vector(0, 0, 1)).Length < 1e-6
    # curved face: tangent plane at the picked point
    info = api.create_sheet_on_face("Cyl", "Face1", point=[300, -20, 50], up=[0, 0, 1],
                                    dpi=72, doc=doc)
    img = doc.getObject(info["image_plane"])
    n = img.Placement.Rotation.multVec(App.Vector(0, 0, 1))
    assert (n - App.Vector(0, -1, 0)).Length < 1e-6
    assert img.Placement.Base.y < -20
    for bad in (("Box", "Edge1"), ("Box", "Face99"), ("Nope", "Face1")):
        with pytest.raises(errors.InvalidArgumentError):
            api.create_sheet_on_face(bad[0], bad[1], doc=doc)
    with pytest.raises(errors.InvalidArgumentError):
        api.create_sheet_on_face("Box", "Face1", point="x", doc=doc)


def test_fill_area(doc, sheet):
    name = sheet["name"]
    box = [{"tool": "line", "points": p} for p in (
        [[40, 30], [120, 30]], [[120, 30], [120, 100]], [[120, 100], [40, 100]],
        [[40, 100], [40, 30]])]
    api.add_strokes(name, box, doc=doc)
    st = api.fill_area(name, 80, 60, color="#C03030", opacity=0.8, doc=doc)
    json.dumps(st)
    assert st["tool"] == "fill" and st["layer"] == "marker" and st["index"] == 4
    assert st["color"] == "#c03030" and len(st["rings"]) == 1
    xs = [p[0] for p in st["rings"][0]]
    assert 38 < min(xs) < 41 and 119 < max(xs) < 122
    k = 72 / 25.4

    def pixel():
        img = to_array(load(doc.getObject(sheet["image_plane"]).ImageFile))
        return [int(v) for v in img[int(60 * k), int(80 * k), :3]]
    red = pixel()
    assert red[0] > 150 and red[2] < 120                    # filled, multiplied on white
    # round trip through add_strokes
    res = api.add_strokes(name, [{"tool": "fill", "rings": st["rings"], "color": "#3030c0"}],
                          doc=doc)
    assert api.list_strokes(name, doc=doc)[res["indices"][0]]["rings"] == st["rings"]
    assert pixel()[0] < red[0] - 40                         # the blue fill multiplies on it
    see = api.fill_area(name, 80, 60, color="#30c03080", opacity=0.5, doc=doc)
    assert see["color"] == "#30c030" and see["opacity"] == pytest.approx(0.5 * 128 / 255, abs=1e-3)
    res = api.add_strokes(name, [{"tool": "pencil", "points": [[5, 5], [9, 9]],
                                  "color": "#112233CC", "opacity": 1.0}], doc=doc)
    s = api.list_strokes(name, doc=doc)[res["indices"][0]]
    assert s["color"] == "#112233" and s["opacity"] == pytest.approx(0.8, abs=1e-3)
    with pytest.raises(errors.InvalidArgumentError):
        api.fill_area(name, 80, 60, color="#12345", doc=doc)
    with pytest.raises(errors.InvalidArgumentError):
        api.fill_area(name, 500, 60, doc=doc)
    with pytest.raises(errors.InvalidArgumentError):
        api.fill_area(name, 80, 60, boundaries="guide", doc=doc)


def test_set_background_none_and_headless(doc, sheet):
    from freecad.croquis import model
    from freecad.croquis import sheet as sheet_mod
    obj = doc.getObject(sheet["name"])
    data = sheet_mod.sheet_data(obj)
    bg = api.image_element(data, _qimage(), None, margin=0.0)
    bg.extra["background"] = True
    data.elements.append(bg)
    other = api.image_element(data, _qimage(), None)
    data.elements.append(other)
    sheet_mod.write(obj, data)
    assert len(api.list_images(obj, doc=doc)) == 2
    with pytest.raises(errors.InvalidArgumentError):
        api.set_background(obj, "kraft", doc=doc)
    if not App.GuiUp:
        with pytest.raises(errors.GuiRequiredError):
            api.set_background(obj, "guide_shaded", doc=doc)
    api.set_background(obj, "none", doc=doc)
    left = api.list_images(obj, doc=doc)
    assert [i["id"] for i in left] == [other.id]
    assert not hasattr(obj, bg.file) and hasattr(obj, other.file)
    assert api.get_sheet(obj, doc=doc)["underlay"] is None
    assert model.SheetData.UNDERLAY_FILE not in sheet_mod.sheet_data(obj).files


def _qimage():
    from freecad.croquis.qt import QtGui
    api._ensure_qt()
    img = QtGui.QImage(40, 30, QtGui.QImage.Format_ARGB32)
    img.fill(QtGui.QColor(200, 120, 40))
    return img
