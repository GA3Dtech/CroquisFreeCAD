# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fill (paint bucket): areas closed by the drawing, holes, gap closing,
outline rings, rendering of fill strokes."""

import pytest
from imaging import to_array

from freecad.croquis import model
from freecad.croquis.render import compositor, fill

pytestmark = pytest.mark.render


def sheet_with(*strokes, dpi=72):
    s = model.SheetData(200, 140, dpi, "white")
    s.strokes.extend(strokes)
    return s


def line(pts, size=0.9):
    return model.Stroke("line", "#1b1b1d", size, 1.0, "lines",
                        [(x, y, 1.0) for x, y in pts])


def rect(x0, y0, x1, y1, gap=0.0):
    """Closed rectangle of straight lines (an opening of `gap` mm on top)."""
    top = [line([(x0, y0), ((x0 + x1 - gap) / 2, y0)]),
           line([((x0 + x1 + gap) / 2, y0), (x1, y0)])] if gap else [line([(x0, y0), (x1, y0)])]
    return top + [line([(x1, y0), (x1, y1)]), line([(x1, y1), (x0, y1)]),
                  line([(x0, y1), (x0, y0)])]


def chain(st):
    from freecad.croquis.render import stroke_geom as geom
    pts = [(p[0], p[1]) for p in st.points]
    st.points = [(x, y, 1.0) for x, y in geom.line_chain(*(pts[0] + pts[1]))]
    return st


def drawn(*strokes, dpi=72):
    return sheet_with(*[chain(s) for s in strokes], dpi=dpi)


def fill_stroke(sheet, x, y, **kw):
    comp = compositor.Compositor(sheet)
    pts = fill.fill_points(comp.reference(), x, y, comp.scale, **kw)
    return model.Stroke("fill", "#c03030", 0.0, 1.0, "marker", pts) if pts else None


def test_fill_stays_inside_a_closed_shape():
    s = drawn(*rect(40, 30, 120, 100))
    st = fill_stroke(s, 80, 60)
    assert st is not None
    assert fill.contains(st, 50, 40) and fill.contains(st, 110, 90)
    assert not fill.contains(st, 20, 20) and not fill.contains(st, 150, 60)
    # outline: a handful of points, not every pixel step
    assert len(st.points) < 40
    x0, y0, x1, y1 = st.bounds()
    assert 38.5 < x0 < 41 and 118.9 < x1 < 121.5      # tucked under the lines


def test_hole_and_outside():
    s = drawn(*(rect(40, 30, 120, 100) + rect(70, 50, 90, 70)))
    st = fill_stroke(s, 50, 40)
    assert len(fill.rings_of(st)) == 2
    assert not fill.contains(st, 80, 60)              # the inner square is a hole
    out = fill_stroke(s, 10, 10)
    assert out is not None and fill.contains(out, 190, 130) and not fill.contains(out, 50, 40)


def test_gap_closing():
    s = drawn(*rect(40, 30, 120, 100, gap=1.0))
    leaking = fill_stroke(s, 80, 60, gap_mm=0.0)
    assert fill.contains(leaking, 10, 10)             # escapes through the opening
    closed = fill_stroke(s, 80, 60, gap_mm=2.0)
    assert fill.contains(closed, 50, 40) and not fill.contains(closed, 10, 10)


def test_point_outside_the_sheet_fills_nothing():
    s = drawn(line([(10, 70), (190, 70)], size=4))
    comp = compositor.Compositor(s)
    assert fill.fill_points(comp.reference(), 300, 70, comp.scale) == []


def test_fill_stroke_renders_under_the_lines_and_survives_json():
    s = drawn(*rect(40, 30, 120, 100))
    st = fill_stroke(s, 80, 60)
    s.strokes.insert(0, st)
    back = model.SheetData.from_dict(s.to_dict())
    assert back.strokes[0].tool == "fill" and back.strokes[0].kind == "fill"
    a = to_array(compositor.render_sheet(back))
    sc = back.scale
    r, g, b = a[int(60 * sc), int(80 * sc), :3]
    assert r > 150 and g < 90 and b < 90                # red inside
    assert tuple(a[int(10 * sc), int(10 * sc), :3]) == (255, 255, 255)
    r, g, b = a[int(30 * sc), int(80 * sc), :3]
    assert r < 90                                       # the line stays on top


def test_drawing_only_ignores_the_paper_and_pictures():
    s = drawn(*rect(40, 30, 120, 100))
    s.paper = "kraft"
    comp = compositor.Compositor(s)
    ref = to_array(comp.reference(drawing_only=True))
    assert ref[5, 5, 3] == 0                            # no paper
    assert to_array(comp.reference())[5, 5, 3] == 255


def test_eraser_removes_part_of_a_fill():
    s = drawn(*rect(40, 30, 120, 100))
    s.strokes.insert(0, fill_stroke(s, 80, 60))
    s.strokes.append(model.Stroke("eraser", "#000000", 10, 1.0, "marker",
                                  [(60, 40, 1.0), (60, 90, 1.0)]))
    a = to_array(compositor.render_sheet(s))
    sc = s.scale
    assert tuple(a[int(60 * sc), int(60 * sc), :3]) == (255, 255, 255)
    assert a[int(60 * sc), int(100 * sc), 1] < 90
