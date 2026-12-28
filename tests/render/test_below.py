# SPDX-License-Identifier: LGPL-2.1-or-later
"""Light table: sheets projected on the sheet lying over them."""

import math

import numpy as np
import pytest
from imaging import to_array

from freecad.croquis import model, support
from freecad.croquis.qt import QtGui
from freecad.croquis.render import below, compositor

pytestmark = pytest.mark.render

TOP = support.FlatSupport((0, 0, 0), (1, 0, 0), (0, 1, 0), 1.0, 200, 100)


def dot(x, y, w=200, h=100, r=6):
    """Transparent picture of a sheet, 1 px / mm, a red square at (x, y)."""
    img = compositor.new_image(w, h)
    p = QtGui.QPainter(img)
    p.fillRect(int(x - r), int(y - r), 2 * r, 2 * r, QtGui.QColor(255, 0, 0))
    p.end()
    return img


def spot(img):
    """(x, y) centre of what is drawn, None when nothing is."""
    ys, xs = np.nonzero(to_array(img)[:, :, 3] > 100)
    return (xs.mean() + 0.5, ys.mean() + 0.5) if len(xs) else None


def flat(z=-30, x=(1, 0, 0), y=(0, 1, 0), scale=1.0, centre=(0, 0)):
    return support.FlatSupport((centre[0], centre[1], z), x, y, scale, 200, 100)


def test_parallel_sheets():
    assert spot(below.project(TOP, [(flat(), dot(50, 20))], 200, 100)) == pytest.approx(
        (50, 20), abs=0.6)
    assert spot(below.project(TOP, [(flat(), dot(50, 20))], 400, 200)) == pytest.approx(
        (100, 40), abs=1)
    # half the size, moved: true size in space
    small = flat(scale=0.5, centre=(20, 10))
    assert spot(below.project(TOP, [(small, dot(50, 20))], 200, 100)) == pytest.approx(
        (100 + 20 - 25, 50 - 10 - 15), abs=0.6)
    assert spot(below.project(TOP, [(flat(z=0), dot(50, 20))], 200, 100))    # on the plane
    assert spot(below.project(TOP, [(flat(z=30), dot(50, 20))], 200, 100)) is None    # over it
    # seen from its back: mirrored
    back = flat(x=(-1, 0, 0))
    assert spot(below.project(TOP, [(back, dot(50, 20))], 200, 100)) == pytest.approx(
        (150, 20), abs=0.6)


def test_crossing_sheets():
    a = math.radians(45)
    tilted = support.FlatSupport((0, 0, 0), (1, 0, 0), (0, math.cos(a), math.sin(a)),
                                 1.0, 200, 100)
    assert spot(below.project(TOP, [(tilted, dot(50, 20))], 200, 100)) is None   # upper half
    x, y = spot(below.project(TOP, [(tilted, dot(50, 80))], 200, 100))
    assert (x, y) == pytest.approx((50, 50 + 30 * math.cos(a)), abs=0.8)
    upright = support.FlatSupport((0, 0, 0), (1, 0, 0), (0, 0, 1), 1.0, 200, 100)
    assert not below.under(TOP, upright)
    assert not below.under(TOP, flat(centre=(500, 0)))


def test_curved_sheet_below():
    arc = [(60 * math.cos(t), 0, 60 * math.sin(t) - 80)
           for t in (math.pi * (1 - i / 60.0) for i in range(61))]
    lie = support.CurvedSupport(arc, [(0, -40, -20), (0, 40, -20)])
    w, h = int(lie.width), int(lie.height)
    img = below.project(TOP, [(lie, dot(w * 0.25, h * 0.5, w, h))], 200, 100)
    want = lie.points([(lie.width * 0.25, lie.height * 0.5)])[0]
    assert spot(img) == pytest.approx((100 + want[0], 50 - want[1]), abs=1.2)
    full = compositor.new_image(w, h)
    full.fill(QtGui.QColor(255, 0, 0))
    alpha = to_array(below.project(TOP, [(lie, full)], 200, 100))[:, :, 3]
    assert (alpha[15:85, 45:155] == 255).all()              # no seams between the cells


def test_backdrop_of_the_board_only():
    data = model.SheetData(50, 40, 100, "white")
    comp = compositor.Compositor(data)
    plain = to_array(comp.image).copy()
    comp.backdrop = below.stack(50, 40, [(dot(10, 10, 50, 40), 0.5)])
    comp.compose()
    shown = to_array(comp.image).astype(int)
    s = data.scale
    pixel = shown[int(10 * s), int(10 * s)]
    assert sorted(pixel[:3])[0] == pytest.approx(127, abs=3) and pixel[:3].max() == 255
    assert (to_array(comp.reference()) == plain).all()      # fill tool, copy
    assert (to_array(compositor.render_sheet(data)) == plain).all()
    comp.backdrop = None
    comp.compose()
    assert (to_array(comp.image) == plain).all()
