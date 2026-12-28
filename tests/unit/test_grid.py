# SPDX-License-Identifier: LGPL-2.1-or-later
"""3D grid: what a line of sight picks on its walls."""

import numpy as np
import pytest

from freecad.croquis import grid

pytestmark = pytest.mark.unit


@pytest.fixture
def box():
    return grid.make("box", (0, 0, 0), (100, 60, 40), step=20)


def test_steps_and_extents(box):
    assert [grid.nice_step(s) for s in (100, 240, 12, 0.5, 7000)] \
        == pytest.approx([10, 20, 1, 0.05, 1000])
    assert box.values[0] == [-20, 0, 20, 40, 60, 80, 100, 120]     # a margin on each side
    assert box.values[2] == [-20, 0, 20, 40, 60]
    empty = grid.make("box")
    assert empty.step == 20 and 0 in empty.values[0] and empty.hi[0] == 120
    fixed = grid.make("box", (0, 0, 0), (100, 60, 40), size=1000)
    assert fixed.hi[2] - fixed.lo[2] >= 1000
    assert len(grid.make("box", (0, 0, 0), (100, 60, 40), step=1e-3).values[0]) < 70


def test_box_pick(box):
    down = (0, 0, -1)
    c = box.pick((42, 10, 500), down)                       # near the line X = 40 of the floor
    assert (c.family, c.value, c.cell) == ("X", 40, False)
    assert box.pick((30, 21, 500), down).key == ("Y", box.values[1].index(20), False)
    c = box.pick((30, 10, 500), down)                       # in a cell: the level plane
    assert (c.family, c.value, c.cell) == ("Z", 20, True)
    assert c.shifted(1).value == 40 and c.shifted(-9).value == -20 and c.shifted(9).value == 60
    assert box.pick((500, 500, 500), down) is None
    c = box.pick((30, -500, 41), (0, 1, 0))                 # the back wall, from the front
    assert (c.family, c.value) == ("Z", 40)
    centre, n, up, w, h = c.frame((30, -500, 500))
    assert tuple(n) == (0, 0, 1) and tuple(up) == (0, 1, 0)
    assert (w, h) == (140, 100) and centre[2] == 40
    assert tuple(c.frame((30, -500, -500))[1]) == (0, 0, -1)    # faces the viewer
    x = grid.Choice(box, "X", 3).frame((999, 0, 0))
    assert x[3:] == (100, 80) and tuple(x[2]) == (0, 0, 1)


def test_only_the_far_walls_show(box):
    pts = np.concatenate([p for p, _m in box.lines((1000, -1000, 1000))])
    on = [((pts[:, k] == box.lo[k]).sum(), (pts[:, k] == box.hi[k]).sum()) for k in range(3)]
    assert on[0][0] > on[0][1] and on[1][1] > on[1][0] and on[2][0] > on[2][1]
    # what is picked lies on a wall that shows
    for g in (box, grid.make("Z", (0, 0, 0), (100, 60, 40), step=20)):
        shown = np.concatenate([p for p, _m in g.lines((1000, -1000, 1000))])
        c = g.pick(g.centre + (1000, -1000, 1000), (-1, 1, -1))
        assert c is not None and shown.min() >= -60


def test_cylinder_pick():
    g = grid.make("Z", (-50, -50, 0), (50, 50, 80), step=20)
    assert g.radii == [20, 40, 60] and g.heights[0] == -20 and g.heights[-1] == 100
    down = (0, 0, -1)
    a = np.radians(37.5)                                    # between two spokes
    c = g.pick((41 * np.cos(a), 41 * np.sin(a), 500), down)
    assert (c.family, c.value, c.curved) == ("radius", 40, True)
    assert np.linalg.norm(c.mesh()[0][:, :2], axis=1) == pytest.approx(40)
    b = np.radians(225.5)
    c = g.pick((50 * np.cos(b), 50 * np.sin(b), 500), down)
    assert (c.family, c.value) == ("angle", 45)
    centre, n, up, w, h = c.frame((100, -100, 0))
    assert n == pytest.approx((2 ** -0.5, -2 ** -0.5, 0)) and (w, h) == (120, 120)
    assert g.families["angle"][c.shifted(-4).index] == 165  # goes round
    c = g.pick((30 * np.cos(a), 30 * np.sin(a), 500), down)
    assert (c.family, c.cell) == ("height", True)
    c = g.pick((-3, -500, 41), (0, 1, 0))                   # the side, from the front
    assert (c.family, c.value) == ("height", 40)
    c = g.pick((8, -500, 50), (0, 1, 0))
    assert (c.family, c.value, c.cell) == ("radius", 60, True)
    assert g.pick((70, -500, 50), (0, 1, 0)) is None


def test_cylinder_of_a_face():
    g = grid.make("face", (0, 0, 0), (100, 100, 50), step=10, face=((80, 20, 7), (0, 0, 2), 12.5))
    assert 12.5 in g.radii and tuple(g.base) == (80, 20, 0) and 0 in g.heights
    slanted = grid.make("face", (0, 0, 0), (9, 9, 9), face=((1, 2, 3), (1, 1, 1), 2))
    assert float(slanted.x.dot(slanted.axis)) == pytest.approx(0)
    assert slanted.pick((50, 50, 50), (-1, -1, -1)) is not None
