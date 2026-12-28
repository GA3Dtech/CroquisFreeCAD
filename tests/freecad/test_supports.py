# SPDX-License-Identifier: LGPL-2.1-or-later
"""Sheets from a line, curved sheets, strokes turned into 3D curves."""

import math
import os

import FreeCAD as App
import Part
import pytest
from imaging import load, to_array

from freecad.croquis import api, errors, sheet

pytestmark = pytest.mark.freecad

SPLINE = {"tool": "spline", "size": 2.0, "points": [[40, 40], [120, 90], [250, 50]]}


def arc_points(radius=100.0):
    return [[radius * math.cos(math.radians(a)), radius * math.sin(math.radians(a)), 0]
            for a in range(180, 361, 10)]


@pytest.fixture
def cylinder(doc):
    """A half cylinder of radius 100, 120 high, bulging to the front."""
    return api.create_curved_sheet(arc_points(), [[0, -100, -60], [0, -100, 60]], dpi=72,
                                   doc=doc)


def test_sheet_from_a_line(doc):
    s = api.create_sheet_from_line([0, 0, 0], [400, 0, 0], [0, 0, -1], doc=doc)
    img = doc.getObject(s["image_plane"])
    rot = img.Placement.Rotation
    assert (rot.multVec(App.Vector(0, 1, 0)) - App.Vector(0, 0, 1)).Length < 1e-6
    assert (rot.multVec(App.Vector(0, 0, 1)) - App.Vector(0, -1, 0)).Length < 1e-6
    assert (img.Placement.Base - App.Vector(200, 0, 0)).Length < 1e-6
    assert img.XSize.Value == pytest.approx(400) and s["paper"] == "transparent"
    assert img.YSize.Value == pytest.approx(400 * 210 / 297.0, abs=0.05)
    assert s["curved"] is False
    lie = sheet.support_of(doc.getObject(s["name"]))
    assert tuple(lie.points([(0, s["height_mm"] / 2)])[0]) == pytest.approx((0, 0, 0), abs=1e-6)
    doc.undo()
    assert doc.getObject(s["name"]) is None
    for bad in (([0, 0, 0], [0, 0, 5], [0, 0, 1]), ([0, 0], [1, 0, 0], [0, 0, 1])):
        with pytest.raises(errors.InvalidArgumentError):
            api.create_sheet_from_line(*bad, doc=doc)


def test_curved_sheet(doc, cylinder):
    obj = doc.getObject(cylinder["name"])
    assert cylinder["curved"] is True and sheet.is_curved(obj)
    assert obj.ImagePlane.Visibility is False
    assert cylinder["width_mm"] == pytest.approx(297)
    assert cylinder["scale"] == pytest.approx(math.pi * 100 / 297, rel=1e-3)
    before = to_array(load(obj.ImagePlane.ImageFile)).copy()
    api.add_strokes(obj, [SPLINE], doc=doc)
    assert (to_array(load(obj.ImagePlane.ImageFile)) != before).any()
    # shown and hidden like any sheet, through the sheet itself
    assert api.sheets_visible(doc) is True
    assert api.set_sheets_visible(doc, False) == 1
    assert obj.Visibility is False and obj.ImagePlane.Visibility is False
    api.set_sheets_visible(doc, True)
    nb = api.create_notebook(doc)
    api.move_to_notebook(obj, nb["name"], doc=doc)
    assert obj.Visibility is False
    api.remove_from_notebook(obj, doc=doc)
    assert obj.Visibility is True and obj.ImagePlane.Visibility is False


def test_surface_visible(doc, cylinder):
    name = cylinder["name"]
    assert cylinder["surface_visible"] is True
    assert api.set_surface_visible(name, False, doc=doc)["surface_visible"] is False
    doc.undo()
    assert api.get_sheet(name, doc=doc)["surface_visible"] is True
    flat = api.create_sheet(doc, dpi=72)
    assert flat["surface_visible"] is None
    for bad in ((flat["name"], False), (name, 1)):
        with pytest.raises(errors.InvalidArgumentError):
            api.set_surface_visible(*bad, doc=doc)


def test_flat_only_functions(doc, cylinder):
    for call in (lambda: api.resize_sheet(cylinder["name"], left=10, doc=doc),
                 lambda: api.set_scale(cylinder["name"], 2.0, doc=doc)):
        with pytest.raises(errors.InvalidArgumentError):
            call()


def test_curves_from_edges_and_strokes(doc):
    # an edge of the model extruded across its plane
    arc = doc.addObject("Part::Feature", "Arc")
    arc.Shape = Part.Arc(App.Vector(-50, 0, 0), App.Vector(0, -30, 0),
                         App.Vector(50, 0, 0)).toShape()
    s = api.create_curved_sheet({"object": "Arc", "sub": "Edge1"}, depth_mm=40, dpi=72, doc=doc)
    lie = sheet.support_of(doc.getObject(s["name"]))
    zs = lie.points([(10, 0), (10, s["height_mm"])])[:, 2]
    assert sorted(zs) == pytest.approx([-20, 20], abs=0.05)
    # two splines drawn on two crossing sheets
    top = api.create_sheet(doc, format="custom", width_mm=200, height_mm=200, plane="XY", dpi=72)
    side = api.create_sheet(doc, format="custom", width_mm=200, height_mm=200, plane="YZ", dpi=72)
    api.add_strokes(top["name"], [{"tool": "spline", "points": [[20, 100], [100, 110],
                                                                [180, 90]]}], doc=doc)
    api.add_strokes(side["name"], [{"tool": "spline", "points": [[95, 180], [92, 100],
                                                                 [80, 20]]}], doc=doc)
    c = api.create_curved_sheet({"sheet": top["name"]}, doc.getObject(side["name"]), dpi=72,
                                doc=doc)
    assert c["curved"] and max(c["width_mm"], c["height_mm"]) == pytest.approx(297)
    # the last stroke of one sheet alone: extruded across the sheet
    e = api.create_curved_sheet(doc.getObject(top["name"]), depth_mm=60, dpi=72, doc=doc)
    zs = sheet.support_of(doc.getObject(e["name"])).points([(5, 0), (5, e["height_mm"])])[:, 2]
    assert sorted(zs) == pytest.approx([-30, 30], abs=0.05)


def test_curved_sheet_arguments(doc):
    line = [[0, 0, 0], [100, 0, 0]]
    circle = doc.addObject("Part::Feature", "Circle")
    circle.Shape = Part.makeCircle(20)
    empty = api.create_sheet(doc, format="A5L", dpi=72)
    count = len(doc.Objects)
    for a, b in ((line, None), (line, [[0, 0, 500], [0, 0, 600]]), (line, line),
                 ("Nope", None), (circle, None), ({"sheet": empty["name"]}, None),
                 ([[0, 0, 0]], line), (("Circle", "Edge9"), None)):
        with pytest.raises(errors.InvalidArgumentError):
            api.create_curved_sheet(a, b, dpi=72, doc=doc)
    assert len(doc.Objects) == count
    ok = api.create_curved_sheet(line, direction=[0, 0, 1], dpi=72, doc=doc)
    assert ok["curved"]


def test_strokes_to_curves_on_a_plane(doc):
    s = api.create_sheet(doc, format="custom", width_mm=200, height_mm=100, plane="XZ", dpi=72)
    api.set_scale(s["name"], 2.0, doc=doc)
    api.add_strokes(s["name"], [
        {"tool": "line", "points": [[0, 50], [200, 50]]}, SPLINE,
        {"tool": "pencil", "points": [[10, 10, 0.5], [50, 20, 0.8], [90, 10, 0.5]]}], doc=doc)
    r = api.strokes_to_curves(s["name"], doc=doc)
    assert r["strokes"] == [0, 1]                   # vector strokes only
    shape = doc.getObject(r["object"]).Shape
    assert len(shape.Wires) == 2
    ends = sorted(v.Point.x for v in shape.Wires[0].Vertexes)
    assert ends == pytest.approx([-200, 200])       # real size
    assert shape.BoundBox.YLength == pytest.approx(0, abs=1e-6)
    assert api.strokes_to_curves(s["name"], [2], doc=doc)["edges"] >= 1
    with pytest.raises(errors.InvalidArgumentError):
        api.strokes_to_curves(s["name"], [9], doc=doc)


def test_strokes_and_surface_on_a_cylinder(doc, cylinder):
    api.add_strokes(cylinder["name"], [SPLINE], doc=doc)
    r = api.strokes_to_curves(cylinder["name"], doc=doc)
    for e in doc.getObject(r["object"]).Shape.Edges:
        for p in e.discretize(Number=40):
            assert math.hypot(p.x, p.y) == pytest.approx(100, abs=0.05)
    f = api.sheet_to_surface(cylinder["name"], doc=doc)
    face = doc.getObject(f["object"]).Shape
    assert face.isValid() and face.ShapeType == "Face"
    assert f["area_mm2"] == pytest.approx(math.pi * 100 * 120, rel=2e-3)
    flat = api.create_sheet(doc, format="A5L", dpi=72)
    with pytest.raises(errors.InvalidArgumentError):
        api.sheet_to_surface(flat["name"], doc=doc)
    with pytest.raises(errors.InvalidArgumentError):
        api.strokes_to_curves(flat["name"], doc=doc)


def test_saved_and_reopened(doc, cylinder, output_dir):
    """Also reopened by the vanilla tests."""
    api.add_strokes(cylinder["name"], [SPLINE], doc=doc)
    api.strokes_to_curves(cylinder["name"], doc=doc)
    path = os.path.join(output_dir, "curved.FCStd")
    doc.saveAs(path)
    App.closeDocument(doc.Name)
    d = App.openDocument(path)
    try:
        obj = d.getObject(cylinder["name"])
        assert sheet.is_curved(obj) and obj.ImagePlane.Visibility is False
        assert api.get_sheet(obj, doc=d)["strokes"] == 1
        api.add_strokes(obj, [SPLINE], doc=d)
    finally:
        App.closeDocument(d.Name)


def test_sheet_on_plane(doc):
    s = api.create_sheet_on_plane([10, 20, 30], [0, -2, 0], width_mm=594, height_mm=100, doc=doc)
    plane = doc.getObject(s["image_plane"])
    lie = sheet.support_of(doc.getObject(s["name"]))
    assert tuple(lie.normal) == pytest.approx((0, -1, 0)) and s["scale"] == pytest.approx(2)
    assert (s["width_mm"], s["height_mm"]) == (297, 50)
    assert tuple(plane.Placement.Base) == pytest.approx((10, 20, 30))
    assert tuple(lie.points([(0, 0)])[0]) == pytest.approx((10 - 297, 20, 80))
    doc.undo()
    assert doc.getObject(s["name"]) is None
    with pytest.raises(errors.InvalidArgumentError):
        api.create_sheet_on_plane([0, 0, 0], [0, 0, 0], doc=doc)


@pytest.mark.parametrize("axis,toward", [((0, 0, 1), (1, -1, 1)), ((0, 0, 1), (-1, 1, 0)),
                                         ((1, 0, 0), (0, -1, 0)), ((1, 0, 0), (0, 0, 1)),
                                         ((0, 1, 0), (0, 1, 0)), ((1, 1, 1), (-1, 0, 0))])
def test_sheet_on_cylinder(doc, axis, toward):
    s = api.create_sheet_on_cylinder([5, 6, 7], axis, 40, 100, toward=toward, dpi=72, doc=doc)
    assert s["curved"] is True
    lie = sheet.support_of(doc.getObject(s["name"]))
    z = App.Vector(*axis).normalize()
    centre = App.Vector(5, 6, 7)
    for u in (0.02, 0.3, 0.5, 0.9):
        x, y = u * s["width_mm"], 0.4 * s["height_mm"]
        rel = App.Vector(*[float(c) for c in lie.points([(x, y)])[0]]) - centre
        rel = rel - z * rel.dot(z)
        assert rel.Length == pytest.approx(40, abs=0.05)
        n = App.Vector(*[float(c) for c in lie.normal_at(x, y)])
        assert n.dot(rel.normalize()) > 0.99                # read from outside
    area = api.sheet_to_surface(s["name"], doc=doc)["area_mm2"]
    assert area == pytest.approx(2 * math.pi * 40 * 100, rel=0.01)


def test_sketch_on_a_sheet(doc):
    import Sketcher  # noqa: F401
    s = api.create_sheet_on_plane([10, 20, 30], [1, 0, 0], doc=doc)
    alone = api.create_sketch_on_sheet(s["name"], doc=doc)
    plane = doc.getObject(s["image_plane"])
    assert doc.getObject(alone["object"]).Placement.isSame(plane.Placement, 1e-6)
    doc.undo()
    assert doc.getObject(alone["object"]) is None
    body = doc.addObject("PartDesign::Body", "Body")
    body.Placement = App.Placement(App.Vector(5, 5, 5), App.Rotation(App.Vector(0, 0, 1), 30))
    doc.recompute()
    res = api.create_sketch_on_sheet(s["name"], body="Body", doc=doc)
    sk = doc.getObject(res["object"])
    assert res["body"] == "Body" and sk in body.Group
    assert sk.getGlobalPlacement().isSame(plane.Placement, 1e-6)
    pts = [App.Vector(*p, 0) for p in ((0, 0), (20, 0), (20, 10), (0, 10))]
    for a, b in zip(pts, pts[1:] + pts[:1]):
        sk.addGeometry(Part.LineSegment(a, b))
    pad = body.newObject("PartDesign::Pad", "Pad")
    pad.Profile, pad.Length = sk, 5
    doc.recompute()
    assert pad.Shape.Volume == pytest.approx(1000)          # good to model with
    with pytest.raises(errors.InvalidArgumentError):
        api.create_sketch_on_sheet(s["name"], body="nope", doc=doc)
    c = api.create_sheet_on_cylinder([0, 0, 0], [0, 0, 1], 10, 20, dpi=72, doc=doc)
    with pytest.raises(errors.InvalidArgumentError):
        api.create_sketch_on_sheet(c["name"], doc=doc)
